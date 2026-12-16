"""B6 helpers: run list filters (FR-UI-05), trends (FR-UI-09), settings & changes (FR-UI-10,
FR-GOV-03), reviewer timing test messages (FR-UI-08).

Trends: aegis has no monitoring function (the classic page assembles it from the run reader), so
the API does the same: one row per run built from the stored run summaries only - counts copied
from the run files, no new statistic.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from api import views


# --------------------------------------------------------------------------- runs list filters
# Evidence statuses written by aegis (completeness.json / FR-EVD-10); used to validate the filter.
from aegis.evidence.checklist import PACK_COMPLETE, PACK_INCOMPLETE  # noqa: E402

EVIDENCE_STATUSES = {PACK_COMPLETE, PACK_INCOMPLETE}


def filter_runs(rows: list[dict], *, dataset: Optional[str] = None, status: Optional[str] = None,
                q: Optional[str] = None, replay_of: Optional[str] = None, replays: Optional[str] = None,
                date_from: Optional[str] = None, date_to: Optional[str] = None,
                evidence_status: Optional[set] = None, min_completion: Optional[float] = None) -> list[dict]:
    """Filters only filter (order unchanged: newest first). Dates compare the YYYY-MM-DD part of
    started_at; comma lists allowed for dataset and status. ``evidence_status``: set of evidence
    statuses; ``min_completion``: keep runs whose completion_pct >= it (a run without a completion
    value is dropped, as the classic Runs page does)."""
    ds = {x.strip() for x in (dataset or "").split(",") if x.strip()}
    sts = {x.strip().upper() for x in (status or "").split(",") if x.strip()}
    text = (q or "").strip().lower()
    out = []
    for r in rows:
        if ds and r.get("dataset") not in ds:
            continue
        if sts and (r.get("status") or "").upper() not in sts:
            continue
        if replay_of and r.get("replay_of") != replay_of:
            continue
        if replays == "exclude" and r.get("replay_of"):
            continue
        if replays == "only" and not r.get("replay_of"):
            continue
        if evidence_status and (r.get("evidence_status") or "").upper() not in evidence_status:
            continue
        if min_completion is not None:
            try:
                pct = float(r.get("completion_pct"))
            except (TypeError, ValueError):
                pct = -1.0
            if pct < min_completion:
                continue
        day = (r.get("started_at") or "")[:10]
        if date_from and (not day or day < date_from):
            continue
        if date_to and (not day or day > date_to):
            continue
        if text:
            hay = " ".join(str(r.get(k) or "") for k in ("run_id", "dataset", "run_by", "status",
                                                          "evidence_status", "replay_of")).lower()
            if text not in hay:
                continue
        out.append(r)
    return out


# --------------------------------------------------------------------------- trends
def monitoring_payload(rows: list[dict], profile: Any) -> dict:
    """Body of GET /api/monitoring: per run (oldest first) counts as stored + thresholds in use."""
    series = []
    evaluations = []
    for r in reversed(rows):
        d = r.get("run_dir")
        if not d:
            continue
        try:
            det = views.run_detail(Path(d))
        except Exception:  # noqa: BLE001 - one broken run must not hide the others
            continue
        c = det.get("counts") or {}
        series.append({
            "run_id": det.get("run_id"), "started_at": det.get("started_at"), "dataset": det.get("dataset"),
            "status": det.get("status"), "replay_of": det.get("replay_of"),
            "profile_version": det.get("profile_version"),
            "alerts_total": c.get("alerts_total"), "alerts_by_severity": c.get("alerts_by_severity"),
            "alerts_by_method": c.get("alerts_by_method"), "groups_total": c.get("groups_total"),
            "rows_excluded": c.get("rows_excluded"),
            "evidence_version": (det.get("evidence") or {}).get("version"),
            "evidence_status": (det.get("evidence") or {}).get("status"),
            "completion_pct": (det.get("evidence") or {}).get("completion_pct"),
            "review_status": c.get("review_status"), "alerts_decided": c.get("alerts_decided"),
            "alerts_open": c.get("alerts_open"),
        })
        ev = views.read_json(Path(d) / "evaluation.json")
        if isinstance(ev, dict):
            cnt = ev.get("counts") or {}
            evaluations.append({"run_id": det.get("run_id"), "started_at": det.get("started_at"),
                                "errors_total": cnt.get("errors_total"), "errors_found": cnt.get("errors_found"),
                                "errors_missed": cnt.get("errors_missed"), "recall": ev.get("recall"),
                                "precision": ev.get("precision"), "evaluated_at": ev.get("evaluated_at")})
    return views.json_safe({"source": "run summaries (aegis has no monitoring function)",
                            "runs": series, "evaluations": evaluations,
                            "thresholds": thresholds(profile) if profile is not None else []})


def thresholds(profile: Any) -> list[dict]:
    """The settings in use, read from the profile (same list as the classic Monitoring page)."""
    d = profile.detection
    rows = [
        ("M1", d.rules.stale.control_id, "detection.rules.stale.min_identical", "Stale series: identical values in a row", d.rules.stale.min_identical),
        ("M1", d.rules.cross_series.control_id, "detection.rules.cross_series.max_implied_gdp_change_pct", "Cross-series: largest implied GDP change (%)", d.rules.cross_series.max_implied_gdp_change_pct),
        ("M2", d.robust_z.control_id, "detection.robust_z.threshold", "Robust z-score alert limit", d.robust_z.threshold),
        ("M2", d.robust_z.control_id, "detection.robust_z.high_if_score_at_least", "Robust z-score: High severity from", d.robust_z.high_if_score_at_least),
        ("M2", d.robust_z.control_id, "detection.robust_z.window", "History window (quarters)", d.robust_z.window),
        ("M3", d.changepoint.control_id, "detection.changepoint.min_relative_shift", "Change-point: minimum relative shift", d.changepoint.min_relative_shift),
        ("M3", d.changepoint.control_id, "detection.changepoint.min_duration_quarters", "Change-point: minimum duration (quarters)", d.changepoint.min_duration_quarters),
        ("M3", d.changepoint.control_id, "detection.changepoint.penalty", "Change-point penalty", d.changepoint.penalty),
        ("M4", d.peers.control_id, "detection.peers.threshold", "Peer divergence alert limit", d.peers.threshold),
        ("M4", d.peers.control_id, "detection.peers.window", "History window (quarters)", d.peers.window),
        ("M5", None, "detection.iforest.enabled", "Isolation forest switched on", d.iforest.enabled),
        ("EV", "EV-01", "evidence.completion_threshold_pct", "Evidence completion minimum (%)", profile.evidence.completion_threshold_pct),
        ("EV", "EV-04", "evidence.replay_score_tolerance", "Replay score tolerance", profile.evidence.replay_score_tolerance),
    ]
    return [{"method": m, "control_id": c, "param": p, "setting": s, "value": v} for m, c, p, s, v in rows]


# --------------------------------------------------------------------------- settings
def settings_payload(active: dict, profile: Any) -> dict:
    return views.json_safe({"active": active, "profile_id": profile.id, "version": profile.version,
                            "content": profile.model_dump(mode="json"), "thresholds": thresholds(profile)})


def catalogue_payload(cat: Any, path: Path) -> dict:
    """Catalogue as stored; each control also gets ``name_fr`` (French display name from
    config/french_texts_v1.0.yaml, decision D-086; null if none). The catalogue file is unchanged."""
    from aegis.pipeline.explain_fr import control_names_fr

    d = cat.model_dump(mode="json")
    names_fr = control_names_fr()
    controls = [dict(c, name_fr=names_fr.get(str(c.get("id")))) if isinstance(c, dict) else c
                for c in d.get("controls") or []]
    return views.json_safe({"file": Path(path).name, **(d.get("catalogue") or {}),
                            "severity_levels": d.get("severity_levels"), "controls": controls})


# --------------------------------------------------------------------------- message -> field
RT_FIELD_HINTS = (
    ("A reviewer ID", "reviewer_id"), ("Format order", "format_order"), ("Label must", "label"),
    ("Choose between", "n_alerts"), ("The run has only", "n_alerts"), ("Alert(s) not in run", "alert_ids"),
    ("Format must", "format"), ("Alert ", "alert_id"), ("Status must", "status"), ("Seconds must", "seconds"),
)
CHANGE_FIELD_HINTS = (
    ("'requested by'", "requested_by"), ("A reason", "reason"), ("The setting to change", "param"),
    ("Setting '", "param"), ("' is managed by", "param"), ("' is a group", "param"),
    ("New value", "value"), ("' already has the value", "value"), ("The new value makes", "value"),
)


def field_for(message: str, hints: tuple) -> Optional[str]:
    for text, field in hints:
        if text in message:
            return field
    return None


__all__ = ["filter_runs", "monitoring_payload", "thresholds", "settings_payload", "catalogue_payload",
           "field_for", "RT_FIELD_HINTS", "CHANGE_FIELD_HINTS"]
