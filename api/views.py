"""Read-only views of saved runs for the web API (docs/05_UI_REDESIGN.md §3, docs/API.md).

Only reshapes what ``aegis.pipeline.runs`` already reads (FR-UI-01, FR-UI-05, FR-UI-06,
FR-REV-03 current status, FR-EVD-01 evidence versions). No business rule is computed here: statuses,
severities, completion and control results are copied from the saved run files as they are.
Official names (statuses, severities, review statuses) are returned unchanged; the interface maps
them to simple words (web/src/lib/words.ts).
"""
from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any, Optional

from aegis.pipeline import runs as aegis_runs
from aegis.pipeline.explain_fr import control_name_fr

log = logging.getLogger("aegis.api")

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


def run_list_row(row: dict, import_key: Optional[str] = None) -> dict:
    """One row of GET /api/runs: aegis.pipeline.runs.list_runs() row without the local folder path,
    plus ``frozen`` / ``evaluated`` flags (presence of frozen.json / evaluation.json). Runs on an
    imported file (dataset == ``import_key``, D-060) also get import_file_name / import_saved_name."""
    d = Path(row.get("run_dir") or "")
    out = {k: v for k, v in row.items() if k != "run_dir"}
    out["frozen"] = bool(row.get("run_dir")) and (d / "frozen.json").is_file()
    out["evaluated"] = bool(row.get("run_dir")) and (d / "evaluation.json").is_file()
    if import_key and row.get("dataset") == import_key and row.get("run_dir"):
        from api.imports_view import import_names

        out.update(import_names(d))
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
        warn_recs = [r for r in log if r.get("stage") == key and r.get("event") == "warning"]
        warnings = len(warn_recs)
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
            # D-18: the warning texts of this step, verbatim from execution_log.jsonl, in log order
            "warning_messages": [{"control_id": r.get("control_id"), "message": r.get("message")}
                                 for r in warn_recs],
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
                 "warning_messages": [], "message": None})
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
                 "warning_messages": [], "message": ev_fail.get("message") if ev_fail else None})
    return rows


def run_detail(run_dir: Path, import_key: Optional[str] = None) -> dict:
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
            # load checks LD-01..05 as written by stage 1 (e.g. the LD-04 row-count warning)
            "expected_rows": stage1.get("expected_rows"),
            "load_checks": [{"control_id": c.get("control_id"), "name": c.get("name"),
                             "name_fr": control_name_fr(c.get("control_id")),
                             "result": c.get("result"), "detail": c.get("detail")}
                            for c in (stage1.get("checks") or []) if isinstance(c, dict)],
            "warnings": [r.get("message") for r in log
                         if r.get("event") == "warning" and r.get("stage") in ("load", "quality")],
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
    if import_key and out.get("dataset") == import_key:  # D-060: present only for imported runs
        from api.imports_view import import_names

        out.update(import_names(Path(run_dir), stage1))
    return json_safe(out)


def read_json(path: Path) -> Any:
    """Content of a JSON file, or None if missing/unreadable (never raises)."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).is_file() else None
    except (OSError, ValueError):
        return None


def read_log(run_dir: Path) -> list[dict]:
    """Records of execution_log.jsonl; a half-written last line (run in progress) is skipped."""
    out: list[dict] = []
    try:
        with open(Path(run_dir) / "execution_log.jsonl", "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    out.append(rec)
    except OSError:
        return []
    return out


def empty_stages(starting: bool) -> list[dict]:
    """The 6 steps before the run folder exists: the first one is starting (job running)."""
    return [{"key": k, "status": "running" if (starting and i == 0) else "not_run",
             "started_at": None, "ended_at": None, "duration_s": None, "rows_in": None,
             "rows_out": None, "warnings": 0, "warning_messages": [], "message": None} for i, k in enumerate(STAGE_KEYS)]


def job_stages(run_dir: Path, running: bool) -> list[dict]:
    """The 6 steps of a run while it is being produced (GET /api/jobs/{id}); reads only the
    execution log and the evidence folder names, so polling stays cheap."""
    run_dir = Path(run_dir)
    log_recs = read_log(run_dir)
    explain_end = _last(log_recs, "explain", "end")
    n_alerts = explain_end.get("alerts") if explain_end else None
    has_alerts = explain_end is not None  # stage4_alerts.json is written before the stage ends
    n_alerts = n_alerts if isinstance(n_alerts, int) else 0
    has_ev = bool(aegis_runs.evidence_dirs(run_dir))
    rows = _stage_rows(log_recs, "RUNNING" if running else "", has_alerts, n_alerts, n_alerts,
                       has_ev, False)
    ev = rows[-1]
    if running and ev["status"] == "done":  # the evidence folder exists before it is complete
        ev["status"] = "running"
    if running and not any(r["status"] in ("running", "failed") for r in rows):
        # between two stages: show the next one as running, never a flash of "nothing started"
        nxt = next((r for r in rows if r["key"] != "review" and r["status"] == "not_run"), None)
        if nxt is not None:
            nxt["status"] = "running"
    return rows


def dataset_info(key: str, app_settings: Any, profile: Any) -> dict:
    """One item of GET /api/datasets: what the data file contains, from its meta file (written by
    the data engineer, never any error information) completed with the active profile."""
    meta_path = app_settings.dataset_meta(key)
    file_path = app_settings.dataset_file(key)
    meta = read_json(meta_path)
    meta = meta if isinstance(meta, dict) else {}
    countries = meta.get("countries") if isinstance(meta.get("countries"), dict) else profile.countries
    periods = meta.get("periods") if isinstance(meta.get("periods"), dict) else {}
    units_meta = meta.get("units") if isinstance(meta.get("units"), dict) else {}
    series = []
    for name, spec in profile.series.items():
        um = units_meta.get(name) if isinstance(units_meta.get(name), dict) else {}
        series.append({"key": name, "unit": um.get("unit") or spec.unit,
                       "label": um.get("label") or spec.label})
    return json_safe({
        "key": key,
        "file_name": meta.get("file_name") or file_path.name,
        "file_found": file_path.is_file(),
        "version": meta.get("version"),
        "rows": meta.get("row_count"),
        "countries": list(countries),
        "country_names": dict(countries),
        "series": series,
        "first_period": periods.get("first") or profile.periods.first,
        "last_period": periods.get("last") or profile.periods.last,
        "download_date": meta.get("download_date"),
        "sha256": meta.get("sha256"),
        "derived_from_reference": bool(meta.get("derived_from")),
        "sources": [{"dataset": x.get("dataset"), "url": x.get("url")}
                    for x in (meta.get("sources") or []) if isinstance(x, dict)],
    })


__all__ = ["dataset_info", "STAGE_KEYS", "json_safe", "run_list_row", "run_detail", "read_json", "read_log",
           "empty_stages", "job_stages", "log"]
