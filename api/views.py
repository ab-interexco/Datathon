"""Read-only views of saved runs for the web API (docs/05_UI_REDESIGN.md §3, docs/API.md).

Only reshapes what ``aegis.pipeline.runs`` already reads (FR-UI-01, FR-UI-05, FR-UI-06,
FR-REV-03 current status, FR-EVD-01 evidence versions). No business rule is computed here: statuses,
severities, completion and control results are copied from the saved run files as they are.
Official names (statuses, severities, review statuses) are returned unchanged; the interface maps
them to simple words (web/src/lib/words.ts).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Optional

from aegis.pipeline import runs as aegis_runs

# Pipeline stages in the order of the 6 steps shown in the interface (FR-UI-01).
STAGE_KEYS = ("load", "quality", "detect", "explain", "review", "evidence")
_PIPELINE_STAGES = ("load", "quality", "detect", "explain")


def json_safe(value: Any) -> Any:
    """Replace NaN/inf by None so every answer is valid JSON (recursively)."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    return value


def run_list_row(row: dict) -> dict:
    """One row of GET /api/runs: aegis.pipeline.runs.list_runs() row without the local folder path,
    plus ``frozen`` / ``evaluated`` flags (presence of frozen.json / evaluation.json)."""
    d = Path(row.get("run_dir") or "")
    out = {k: v for k, v in row.items() if k != "run_dir"}
    out["frozen"] = bool(row.get("run_dir")) and (d / "frozen.json").is_file()
    out["evaluated"] = bool(row.get("run_dir")) and (d / "evaluation.json").is_file()
    return json_safe(out)


def _last(records: list[dict], stage: str, event: str) -> Optional[dict]:
    hit = None
    for r in records:
        if r.get("stage") == stage and r.get("event") == event:
            hit = r
    return hit


def _stage_rows(log: list[dict], status: str, has_alerts_file: bool, n_alerts: int, n_open: int,
                has_evidence: bool, evidence_failed: bool) -> list[dict]:
    """Status of the 6 steps, read from execution_log.jsonl (FR-EVD-12 stage start/end/failure).

    status values: done | failed | running | waiting (decisions still open) | not_needed (no alert to
    decide) | not_run.
    """
    rows: list[dict] = []
    running = status == "RUNNING"
    for key in _PIPELINE_STAGES:
        start, end, fail = _last(log, key, "start"), _last(log, key, "end"), _last(log, key, "failure")
        warnings = sum(1 for r in log if r.get("stage") == key and r.get("event") == "warning")
        if fail is not None:
            st, rec = "failed", fail
        elif end is not None:
            st, rec = "done", end
        elif start is not None and running:
            st, rec = "running", start
        else:
            st, rec = "not_run", None
        rows.append({
            "key": key, "status": st,
            "started_at": start.get("ts") if start else None,
            "ended_at": (end or fail or {}).get("ts"),
            "duration_s": (end or {}).get("duration_s"),
            "rows_in": (end or {}).get("rows_in"),
            "rows_out": (end or {}).get("rows_out"),
            "warnings": warnings,
            "message": rec.get("message") if rec else None,
        })
    # Step 5 "You decide" is the human review (stage 5): it is never run by the pipeline itself.
    if not has_alerts_file:
        rev = "not_run"
    elif n_alerts == 0:
        rev = "not_needed"
    else:
        rev = "waiting" if n_open > 0 else "done"
    rows.append({"key": "review", "status": rev, "started_at": None, "ended_at": None,
                 "duration_s": None, "rows_in": None, "rows_out": None, "warnings": 0,
                 "message": None})
    ev_start = _last(log, "evidence", "start")
    ev_fail = _last(log, "evidence", "failure")
    if evidence_failed or ev_fail is not None:
        ev = "failed"
    elif has_evidence:
        ev = "done"
    elif ev_start is not None:
        ev = "running"
    else:
        ev = "not_run"
    rows.append({"key": "evidence", "status": ev,
                 "started_at": ev_start.get("ts") if ev_start else None,
                 "ended_at": ev_fail.get("ts") if ev_fail else None,
                 "duration_s": None, "rows_in": None, "rows_out": None, "warnings": 0,
                 "message": ev_fail.get("message") if ev_fail else None})
    return rows


def run_detail(run_dir: Path) -> dict:
    """Body of GET /api/runs/{run_id} (identity, status, stages, counts, evidence, frozen,
    evaluated, replays). Built only from aegis.pipeline.runs.load_run/run_summary."""
    summary = aegis_runs.run_summary(run_dir)
    data = aegis_runs.load_run(run_dir)
    ident = data.get("identity") if isinstance(data.get("identity"), dict) else {}
    stage1 = data.get("stage1") if isinstance(data.get("stage1"), dict) else {}
    stage2 = data.get("stage2") if isinstance(data.get("stage2"), dict) else {}
    s2_counts = stage2.get("counts") if isinstance(stage2.get("counts"), dict) else {}
    alerts = data.get("alerts") if isinstance(data.get("alerts"), list) else None
    groups = data.get("groups") if isinstance(data.get("groups"), list) else None
    current = data.get("current_status") or {}
    log = [r for r in (data.get("execution_log") or []) if isinstance(r, dict)]

    by_method: Optional[dict] = None
    status_counts: Optional[dict] = None
    n_open = 0
    if alerts is not None:
        by_method = {}
        status_counts = {"New": 0, "Confirmed anomaly": 0, "Expected movement": 0,
                         "False positive": 0, "Deferred": 0}
        for a in alerts:
            if not isinstance(a, dict):
                continue
            m = a.get("method")
            if m:
                by_method[m] = by_method.get(m, 0) + 1
            st = current.get(a.get("alert_id"), a.get("review_status") or "New")
            status_counts[st] = status_counts.get(st, 0) + 1
        n_open = status_counts.get("New", 0)
    n_alerts = len(alerts) if alerts is not None else 0

    versions = data.get("evidence_versions") or []
    latest = versions[-1] if versions else None
    comp = latest.get("completeness") if latest and isinstance(latest.get("completeness"), dict) else {}
    controls = comp.get("controls") if isinstance(comp.get("controls"), dict) else {}

    failure = next((r for r in log if r.get("event") == "failure"), None)
    frozen = data.get("frozen") if isinstance(data.get("frozen"), dict) else None
    evaluation = data.get("evaluation") if isinstance(data.get("evaluation"), dict) else None
    replays = [r for r in (data.get("replays") or []) if isinstance(r, dict)]
    last_replay = replays[-1] if replays else None

    out = {
        "run_id": summary.get("run_id") or data.get("run_id"),
        "status": summary.get("status"),
        "recorded_status": summary.get("recorded_status"),
        "dataset": summary.get("dataset"),
        "run_by": summary.get("run_by"),
        "started_at": summary.get("started_at"),
        "ended_at": summary.get("ended_at"),
        "profile_id": ident.get("profile_id"),
        "profile_version": summary.get("profile_version"),
        "catalogue_version": summary.get("catalogue_version"),
        "checklist_version": ident.get("checklist_version"),
        "aegis_version": ident.get("aegis_version"),
        "replay_of": summary.get("replay_of"),
        "retention_until": ident.get("retention_until"),
        "failure_message": failure.get("message") if failure else None,
        "input": {
            "file_name": stage1.get("file_name"),
            "dataset_version": stage1.get("dataset_version"),
            "sha256": stage1.get("sha256"),
            "row_count": stage1.get("row_count"),
            "download_date": stage1.get("download_date"),
            "data_age_days": stage1.get("data_age_days"),
        },
        "stages": _stage_rows(log, summary.get("status") or "", alerts is not None, n_alerts, n_open,
                              bool(versions), aegis_runs.evidence_failed(Path(run_dir))),
        "counts": {
            "rows_loaded": stage1.get("row_count"),
            "rows_excluded": s2_counts.get("rows_excluded"),
            "rows_clean": s2_counts.get("rows_passed"),
            "alerts_total": summary.get("alerts_total"),
            "groups_total": len(groups) if groups is not None else None,
            "alerts_by_severity": summary.get("alerts_by_severity"),
            "alerts_by_method": by_method,
            "review_status": status_counts,
            "alerts_decided": (n_alerts - n_open) if alerts is not None else None,
            "alerts_open": n_open if alerts is not None else None,
            "decisions_recorded": len(data.get("reviews") or []),
        },
        "evidence": {
            "version": summary.get("evidence_version"),
            "versions": [v.get("version") for v in versions],
            "status": summary.get("evidence_status"),
            "completion_pct": summary.get("completion_pct"),
            "threshold_pct": comp.get("threshold_pct"),
            "missing_count": comp.get("missing_count"),
            "blockers": comp.get("blockers") if isinstance(comp.get("blockers"), list) else None,
            "status_reason": comp.get("status_reason"),
            "controls": {k: (v.get("result") if isinstance(v, dict) else v) for k, v in controls.items()},
        },
        "frozen": frozen is not None,
        "frozen_at": frozen.get("frozen_at") if frozen else None,
        "evaluated": evaluation is not None,
        "evaluated_at": evaluation.get("evaluated_at") if evaluation else None,
        "replays": {
            "count": len(replays),
            "last": None if last_replay is None else {
                "original_run_id": last_replay.get("original_run_id"),
                "replay_run_id": last_replay.get("replay_run_id"),
                "identical": last_replay.get("identical"),
                "max_score_diff": last_replay.get("max_score_diff"),
                "tolerance": last_replay.get("tolerance"),
                "replayed_at": last_replay.get("replayed_at"),
                "message": last_replay.get("message"),
            },
        },
    }
    return json_safe(out)


__all__ = ["STAGE_KEYS", "json_safe", "run_list_row", "run_detail"]
