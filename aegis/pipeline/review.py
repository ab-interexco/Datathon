"""Stage 5 - Human review: validate and record decisions (append-only), current status, reminders.

SRS: FR-REV-01 (5 statuses from ``profile.review.statuses``; "New" is automatic and cannot be chosen),
FR-REV-02 / RV-01 (required fields per status: all decisions reviewer_id, decided_at, reason;
Confirmed anomaly + proposed_action; Expected movement + why_valid; False positive + feedback_label
from ``profile.review.feedback_labels``; Deferred + information_needed, follow_up_owner,
target_review_date), FR-REV-03 (append to reviews.jsonl, new decision on the same alert = version
n+1, earlier versions kept, current status = latest version), FR-REV-04 (close review -> new evidence
version through aegis.evidence), FR-REV-05 / RV-02 (overdue Deferred, escalation after
``review.deferred_escalation_days``), FR-REV-06 (feedback export), NFR-06 (append-only).

The interface and the command line both use these functions. Recording a decision never writes to
execution_log.jsonl (that file is hashed in evidence v1 and must stay unchanged).
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

from aegis import io_utils
from aegis.config import Catalogue, Profile, load_catalogue, load_profile
from aegis.models import RUN_LEVEL_COUNTRY, RUN_LEVEL_SERIES, ReviewDecision
from aegis.pipeline.runs import compute_current_status

REVIEWS_FILE = "reviews.jsonl"
AUTOMATIC_STATUS = "New"
COMMON_REQUIRED = ("reviewer_id", "reason")
STATUS_REQUIRED: dict[str, tuple[str, ...]] = {
    "Confirmed anomaly": ("proposed_action",),
    "Expected movement": ("why_valid",),
    "False positive": ("feedback_label",),
    "Deferred": ("information_needed", "follow_up_owner", "target_review_date"),
}
FIELD_LABELS = {
    "alert_id": "Alert ID",
    "status": "Status",
    "reviewer_id": "Reviewer ID",
    "reason": "Reason",
    "decided_at": "Decision time",
    "proposed_action": "Proposed action",
    "why_valid": "Why the movement is valid",
    "feedback_label": "Feedback label",
    "information_needed": "Information needed",
    "follow_up_owner": "Follow-up owner",
    "target_review_date": "Target review date",
}
DECISION_FIELDS = set(ReviewDecision.model_fields)


class ReviewValidationError(ValueError):
    """A decision is incomplete or invalid; ``errors`` lists plain messages (FR-REV-02)."""

    def __init__(self, errors: list[str]):
        super().__init__("The decision was not saved: " + " ".join(errors))
        self.errors = errors


def _text(v: Any) -> str:
    return v.strip() if isinstance(v, str) else ("" if v is None else str(v).strip())


def _parse_date(v: Any) -> Optional[date]:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(_text(v)[:10]) if len(_text(v)) == 10 else None
    except ValueError:
        return None


def _parse_ts(v: Any) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v
    try:
        return datetime.fromisoformat(_text(v))
    except ValueError:
        return None


def validate_decision(decision: dict, profile: Profile) -> list[str]:
    """Plain messages for every problem of a decision; an empty list means it can be saved.

    ``decided_at`` may be omitted (it is then set when the decision is recorded); if given it must
    be an ISO 8601 timestamp with a time zone. Fields that do not belong to a decision are refused.
    """
    errors: list[str] = []
    if not isinstance(decision, dict):
        return ["The decision must be a set of named fields."]
    unknown = sorted(k for k in decision if k not in DECISION_FIELDS)
    if unknown:
        errors.append(f"Unknown field(s): {', '.join(unknown)}.")
    if not _text(decision.get("alert_id")):
        errors.append("Alert ID is required.")
    status = _text(decision.get("status"))
    allowed = [s for s in profile.review.statuses if s != AUTOMATIC_STATUS]
    if not status:
        errors.append(f"Status is required: choose one of {', '.join(allowed)}.")
    elif status == AUTOMATIC_STATUS:
        errors.append(f"'{AUTOMATIC_STATUS}' is set automatically; choose one of {', '.join(allowed)}.")
    elif status not in profile.review.statuses:
        errors.append(f"Unknown status '{status}': choose one of {', '.join(allowed)}.")
    for f in COMMON_REQUIRED:
        if not _text(decision.get(f)):
            errors.append(f"{FIELD_LABELS[f]} is required.")
    if decision.get("decided_at") not in (None, ""):
        ts = _parse_ts(decision.get("decided_at"))
        if ts is None or ts.tzinfo is None:
            errors.append("Decision time must be a date and time with a time zone, e.g. "
                          "2026-12-14T15:30:00+01:00.")
    for f in STATUS_REQUIRED.get(status, ()):
        if not _text(decision.get(f)):
            errors.append(f"{FIELD_LABELS[f]} is required when the status is '{status}'.")
    if status == "False positive" and _text(decision.get("feedback_label")):
        labels = list(profile.review.feedback_labels)
        if _text(decision.get("feedback_label")) not in labels:
            errors.append(f"Feedback label must be one of: {', '.join(labels)}.")
    if status == "Deferred" and _text(decision.get("target_review_date")):
        target = _parse_date(decision.get("target_review_date"))
        if target is None:
            errors.append("Target review date must be a date in the form YYYY-MM-DD.")
        else:
            decided = _parse_ts(decision.get("decided_at")) if decision.get("decided_at") else None
            today = (decided.date() if decided else
                     datetime.now(ZoneInfo(profile.review.timezone)).date())
            if target < today:
                errors.append(f"Target review date {target.isoformat()} is before the decision date "
                              f"{today.isoformat()}.")
    return errors


# --------------------------------------------------------------------------- run helpers
def _run_dir(run_dir: str | Path) -> Path:
    from aegis.pipeline.runs import _resolve_run_dir

    return _resolve_run_dir(run_dir)


def run_profile(run_dir: str | Path) -> Profile:
    """The profile saved with the run (config_snapshot/profile_*.yaml)."""
    hits = sorted((_run_dir(run_dir) / "config_snapshot").glob("profile_*.yaml"))
    if not hits:
        raise FileNotFoundError(f"No saved profile in {_run_dir(run_dir) / 'config_snapshot'}")
    return load_profile(hits[0])


def run_catalogue(run_dir: str | Path) -> Catalogue:
    """The control catalogue saved with the run (config_snapshot/control_catalogue_*.yaml)."""
    hits = sorted((_run_dir(run_dir) / "config_snapshot").glob("control_catalogue_*.yaml"))
    if not hits:
        raise FileNotFoundError(f"No saved catalogue in {_run_dir(run_dir) / 'config_snapshot'}")
    return load_catalogue(hits[0])


def _alerts(run_dir: Path) -> list[dict]:
    p = run_dir / "stage4_alerts.json"
    if not p.is_file():
        return []
    data = io_utils.read_json(p)
    return list(data.get("alerts") or []) if isinstance(data, dict) else []


def read_reviews(run_dir: str | Path) -> list[dict]:
    """All decisions of the run in the order they were made (every version)."""
    return io_utils.read_jsonl(_run_dir(run_dir) / REVIEWS_FILE)


def current_status(run_dir: str | Path) -> dict[str, str]:
    """{alert_id: status}: 'New' for alerts without decision, else the latest version (FR-REV-03)."""
    d = _run_dir(run_dir)
    try:
        reviews = read_reviews(d)
    except ValueError:
        reviews = []
    return compute_current_status(_alerts(d), reviews)


def decision_history(run_dir: str | Path, alert_id: str) -> list[dict]:
    """All versions of the decisions on one alert, oldest first."""
    return sorted((r for r in read_reviews(run_dir) if r.get("alert_id") == alert_id),
                  key=lambda r: int(r.get("version", 0)))


def record_decision(run_dir: str | Path, decision: dict, profile: Optional[Profile] = None
                    ) -> ReviewDecision:
    """Validate and append one decision to reviews.jsonl (FR-REV-02, FR-REV-03).

    Raises ReviewValidationError (plain messages) if the decision is incomplete or the alert is not
    part of the run; nothing is written then and the alert keeps its current status.
    """
    d = _run_dir(run_dir)
    if not d.is_dir():
        raise FileNotFoundError(f"Run folder not found: {d}")
    profile = profile or run_profile(d)
    errors = validate_decision(decision, profile)
    alert_id = _text(decision.get("alert_id")) if isinstance(decision, dict) else ""
    if alert_id:
        known = {a.get("alert_id") for a in _alerts(d)}
        run_level = alert_id.startswith(f"AN08-{RUN_LEVEL_COUNTRY}-{RUN_LEVEL_SERIES}-")  # D-007
        if alert_id not in known and not run_level:
            errors.append(f"Alert {alert_id} is not part of this run.")
    ident = io_utils.read_json(d / "run.json") if (d / "run.json").is_file() else {}
    run_id = ident.get("run_id") or d.name
    if _text(decision.get("run_id")) and _text(decision.get("run_id")) != run_id:
        errors.append(f"Run ID {decision.get('run_id')} does not match this run ({run_id}).")
    if errors:
        raise ReviewValidationError(errors)

    previous = [r for r in read_reviews(d) if r.get("alert_id") == alert_id]
    version = 1 + max((int(r.get("version", 0)) for r in previous), default=0)
    decided_at = _text(decision.get("decided_at")) or \
        datetime.now(ZoneInfo(profile.review.timezone)).isoformat(timespec="seconds")
    clean: dict[str, Any] = {}
    for k in DECISION_FIELDS:
        v = decision.get(k)
        if isinstance(v, (date, datetime)):
            v = v.isoformat()
        clean[k] = _text(v) if v not in (None, "") else None
    clean.update(alert_id=alert_id, run_id=run_id, version=version, decided_at=decided_at,
                 status=_text(decision["status"]))
    rec = ReviewDecision.model_validate(clean)
    io_utils.append_jsonl(d / REVIEWS_FILE, rec.model_dump(mode="json"))
    return rec


def close_review(run_dir: str | Path, profile: Optional[Profile] = None,
                 catalogue: Optional[Catalogue] = None) -> dict:
    """'Close review & regenerate evidence' (FR-REV-04): a NEW evidence version including the
    decisions (earlier versions kept). Returns the build_evidence result dict."""
    d = _run_dir(run_dir)
    from aegis.pipeline.runner import _optional

    build_evidence = _optional("aegis.evidence.pack", "build_evidence")
    if build_evidence is None:
        raise RuntimeError("The evidence module is not available yet; evidence cannot be regenerated.")
    return build_evidence(d, profile=profile or run_profile(d),
                          catalogue=catalogue or run_catalogue(d), trigger="review")


def review_reminders(run_dir: str | Path, profile: Optional[Profile] = None,
                     today: Optional[date] = None) -> list[dict]:
    """RV-02: alerts whose current status is Deferred and whose target date has passed.
    ``escalate`` is True once overdue by more than ``review.deferred_escalation_days``."""
    d = _run_dir(run_dir)
    profile = profile or run_profile(d)
    today = today or datetime.now(ZoneInfo(profile.review.timezone)).date()
    latest: dict[str, dict] = {}
    for r in read_reviews(d):
        aid = r.get("alert_id")
        if aid and int(r.get("version", 0)) >= int(latest.get(aid, {}).get("version", 0)):
            latest[aid] = r
    out = []
    for aid, r in sorted(latest.items()):
        if r.get("status") != "Deferred":
            continue
        target = _parse_date(r.get("target_review_date"))
        if target is None or target >= today:
            continue
        days = (today - target).days
        out.append({"alert_id": aid, "target_review_date": target.isoformat(), "days_overdue": days,
                    "follow_up_owner": r.get("follow_up_owner"),
                    "escalate": days > int(profile.review.deferred_escalation_days)})
    return out


def feedback_csv_text(run_dir: str | Path) -> str:
    """FR-REV-06: feedback export (alert_id, method, status, feedback_label) of the latest decisions,
    as CSV text for a download button. Nothing is written to the run folder."""
    d = _run_dir(run_dir)
    method_of = {a.get("alert_id"): a.get("method") for a in _alerts(d)}
    latest: dict[str, dict] = {}
    for r in read_reviews(d):
        aid = r.get("alert_id")
        if aid and int(r.get("version", 0)) >= int(latest.get(aid, {}).get("version", 0)):
            latest[aid] = r
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["alert_id", "method", "status", "feedback_label"])
    for aid, r in sorted(latest.items()):
        w.writerow([aid, method_of.get(aid, ""), r.get("status", ""), r.get("feedback_label") or ""])
    return buf.getvalue()


__all__ = ["validate_decision", "record_decision", "current_status", "read_reviews",
           "decision_history", "close_review", "review_reminders", "feedback_csv_text",
           "run_profile", "run_catalogue", "ReviewValidationError", "STATUS_REQUIRED",
           "FIELD_LABELS", "REVIEWS_FILE"]
