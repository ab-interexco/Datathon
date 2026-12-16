"""Review decisions for the "You decide" screen (FR-UI-04, FR-UI-11, FR-REV-01..04, RV-01/RV-02).

Thin layer over ``aegis.pipeline.review`` (no rule is invented here):
- rules come from the run's saved profile (``review.statuses``, ``review.feedback_labels``,
  ``review.deferred_escalation_days``) and from the constants the aegis validator enforces
  (``COMMON_REQUIRED``, ``STATUS_REQUIRED``, ``FIELD_LABELS``), plus the RV-01/RV-02 catalogue entries;
- a decision is saved with ``record_decision`` (which runs ``validate_decision`` first and appends a
  new version to reviews.jsonl - append-only, FR-REV-03); its plain messages are returned verbatim,
  each mapped to the field whose label it starts with (decision D-043);
- closing the review calls ``close_review`` (new evidence version, trigger "review", FR-REV-04).
The only check added by the API is the role of the person (FR-UI-11): aegis has no role concept.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Optional

from api.views import json_safe

# FR-UI-11: the role allowed to save decisions. SRS §3 calls it "Business reviewer"; the new interface
# shows it as "Reviewer" (code "reviewer"). Compared case-insensitively.
DECIDING_ROLES = {"reviewer", "business reviewer", "business_reviewer"}
ROLE_REFUSED = "Only a reviewer can save a decision."
CLOSE_ROLE_REFUSED = "Only a reviewer can close the review."
FIELD_ALIASES = {"target_date": "target_review_date"}
# Not passed to aegis: the role (checked by the API) and decided_at (always the server time, D-050).
IGNORED_FIELDS = {"role", "decided_at"}

# One lock for every write to a run folder through the API (decisions, closing a review): two clicks
# at the same time must not get the same version number.
WRITE_LOCK = threading.Lock()


def role_allowed(role: Optional[str]) -> bool:
    return (role or "").strip().lower() in DECIDING_ROLES


# --------------------------------------------------------------------------- rules
def review_rules(profile: Any, catalogue: Any = None) -> dict:
    """Body of GET /api/review-rules (from the profile and the aegis validator, as stored)."""
    from aegis.pipeline.explain_fr import control_name_fr
    from aegis.pipeline.review import AUTOMATIC_STATUS, COMMON_REQUIRED, FIELD_LABELS, STATUS_REQUIRED

    statuses = list(profile.review.statuses)
    choosable = [s for s in statuses if s != AUTOMATIC_STATUS]
    controls = []
    if catalogue is not None:
        for c in getattr(catalogue, "controls", []) or []:
            cid = getattr(c, "id", None)
            if cid in ("RV-01", "RV-02"):
                controls.append({"id": cid, "name": getattr(c, "name", None), "name_fr": control_name_fr(cid),
                                 "objective": getattr(c, "objective", None),
                                 "on_failure": getattr(c, "on_failure", None),
                                 "version": str(getattr(c, "version", "") or "") or None})
    return json_safe({
        "profile_version": profile.version,
        "statuses": statuses,
        "automatic_status": AUTOMATIC_STATUS,
        "choosable_statuses": choosable,
        "common_required": list(COMMON_REQUIRED),
        "required_by_status": {s: list(COMMON_REQUIRED) + list(STATUS_REQUIRED.get(s, ())) for s in choosable},
        "extra_by_status": {s: list(STATUS_REQUIRED.get(s, ())) for s in choosable},
        "field_labels": dict(FIELD_LABELS),
        "feedback_labels": list(profile.review.feedback_labels),
        "date_fields": ["target_review_date"],
        "date_format": "YYYY-MM-DD",
        "max_lengths": None,  # aegis sets no maximum length
        "deferred_escalation_days": profile.review.deferred_escalation_days,
        "timezone": profile.review.timezone,
        "deciding_role": "Reviewer",
        "controls": controls,
    })


# --------------------------------------------------------------------------- messages -> fields
def field_of(message: str) -> Optional[str]:
    """Field a plain aegis message is about (D-043): the field whose label the message starts with;
    a few messages name the field differently. None if the message is not about one field."""
    from aegis.pipeline.review import AUTOMATIC_STATUS, FIELD_LABELS

    msg = message.strip()
    if msg.startswith("Unknown field"):
        return None
    if msg.startswith("Unknown status") or msg.startswith(f"'{AUTOMATIC_STATUS}' is set automatically"):
        return "status"
    if msg.startswith("Run ID"):
        return "run_id"
    for field, label in sorted(FIELD_LABELS.items(), key=lambda kv: -len(kv[1])):
        if msg.startswith(label + " ") or msg == label:
            return field
    if msg.startswith("Alert "):  # "Alert <id> is not part of this run."
        return "alert_id"
    return None


def errors_payload(messages: list[str]) -> dict:
    return {"detail": "The decision was not saved. Please complete or correct the fields shown.",
            "errors": list(messages),
            "fields": [{"field": field_of(m), "message": m} for m in messages]}


# --------------------------------------------------------------------------- read
def reviews_payload(run_dir: Path) -> dict:
    """Body of GET /api/runs/{run_id}/reviews."""
    from aegis.pipeline.review import read_reviews, review_reminders

    from api import alerts_view

    try:
        decisions = read_reviews(run_dir)
    except Exception:  # noqa: BLE001 - unreadable file: shown as no decision, never a crash
        decisions = []
    latest: dict[str, dict] = {}
    for d in decisions:
        aid = d.get("alert_id")
        if aid and int(d.get("version", 0)) >= int(latest.get(aid, {}).get("version", 0)):
            latest[aid] = d
    data = alerts_view.load_alerts(run_dir)
    items = [{"review_status": a.get("review_status") or "New", "severity": a.get("severity")}
             for a in data["alerts"]]
    try:
        reminders = review_reminders(run_dir)
    except Exception:  # noqa: BLE001
        reminders = []
    run = data["run"]
    return json_safe({
        "run_id": run.get("run_id"),
        "decisions": decisions,
        "latest": latest,
        "current_status": {a["alert_id"]: a.get("review_status") or "New" for a in data["alerts"]
                           if a.get("alert_id")},
        "counts": alerts_view.summary_counts(items) | {"total": len(items),
                                                       "decisions_recorded": len(decisions)},
        "reminders": reminders,
        "evidence_versions": [v.get("version") for v in (run.get("evidence_versions") or [])],
    })


def alert_reviews_payload(run_dir: Path, alert_id: str) -> Optional[dict]:
    """Body of GET /api/runs/{run_id}/alerts/{alert_id}/reviews, None if the alert is unknown."""
    from aegis.pipeline.review import decision_history

    from api import alerts_view

    data = alerts_view.load_alerts(run_dir)
    alert = next((a for a in data["alerts"] if a.get("alert_id") == alert_id), None)
    if alert is None:
        return None
    try:
        history = decision_history(run_dir, alert_id)
    except Exception:  # noqa: BLE001
        history = []
    return json_safe({"run_id": data["run"].get("run_id"), "alert_id": alert_id,
                      "current_status": alert.get("review_status") or "New",
                      "latest": history[-1] if history else None, "history": history})


# --------------------------------------------------------------------------- write
def decision_from_body(body: dict) -> dict:
    """The decision dict passed to aegis: role removed, aliases renamed, empty values dropped, and
    any client ``decided_at`` ignored so aegis stamps the server time (decision D-050)."""
    out: dict[str, Any] = {}
    for k, v in body.items():
        if k in IGNORED_FIELDS or v is None or (isinstance(v, str) and not v.strip()):
            continue
        out[FIELD_ALIASES.get(k, k)] = v
    return out


def record(run_dir: Path, body: dict) -> tuple[Optional[dict], Optional[list[str]]]:
    """(saved decision, None) or (None, plain messages). aegis.pipeline.review.record_decision
    validates (validate_decision + alert belongs to the run) and appends version n+1."""
    from aegis.pipeline.review import ReviewValidationError, record_decision

    decision = decision_from_body(body)
    with WRITE_LOCK:
        try:
            rec = record_decision(run_dir, decision)
        except ReviewValidationError as exc:
            return None, list(exc.errors)
    return rec.model_dump(mode="json"), None


def progress(run_dir: Path) -> dict:
    from api import alerts_view

    data = alerts_view.load_alerts(run_dir)
    items = [{"review_status": a.get("review_status") or "New", "severity": a.get("severity")}
             for a in data["alerts"]]
    c = alerts_view.summary_counts(items)
    return {"total": len(items), "decided": c["decided"], "open": c["open"],
            "all_decided": len(items) > 0 and c["open"] == 0}


def close(run_dir: Path) -> dict:
    """aegis.pipeline.review.close_review -> new evidence version (trigger "review")."""
    from aegis.pipeline.review import close_review

    with WRITE_LOCK:
        before = _latest_version(run_dir)
        res = close_review(run_dir) or {}
    return json_safe({
        "run_id": res.get("run_id"),
        "previous_version": before,
        "evidence_version": res.get("version"),
        "status": res.get("status"),
        "status_reason": res.get("status_reason"),
        "completion_pct": res.get("completion_pct"),
        "numerator": res.get("numerator"),
        "denominator": res.get("denominator"),
        "missing_count": res.get("missing_count"),
        "blockers": res.get("blockers"),
        "an08_alert_id": (res.get("an08_alert") or {}).get("alert_id") if isinstance(res.get("an08_alert"), dict) else None,
    })


def _latest_version(run_dir: Path) -> Optional[int]:
    from aegis.pipeline.runs import evidence_dirs

    evs = evidence_dirs(Path(run_dir))
    return evs[-1][0] if evs else None


__all__ = ["review_rules", "reviews_payload", "alert_reviews_payload", "record", "close", "progress",
           "errors_payload", "field_of", "role_allowed", "ROLE_REFUSED", "CLOSE_ROLE_REFUSED"]
