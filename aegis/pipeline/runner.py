"""Runner: one call executes stages 1 -> 2 -> 3 -> 4 -> 6 and returns a RunResult.

SRS: NFR-02 (the interface and the command line call this same function), FR-LOAD-04 / FR-EVD-12
(a stage failure stops the run with status FAILED_<STAGE>, keeps the partial pack and still builds
the evidence), FR-DET-07 / FR-DET-09 (model evidence, skipped methods logged), FR-DET-08 (ranking),
FR-EVD-04 (zero counts written as 0), NFR-03 / NFR-04 (deterministic, < 60 s). Decision D-013
(run.json final before the evidence pack is built, so the manifest hashes the final identity).

Order of writes in the run folder:
    run.json (RUNNING) -> config_snapshot/ -> input/ -> stage1_load.json -> stage2_quality.json +
    stage2_clean.csv -> stage3_detect.json + model_evidence.json -> stage4_alerts.json + .csv ->
    run.json (final) -> evidence_v1/
``execution_log.jsonl`` receives its last record ("evidence start") before evidence_v1 is built, so
the hash in the manifest stays valid. It is only appended afterwards if building evidence crashes.
"""
from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any, Callable, Optional

from aegis.config import AppSettings, period_to_index, resolve_path
from aegis.context import RunContext, create_run_context
from aegis.io_utils import to_jsonable
from aegis.models import (
    RUN_COMPLETED,
    RUN_FAILED_EVIDENCE,
    STAGE_FAILURE_STATUS,
    RunRequest,
    RunResult,
    make_alert_id,
    make_group_id,
)
from aegis.pipeline.explain import stage_explain
from aegis.pipeline.load import stage_load
from aegis.pipeline.quality import stage_quality

DETECT_FILE = "stage3_detect.json"
MODEL_EVIDENCE_FILE = "model_evidence.json"
DETECTION_METHODS = ("M1", "M2", "M3", "M4", "M5")


class StageFailed(Exception):
    """A stage ended with a blocking control failure (not a crash)."""

    def __init__(self, stage: str, reason: str):
        super().__init__(reason)
        self.stage = stage
        self.reason = reason


def _optional(module: str, func: str) -> Optional[Callable[..., Any]]:
    """The function if its module exists; None if the module (or function) is not built yet.
    A missing import INSIDE an existing module is a real problem and is raised."""
    try:
        mod = importlib.import_module(module)
    except ModuleNotFoundError as exc:
        if exc.name and (module == exc.name or module.startswith(exc.name + ".")):
            return None
        raise
    fn = getattr(mod, func, None)
    return fn if callable(fn) else None


def _meta_for(ctx: RunContext) -> Optional[Path]:
    """Dataset meta: explicit request path; else <stem>.meta.json next to an input override
    (replay of a saved input); else the meta of the dataset in app settings."""
    req = ctx.request
    if req.meta_path:
        return resolve_path(req.meta_path)
    if req.input_path:
        sibling = ctx.dataset_file.with_name(ctx.dataset_file.stem + ".meta.json")
        if sibling.is_file():
            return sibling
    if req.dataset in ctx.app_settings.datasets:
        return ctx.app_settings.dataset_meta(req.dataset)
    return None


def _m0_model_evidence(ctx: RunContext) -> dict:
    """Model evidence entry for the data-quality rules (M0), parameters from the profile."""
    p = ctx.profile
    return {
        "method": "M0",
        "name": "Data-quality rules (DQ-01 to DQ-05)",
        "version": "; ".join(f"{cid} v{ctx.catalogue.control(cid).version}"
                             for cid in ("DQ-01", "DQ-02", "DQ-03", "DQ-04", "DQ-05")),
        "parameters": {
            "periods": {"first": p.periods.first, "last": p.periods.last,
                        "expected_quarters_per_series": p.periods.expected_quarters_per_series},
            "limits": {s: {"min": spec.limits.min, "max": spec.limits.max}
                       for s, spec in p.series.items()},
            "stop_if_excluded_pct_above": p.quality.stop_if_excluded_pct_above,
        },
        "history_window": f"whole dataset ({p.periods.first} to {p.periods.last})",
        "seed": None,
        "seed_note": "not applicable: deterministic rules, no randomness",
    }


def _fallback_rank(raw: list[dict], profile) -> tuple[list[dict], list[dict]]:
    """Ranking used only while aegis.detection.ranking is not available (FR-DET-08, D-006)."""
    weights = profile.ranking.severity_weight
    alerts = []
    for a in raw:
        a = dict(a)
        a.setdefault("alert_id", make_alert_id(a["anomaly_code"], a["country"], a["series"],
                                               a["period"], a["method"]))
        a.setdefault("group_id", make_group_id(a["country"], a["series"], a["period"]))
        alerts.append(a)
    groups: dict[str, dict] = {}
    for a in alerts:
        g = groups.setdefault(a["group_id"], {
            "group_id": a["group_id"], "series_id": a["series_id"], "country": a["country"],
            "series": a["series"], "period": a["period"], "severity": a["severity"],
            "max_norm_score": 0.0, "methods": set(), "alert_ids": []})
        norm = (a["score"] / a["threshold"]) if a.get("score") is not None and a.get("threshold") \
            else 1.0
        g["max_norm_score"] = max(g["max_norm_score"], float(norm))
        if weights.get(a["severity"], 0) > weights.get(g["severity"], 0):
            g["severity"] = a["severity"]
        g["methods"].add(a["method"])
        g["alert_ids"].append(a["alert_id"])
    order = sorted(groups.values(), key=lambda g: (-weights.get(g["severity"], 0),
                                                   -g["max_norm_score"], -len(g["methods"]),
                                                   g["group_id"]))
    for i, g in enumerate(order, start=1):
        g["rank"] = i
        g["methods"] = sorted(g["methods"])
        g["alert_ids"] = sorted(g["alert_ids"])
    rank_of = {g["group_id"]: g["rank"] for g in order}
    for a in alerts:
        a["rank"] = rank_of[a["group_id"]]
    return alerts, order


def _detect(ctx: RunContext, clean_df) -> dict:
    """Stage 3 through aegis.detection (pure); the runner writes its files."""
    run_detection = _optional("aegis.detection", "run_detection")
    available = run_detection is not None
    if available:
        result = run_detection(clean_df.copy(), ctx.profile, ctx.catalogue) or {}
    else:
        result = {"alerts": [], "methods_run": [], "model_evidence": [],
                  "skipped": [{"method": m, "series_id": "ALL",
                               "reason": "detection module not available yet"}
                              for m in DETECTION_METHODS]}
    alerts = list(result.get("alerts") or [])
    skipped = list(result.get("skipped") or [])
    model_ev = list(result.get("model_evidence") or [])
    # FR-DET-09: skipped methods in the step log, grouped per method and reason
    agg: dict[tuple[str, str], list[str]] = {}
    for s in skipped:
        agg.setdefault((str(s.get("method")), str(s.get("reason"))), []).append(str(s.get("series_id")))
    for (method, reason), sids in sorted(agg.items()):
        ctx.warn("detect", f"method_skipped: {method} on {len(sids)} series ({reason})",
                 method=method, reason=reason, series_ids=sorted(sids))
    by_method: dict[str, int] = {}
    for a in alerts:
        by_method[a.get("method", "?")] = by_method.get(a.get("method", "?"), 0) + 1
    ctx.write_json(DETECT_FILE, {
        "run_id": ctx.run_id,
        "stage": "detect",
        "detection_available": available,
        "methods_run": list(result.get("methods_run") or []),
        "method_skipped": skipped,
        "alerts": alerts,
        "counts": {"alerts": len(alerts), "by_method": dict(sorted(by_method.items())),
                   "skipped": len(skipped)},
        "rows_in": int(len(clean_df)),
    })
    ctx.write_json(MODEL_EVIDENCE_FILE, {
        "run_id": ctx.run_id,
        "random_seed": ctx.seed,
        "methods": [_m0_model_evidence(ctx)] + model_ev,
    })
    return {"alerts": alerts, "skipped": skipped, "available": available}


def _rank(ctx: RunContext, raw: list[dict]) -> tuple[list[dict], list[dict]]:
    rank_and_group = _optional("aegis.detection.ranking", "rank_and_group")
    if rank_and_group is None:
        ctx.warn("rank", "Ranking module not available yet: simple built-in ranking used")
        return _fallback_rank(raw, ctx.profile)
    alerts, groups = rank_and_group(raw, ctx.profile)
    return list(alerts), [to_jsonable(g) for g in groups]


def _sort_raw(raw: list[dict]) -> list[dict]:
    """Stable, input-independent order before ranking (determinism, FR-DET-10)."""
    def key(a: dict) -> tuple:
        try:
            p = period_to_index(a.get("period", ""))
        except ValueError:
            p = -1
        return (a.get("series_id", ""), p, a.get("method", ""), a.get("reason_code", ""))
    return sorted(raw, key=key)


def _as_int(v: Any) -> Optional[int]:
    """Evidence version as an int (accepts 1, "1" or "v1")."""
    try:
        return None if v is None else int(str(v).lstrip("vV"))
    except ValueError:
        return None


def _as_float(v: Any) -> Optional[float]:
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def run(request: RunRequest, *, app_settings: Optional[AppSettings] = None,
        now_fn: Optional[Callable] = None) -> RunResult:
    """Run stages 1-4 and 6 for one dataset and return the summary (used by UI and CLI).

    Raises only before the run folder exists (invalid settings -> ConfigError, unknown dataset,
    dataset file not found). Every later problem ends as a FAILED_<STAGE> status in the result.
    """
    ctx = create_run_context(request, app_settings=app_settings, now_fn=now_fn)
    res: dict[str, Any] = {"rows_loaded": 0, "checks": [], "alerts": [], "message": ""}
    status = RUN_COMPLETED
    current = "load"
    try:
        current = "load"
        with ctx.stage("load") as info:
            lo = stage_load(ctx, ctx.dataset_file, _meta_for(ctx))
            res["rows_loaded"] = lo.rows
            res["checks"] += [c.result for c in lo.checks]
            info.update(rows_in=lo.rows, rows_out=lo.rows if lo.ok else 0,
                        checks={c.control_id: c.result for c in lo.checks})
            if not lo.ok:
                raise StageFailed("load", lo.failure_reason)

        current = "quality"
        with ctx.stage("quality") as info:
            q = stage_quality(ctx, lo.df)
            res["checks"] += [c.result for c in q.checks]
            info.update(rows_in=q.counts["rows_in"], rows_out=q.counts["rows_passed"],
                        rows_excluded=q.counts["rows_excluded"], alerts=len(q.alerts),
                        checks={c.control_id: c.result for c in q.checks})
            if not q.ok:
                raise StageFailed("quality", q.failure_reason)

        current = "detect"
        with ctx.stage("detect") as info:
            det = _detect(ctx, q.clean_df)
            info.update(rows_in=int(len(q.clean_df)), alerts=len(det["alerts"]),
                        methods_skipped=len(det["skipped"]))
            if not det["available"]:
                res["message"] = "Detection methods are not available yet; only data-quality alerts."

        current = "explain"
        with ctx.stage("explain") as info:
            ranked, groups = _rank(ctx, _sort_raw(q.alerts + det["alerts"]))
            explained = stage_explain(ctx, ranked, groups)
            res["alerts"] = explained
            n_incomplete = sum(1 for a in explained if a.explanation_status == "INCOMPLETE")
            res["checks"].append("FAIL" if n_incomplete else "PASS")  # EX-01
            info.update(alerts=len(explained), groups=len(groups),
                        explanation_incomplete=n_incomplete)
    except StageFailed as exc:
        status = STAGE_FAILURE_STATUS[exc.stage]
        res["message"] = f"Run stopped at stage {exc.stage}: {exc.reason}"
    except Exception as exc:  # noqa: BLE001 - a crash still produces a status and evidence
        status = STAGE_FAILURE_STATUS.get(current, STAGE_FAILURE_STATUS["load"])
        res["message"] = f"Run stopped at stage {current}: {type(exc).__name__}: {exc}"

    # ---- stage 6 evidence (FR-EVD-12: attempted whatever the status)
    build_evidence = None
    evidence_problem = ""
    try:
        build_evidence = _optional("aegis.evidence.pack", "build_evidence")
    except Exception as exc:  # noqa: BLE001
        evidence_problem = f"{type(exc).__name__}: {exc}"
    alerts = res["alerts"]
    by_sev = {"High": 0, "Medium": 0, "Low": 0}
    for a in alerts:
        by_sev[a.severity] = by_sev.get(a.severity, 0) + 1
    ctx.log("run", "end", f"Stages finished with status {status}", status=status,
            alerts=len(alerts), alerts_by_severity=by_sev)
    if build_evidence is None:
        ctx.warn("evidence", "Evidence module not available: no evidence pack built"
                 + (f" ({evidence_problem})" if evidence_problem else ""))
    else:
        ctx.log("evidence", "start", "Building evidence pack (result in evidence_v<k>/"
                "completeness.json)")
    ctx.finalize_run_identity(status)

    ev: dict = {}
    if build_evidence is not None:
        try:
            ev = build_evidence(ctx.run_dir, profile=ctx.profile, catalogue=ctx.catalogue,
                                trigger="run") or {}
        except Exception as exc:  # noqa: BLE001
            ctx.log("evidence", "failure", f"Evidence pack could not be built: {exc}",
                    error_type=type(exc).__name__)
            status = RUN_FAILED_EVIDENCE
            res["message"] = (res["message"] + " " if res["message"] else "") + \
                f"Evidence pack could not be built: {type(exc).__name__}: {exc}"
    else:
        res["message"] = (res["message"] + " " if res["message"] else "") + \
            "Evidence module not available yet."

    checks = res["checks"]
    if not res["message"] and status == RUN_COMPLETED:
        res["message"] = f"Run completed: {len(alerts)} possible issue(s) to review."
    return RunResult(
        run_id=ctx.run_id,
        status=status,
        run_dir=str(ctx.run_dir),
        rows_loaded=int(res["rows_loaded"]),
        checks_passed=checks.count("PASS"),
        checks_warned=checks.count("WARN"),
        checks_failed=checks.count("FAIL"),
        alerts_total=len(alerts),
        alerts_by_severity=by_sev,
        evidence_version=_as_int(ev.get("version")),
        completion_pct=_as_float(ev.get("completion_pct")),
        evidence_status=ev.get("status") if ev.get("status") in ("COMPLETE", "INCOMPLETE") else None,
        message=res["message"].strip(),
    )


__all__ = ["run", "StageFailed"]
