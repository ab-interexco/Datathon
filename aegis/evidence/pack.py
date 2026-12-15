"""Stage 6 – Evidence pack: build the next ``runs/<run_id>/evidence_v<k>/`` (never overwritten).

SRS: FR-EVD-01 (pack with the 10 components of brief Appendix B), FR-EVD-02 (manifest),
FR-EVD-03/04/05 (checklist, completion %, EV-01 threshold, EV-02 blockers, AN08 EVIDENCE_GAP),
FR-EVD-06 (JSON + readable report), FR-EVD-07 (environment.json), FR-EVD-08 (saved input checked),
FR-EVD-11 (retention from the profile), FR-EVD-12 (works on partial and failed runs),
FR-REV-04 (v2 after review keeps v1), NFR-06 (append-only), FR-GOV-02 (versions recorded).
Interfaces section 3: ``build_evidence(run_dir, *, profile=None, catalogue=None, trigger="run")``.
Decision D-007: AN08 is a run-level alert ``AN08-RUN-EVIDENCE-V<k>-EV``.

Files written in evidence_v<k>/:
    environment.json, summary_metrics.json, alerts_dataset.csv, reproduce.md, completeness.json,
    an08_alert.json (only when the pack is INCOMPLETE), report.html, manifest.json (last).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import platform
import sys
from collections import Counter
from datetime import datetime
from importlib import metadata
from pathlib import Path
from typing import Any, Optional

from aegis import io_utils
from aegis.config import PROJECT_ROOT, Catalogue, ConfigError, Profile, load_app_settings
from aegis.evidence import manifest as mf
from aegis.evidence.checklist import (
    PACK_COMPLETE,
    PACK_INCOMPLETE,
    Generated,
    checklist_meta,
    evaluate_checklist,
    validate_checklist,
    word_count,
)
from aegis.evidence.report import render_report
from aegis.evidence.runstate import (
    EVIDENCE_PREFIX,
    RunState,
    evidence_versions,
    load_run_state,
    read_yaml_file,
)
from aegis.models import (
    ANOMALY_CODES,
    METHOD_CODES,
    REASON_CODES,
    REASON_EVIDENCE_GAP,
    RUN_LEVEL_COUNTRY,
    RUN_LEVEL_PERIOD,
    RUN_LEVEL_SERIES,
    RUN_LEVEL_SERIES_ID,
    SEVERITIES,
    SRS_REVIEW_STATUSES,
    Alert,
    make_alert_id,
    make_group_id,
)
from aegis.version import AEGIS_VERSION

ENVIRONMENT_FILE = "environment.json"
SUMMARY_FILE = "summary_metrics.json"
ALERTS_DATASET_FILE = "alerts_dataset.csv"
REPRODUCE_FILE = "reproduce.md"
COMPLETENESS_FILE = "completeness.json"
AN08_FILE = "an08_alert.json"
REPORT_FILE = "report.html"
MANIFEST_FILE = "manifest.json"

TRIGGER_LABELS = {
    "run": "end of run",
    "failure": "after a failed stage",
    "review": "after review (close review and regenerate evidence)",
    "manual": "manual regeneration",
    "replay": "after replay",
}

ALERT_COLUMNS = [
    "rank", "group_id", "alert_id", "run_id", "series_id", "country", "series", "period",
    "observed_value", "method", "method_version", "control_id", "anomaly_code", "reason_code",
    "severity", "score", "threshold", "expected_low", "expected_high", "comparison_group",
    "summary", "explanation_status", "review_status", "review_version", "reviewer_id",
    "decided_at", "review_reason",
]
MISSING_SHOWN_IN_REPORT = 60


# --------------------------------------------------------------------------- environment (FR-EVD-07)
def git_commit(root: Path = PROJECT_ROOT) -> tuple[str, str]:
    """(commit hash or "no-git", note). Reads .git files directly: no subprocess."""
    git = Path(root) / ".git"
    if not git.is_dir():
        return "no-git", "No git repository in the project folder."
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref:"):
            return head, "Detached HEAD."
        ref = head.split(":", 1)[1].strip()
        ref_file = git / ref
        if ref_file.is_file():
            return ref_file.read_text(encoding="utf-8").strip(), f"Branch {ref.rsplit('/', 1)[-1]}."
        packed = git / "packed-refs"
        if packed.is_file():
            for line in packed.read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if len(parts) == 2 and parts[1] == ref:
                    return parts[0], f"Branch {ref.rsplit('/', 1)[-1]} (packed)."
        return "no-git", "Git repository has no commit yet."
    except OSError as exc:
        return "no-git", f"Git information could not be read: {exc}"


def installed_packages() -> list[dict]:
    """All installed distributions (equivalent of pip freeze) via importlib.metadata."""
    seen: dict[str, str] = {}
    for dist in metadata.distributions():
        name = (dist.metadata.get("Name") or "").strip()
        if name and name.lower() not in {k.lower() for k in seen}:
            seen[name] = dist.version
    return [{"name": n, "version": seen[n]} for n in sorted(seen, key=str.lower)]


def source_fingerprint(root: Path = PROJECT_ROOT) -> str:
    """SHA-256 over the AEGIS source files (path + file hash), useful when there is no git commit."""
    h = hashlib.sha256()
    pkg = Path(root) / "aegis"
    files = sorted(p for p in pkg.rglob("*") if p.is_file() and p.suffix in (".py", ".j2"))
    for p in files:
        h.update(p.relative_to(root).as_posix().encode("utf-8"))
        h.update(io_utils.sha256_file(p).encode("ascii"))
    return h.hexdigest()


def _method_versions(state: RunState) -> dict[str, str]:
    out: dict[str, str] = {}
    for rec in state.model_evidence or []:
        if isinstance(rec, dict) and rec.get("method"):
            out[str(rec["method"])] = str(rec.get("version", ""))
    prof = state.snapshot_profile or state.profile
    if not out and prof is not None:
        d = prof.detection
        out = {"M2": d.robust_z.version, "M3": d.changepoint.version, "M4": d.peers.version}
        if d.iforest.enabled:
            out["M5"] = d.iforest.version
    return out


def build_environment(state: RunState, k: int, now: datetime, trigger: str) -> dict:
    """environment.json content (FR-EVD-07)."""
    pk = installed_packages()
    commit, note = git_commit()
    prof = state.snapshot_profile or state.profile
    cat = state.snapshot_catalogue or state.catalogue
    cl = checklist_meta(state.checklist) if state.checklist else {}
    seeds: dict[str, Any] = {}
    if prof is not None:
        seeds["profile_random_seed"] = prof.random_seed
        seeds["iforest_random_seed"] = prof.detection.iforest.random_seed
        seeds["iforest_enabled"] = prof.detection.iforest.enabled
    seeds["methods"] = {str(r.get("method")): r.get("seed") for r in (state.model_evidence or [])
                        if isinstance(r, dict) and r.get("method")}
    cfg_files = []
    for kind, rel in state.snapshot_files.items():
        if rel:
            cfg_files.append({"kind": kind, "path": rel,
                              "sha256": io_utils.sha256_file(state.run_dir / rel)})
    return {
        "run_id": state.run_id,
        "evidence_version": k,
        "generated_at": now.isoformat(timespec="seconds"),
        "trigger": trigger,
        "python_version": sys.version,
        "python_version_short": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "packages": pk,
        "pip_freeze": [f"{p['name']}=={p['version']}" for p in pk],
        "git_commit": commit,
        "git_note": note,
        "aegis_version": AEGIS_VERSION,
        "aegis_source_sha256": source_fingerprint(),
        "versions": {
            "profile_id": prof.id if prof else None,
            "profile_version": prof.version if prof else None,
            "catalogue_version": cat.version if cat else None,
            "checklist_id": cl.get("id"),
            "checklist_version": cl.get("version"),
            "checklist_source": state.checklist_source,
            "matching_rule_version": state.matching_rule_version,
            "methods": _method_versions(state),
            "run_aegis_version": (state.run_json or {}).get("aegis_version") if isinstance(state.run_json, dict) else None,
        },
        "config_files": cfg_files,
        "seeds": seeds,
        "timezone": prof.review.timezone if prof else None,
    }


# --------------------------------------------------------------------------- alerts dataset & metrics
def _review_lookup(state: RunState) -> dict[str, dict]:
    return state.current_reviews()


def build_alert_rows(state: RunState) -> list[dict]:
    """One row per alert, in rank order, with its current review status (alerts_dataset.csv)."""
    cur = _review_lookup(state)
    rows = []
    for a in state.alerts:
        d = cur.get(a.get("alert_id", ""), {})
        er = a.get("expected_range") or [None, None]
        if not isinstance(er, (list, tuple)) or len(er) != 2:
            er = [None, None]
        rows.append({
            "rank": a.get("rank"),
            "group_id": a.get("group_id"),
            "alert_id": a.get("alert_id"),
            "run_id": a.get("run_id") or state.run_id,
            "series_id": a.get("series_id"),
            "country": a.get("country"),
            "series": a.get("series"),
            "period": a.get("period"),
            "observed_value": a.get("observed_value"),
            "method": a.get("method"),
            "method_version": a.get("method_version"),
            "control_id": a.get("control_id"),
            "anomaly_code": a.get("anomaly_code"),
            "reason_code": a.get("reason_code"),
            "severity": a.get("severity"),
            "score": a.get("score"),
            "threshold": a.get("threshold"),
            "expected_low": er[0],
            "expected_high": er[1],
            "comparison_group": ";".join(a.get("comparison_group") or []),
            "summary": a.get("summary"),
            "explanation_status": a.get("explanation_status", "COMPLETE"),
            "review_status": d.get("status") or "New",
            "review_version": d.get("version"),
            "reviewer_id": d.get("reviewer_id"),
            "decided_at": d.get("decided_at"),
            "review_reason": d.get("reason"),
        })
    rows.sort(key=lambda r: (r["rank"] if isinstance(r["rank"], int) else 10**9, str(r["alert_id"])))
    return rows


def alerts_csv_text(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=ALERT_COLUMNS, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in ALERT_COLUMNS})
    return buf.getvalue()


def _all_checks(state: RunState) -> list[dict]:
    out = []
    for stage, src in (("load", state.stage1), ("quality", state.stage2)):
        if isinstance(src, dict):
            for c in src.get("checks") or []:
                if isinstance(c, dict):
                    out.append({**c, "stage": stage})
    ex = state.stage4.get("ex01") if isinstance(state.stage4, dict) else None
    if isinstance(ex, dict) and ex.get("result"):
        out.append({"control_id": ex.get("control_id", "EX-01"),
                     "name": ex.get("name", "Explanation completeness"),
                     "result": ex["result"], "detail": ex.get("detail", ""), "stage": "explain"})
    return out


def build_summary_metrics(state: RunState, k: int, now: datetime) -> dict:
    """summary_metrics.json content. Every count is written, zeros included (FR-EVD-04)."""
    prof = state.profile
    statuses = list(prof.review.statuses) if prof is not None else list(SRS_REVIEW_STATUSES)
    checks = _all_checks(state)
    res = Counter(c.get("result") for c in checks)
    alerts = state.alerts
    cur = state.current_status()

    def zero(keys):
        return {key: 0 for key in keys}

    by_sev, by_meth = zero(SEVERITIES), zero(METHOD_CODES)
    by_an, by_reason, by_status = zero(ANOMALY_CODES), zero(REASON_CODES), zero(statuses)
    for a in alerts:
        for dct, key in ((by_sev, a.get("severity")), (by_meth, a.get("method")),
                         (by_an, a.get("anomaly_code")), (by_reason, a.get("reason_code")),
                         (by_status, cur.get(a.get("alert_id", ""), "New"))):
            if key is not None:
                dct[str(key)] = dct.get(str(key), 0) + 1

    st1 = state.stage1 if isinstance(state.stage1, dict) else {}
    counts = (state.stage2 or {}).get("counts") if isinstance(state.stage2, dict) else None
    counts = counts if isinstance(counts, dict) else {}
    st3 = state.stage3 if isinstance(state.stage3, dict) else {}
    skipped = st3.get("skipped") or []
    skipped_by_method = Counter(str(s.get("method")) for s in skipped if isinstance(s, dict))
    log = state.log or []
    decisions = [d for d in (state.reviews or []) if isinstance(d, dict)]
    rj = state.run_json if isinstance(state.run_json, dict) else {}

    return {
        "run_id": state.run_id,
        "evidence_version": k,
        "generated_at": now.isoformat(timespec="seconds"),
        "run_status": state.run_status,
        "dataset": state.dataset,
        "rows": {
            "loaded": int(st1.get("row_count") or 0),
            "rows_in": int(counts.get("rows_in") or 0),
            "rows_excluded": int(counts.get("rows_excluded") or 0),
            "rows_passed": int(counts.get("rows_passed") or 0),
        },
        "checks": {
            "total": len(checks),
            "PASS": res.get("PASS", 0),
            "WARN": res.get("WARN", 0),
            "FAIL": res.get("FAIL", 0),
            "by_control": {c.get("control_id", "?"): c.get("result") for c in checks},
        },
        "alerts": {
            "total": len(alerts),
            "groups": len(state.groups),
            "by_severity": by_sev,
            "by_method": by_meth,
            "by_anomaly_code": by_an,
            "by_reason_code": by_reason,
            "by_review_status": by_status,
            "explanation_incomplete": sum(1 for a in alerts if a.get("explanation_status") == "INCOMPLETE"),
            "unresolved": sum(1 for a in alerts if cur.get(a.get("alert_id", ""), "New") in ("New", "Deferred")),
        },
        "methods": {
            "run": list(st3.get("methods_run") or []),
            "skipped_count": len(skipped),
            "skipped_by_method": {m: skipped_by_method.get(m, 0) for m in METHOD_CODES} | dict(skipped_by_method),
        },
        "log": {
            "records": len(log),
            "warnings": sum(1 for r in log if isinstance(r, dict) and r.get("event") == "warning"),
            "failures": sum(1 for r in log if isinstance(r, dict) and r.get("event") == "failure"),
        },
        "reviews": {
            "decisions_recorded": len(decisions),
            "alerts_reviewed": len({d.get("alert_id") for d in decisions}),
        },
        "retention": {
            "years": rj.get("retention_years", prof.evidence.retention_years if prof else None),
            "until": rj.get("retention_until"),
        },
    }


# --------------------------------------------------------------------------- reproduce.md
def reproduce_text(state: RunState, k: int, env: dict) -> str:
    """reproduce.md: exact commands to verify and replay this run (FR-EVD-09, EV-04)."""
    rid = state.run_id
    prof = state.snapshot_profile or state.profile
    tol = prof.evidence.replay_score_tolerance if prof is not None else "see profile"
    lines = [
        f"# How to reproduce run {rid}",
        "",
        f"Evidence version {k}. Generated {env['generated_at']}.",
        "",
        "## What a replay does",
        "",
        "A replay reruns stages 1-4 (load, quality, detect, explain) from the saved input file in",
        f"`runs/{rid}/input/` and the saved settings in `runs/{rid}/config_snapshot/`, then compares",
        f"the alert IDs (must be identical) and scores (difference at most {tol}).",
        "The comparison is written as `replay_<new_run_id>.json` in this run folder and in the new run.",
        "",
        "## Commands (Windows, from the project folder)",
        "",
        "```bat",
        "setup.bat",
        f".venv\\Scripts\\python -m aegis verify {rid}",
        f".venv\\Scripts\\python -m aegis replay {rid}",
        "```",
        "",
        "## Commands (Linux / macOS)",
        "",
        "```sh",
        "python -m venv .venv && .venv/bin/python -m pip install -r requirements.txt",
        f".venv/bin/python -m aegis verify {rid}",
        f".venv/bin/python -m aegis replay {rid}",
        "```",
        "",
        "## Exact inputs of the run",
        "",
        "| File | SHA-256 |",
        "|---|---|",
    ]
    for rel in state.input_files:
        lines.append(f"| `{rel}` | `{io_utils.sha256_file(state.run_dir / rel)}` |")
    for c in env.get("config_files", []):
        lines.append(f"| `{c['path']}` | `{c['sha256']}` |")
    v = env.get("versions", {})
    lines += [
        "",
        "## Software",
        "",
        f"- Python {env.get('python_version_short')} ({env.get('python_implementation')}), {env.get('platform')}",
        f"- AEGIS {env.get('aegis_version')}, source fingerprint `{env.get('aegis_source_sha256')}`",
        f"- Git commit: `{env.get('git_commit')}` ({env.get('git_note')})",
        f"- Profile {v.get('profile_id')} v{v.get('profile_version')}, catalogue v{v.get('catalogue_version')}, "
        f"checklist v{v.get('checklist_version')}, matching rule v{v.get('matching_rule_version')}",
        f"- Methods: " + ", ".join(f"{m} {ver}" for m, ver in (v.get("methods") or {}).items()),
        f"- Random seed (profile): {env.get('seeds', {}).get('profile_random_seed')}",
        f"- Full package list: `{ENVIRONMENT_FILE}` (field `pip_freeze`); pinned versions: `requirements.txt`.",
        "",
        "## Integrity",
        "",
        f"`python -m aegis verify {rid}` recomputes every SHA-256 of `evidence_v{k}/manifest.json` and lists",
        "changed or missing files. Evidence is never overwritten: corrections create a new evidence version.",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- AN08 (FR-EVD-05, D-007)
def make_an08_alert(state: RunState, k: int, completeness: dict, catalogue: Optional[Catalogue],
                    max_words: Optional[int]) -> dict:
    """Run-level AN08 EVIDENCE_GAP alert listing the missing items (decision D-007)."""
    code = "AN08"
    ctl = "EV-02" if completeness["blockers"] else "EV-01"
    ctl_version = "1.0"
    if catalogue is not None:
        try:
            ctl_version = catalogue.control(ctl).version
        except KeyError:
            pass
    pct = completeness["pct"]
    thr = completeness["threshold_pct"]
    n_req = completeness["missing_required_count"]
    blockers = [b["id"] for b in completeness["blockers"]]
    blk = f" Blockers missing: {', '.join(blockers)}." if blockers else ""
    summary = (
        f"Evidence version {k} of this run is incomplete: {pct:.2f}% of applicable items are present "
        f"(limit {thr:g}%) and {n_req} required item(s) are missing.{blk} The results of this run "
        f"should not be relied on until the missing evidence is produced in a new evidence version. "
        f"The full list is in completeness.json."
    )
    if max_words is not None and word_count(summary) > max_words:
        summary = (f"Evidence version {k} of this run is incomplete: {pct:.2f}% present (limit {thr:g}%), "
                   f"{n_req} required item(s) and {len(blockers)} blocker(s) missing. See completeness.json.")
    factors = [f"Completion {pct:.2f}% vs threshold {thr:g}%",
               f"{n_req} required item(s) missing"]
    factors += [f"Blocker missing: {b['label']}" for b in completeness["blockers"]]
    for m in completeness["missing"][:10]:
        factors.append(f"Missing: {m['item_id']} ({m['detail']})" if m.get("detail") else f"Missing: {m['item_id']}")
    if len(completeness["missing"]) > 10:
        factors.append(f"... and {len(completeness['missing']) - 10} more missing item(s)")
    alert = Alert(
        alert_id=make_alert_id(code, RUN_LEVEL_COUNTRY, RUN_LEVEL_SERIES, f"V{k}", "EV"),
        group_id=make_group_id(RUN_LEVEL_COUNTRY, RUN_LEVEL_SERIES, f"V{k}"),
        run_id=state.run_id,
        series_id=RUN_LEVEL_SERIES_ID,
        country=RUN_LEVEL_COUNTRY,
        series=RUN_LEVEL_SERIES,
        period=RUN_LEVEL_PERIOD,
        observed_value=None,
        method="EV",
        method_version=f"{ctl} v{ctl_version}",
        control_id=ctl,
        anomaly_code=code,
        reason_code=REASON_EVIDENCE_GAP,
        score=float(pct),
        threshold=float(thr),
        severity="High",
        rank=None,
        reference_values={
            "evidence_version": k,
            "completion_pct": pct,
            "threshold_pct": thr,
            "numerator": completeness["numerator"],
            "denominator": completeness["denominator"],
            "missing_count": completeness["missing_count"],
            "missing_required_count": n_req,
            "blockers": blockers,
            "missing_items": [m["item_id"] for m in completeness["missing"]],
            "score_meaning": "score = completion percentage; threshold = required percentage",
        },
        supporting_observations=[
            {"series_id": "RUN.EVIDENCE.COMPLETION_PCT", "period": f"V{k}", "value": float(pct)},
            {"series_id": "RUN.EVIDENCE.MISSING_ITEMS", "period": f"V{k}",
             "value": float(completeness["missing_count"])},
            {"series_id": "RUN.EVIDENCE.BLOCKERS_MISSING", "period": f"V{k}", "value": float(len(blockers))},
        ],
        triggering_factors=factors,
        summary=summary,
    )
    return alert.model_dump(mode="json")


def _an08_row(an08: dict) -> dict:
    return {**{c: None for c in ALERT_COLUMNS}, **{k: an08.get(k) for k in ALERT_COLUMNS if k in an08},
            "review_status": an08.get("review_status", "New"), "explanation_status": "COMPLETE"}


# --------------------------------------------------------------------------- report context
def _thresholds(prof: Optional[Profile]) -> list[tuple[str, str]]:
    if prof is None:
        return []
    d, ev = prof.detection, prof.evidence
    return [
        ("M2 robust z-score: alert above", f"{d.robust_z.threshold:g}"),
        ("M2 robust z-score: High severity from", f"{d.robust_z.high_if_score_at_least:g}"),
        ("M2 history window / minimum", f"{d.robust_z.window} / {d.robust_z.min_history} quarters"),
        ("M3 change-point: penalty", f"{d.changepoint.penalty:g}"),
        ("M3 change-point: minimum relative shift", f"{d.changepoint.min_relative_shift:.0%}"),
        ("M3 change-point: minimum duration", f"{d.changepoint.min_duration_quarters} quarters"),
        ("M4 peers: alert above", f"{d.peers.threshold:g}"),
        ("M4 peers history window / minimum", f"{d.peers.window} / {d.peers.min_history} quarters"),
        ("DT-02 stale series: identical values in a row", f"{d.rules.stale.min_identical}"),
        ("DT-03 implied GDP change: alert above", f"{d.rules.cross_series.max_implied_gdp_change_pct:g}%"),
        ("Quality: stop if rows set aside above", f"{prof.quality.stop_if_excluded_pct_above:g}%"),
        ("LD-04 row count tolerance", f"{prof.load.row_tolerance_pct:g}% of {prof.load.expected_rows}"),
        ("LD-05 maximum data age", f"{prof.load.max_data_age_days} days"),
        ("EV-01 evidence completion threshold", f"{ev.completion_threshold_pct:g}%"),
        ("EV-04 replay score tolerance", f"{ev.replay_score_tolerance:g}"),
        ("Evidence retention", f"{ev.retention_years:g} years"),
    ]


def _stage_rows(state: RunState) -> list[dict]:
    rows: dict[str, dict] = {}
    for r in state.log or []:
        if not isinstance(r, dict):
            continue
        st = str(r.get("stage", ""))
        row = rows.setdefault(st, {"stage": st, "start": "", "end": "", "result": "started", "detail": ""})
        ev = r.get("event")
        if ev == "start" and not row["start"]:
            row["start"] = r.get("ts", "")
        elif ev == "end":
            row["end"] = r.get("ts", "")
            row["result"] = "finished"
            extra = [f"{key} {r[key]}" for key in ("rows_in", "rows_out", "alerts", "duration_s") if key in r]
            row["detail"] = ", ".join(extra)
        elif ev == "failure":
            row["end"] = r.get("ts", "")
            row["result"] = "FAILED"
            row["detail"] = str(r.get("message", ""))
    return list(rows.values())


def _report_context(state: RunState, k: int, now: datetime, trigger: str, env: dict, metrics: dict,
                    completeness: dict, an08: Optional[dict], alert_rows: list[dict],
                    run_entries: list[dict], generated_files: list[str]) -> dict:
    prof = state.snapshot_profile or state.profile
    cat = state.snapshot_catalogue or state.catalogue
    v = env["versions"]
    st1 = state.stage1 if isinstance(state.stage1, dict) else None
    methods = []
    for r in state.model_evidence or []:
        if isinstance(r, dict):
            params = json.dumps(r.get("parameters"), sort_keys=True, ensure_ascii=False, default=str)
            methods.append({
                "method": r.get("method", ""), "name": r.get("name", ""), "version": r.get("version", ""),
                "history_window": "–" if r.get("history_window") in (None, "") else r.get("history_window"),
                "seed": "not applicable" if r.get("seed") is None else r.get("seed"),
                "parameters": params if len(params) <= 220 else params[:217] + "...",
            })
    excl = Counter(e["reason"] for e in completeness["exclusions"])
    replays = []
    for name, obj in state.replays:
        replays.append({"file": name, "identical": obj.get("identical", obj.get("ids_identical", "–")),
                        "max_diff": obj.get("max_score_diff", obj.get("max_abs_score_diff", "–"))})
    rj = state.run_json if isinstance(state.run_json, dict) else {}
    tol = prof.evidence.replay_score_tolerance if prof is not None else "–"
    rid = state.run_id
    return {
        "run_id": rid,
        "evidence_version": k,
        "generated_at": now.isoformat(timespec="seconds"),
        "trigger_label": TRIGGER_LABELS.get(trigger, trigger),
        "dataset": state.dataset,
        "run_status": state.run_status,
        "run": rj,
        "input": st1,
        "input_files": state.input_files,
        "config": {
            "profile": f"{v.get('profile_id')} v{v.get('profile_version')} ({state.snapshot_files.get('profile') or 'no copy'})",
            "catalogue": f"v{v.get('catalogue_version')} ({state.snapshot_files.get('catalogue') or 'no copy'})",
            "checklist": f"v{v.get('checklist_version')} ({state.snapshot_files.get('checklist') or state.checklist_source})",
            "matching_rule": f"v{v.get('matching_rule_version')}" if v.get("matching_rule_version") else "–",
            "countries": [f"{c} ({n})" for c, n in prof.countries.items()] if prof else [],
            "series": list(prof.series) if prof else [],
            "thresholds": _thresholds(prof),
        },
        "methods": methods,
        "skipped": ((state.stage3 or {}).get("skipped") or []) if isinstance(state.stage3, dict) else [],
        "stages": _stage_rows(state),
        "checks": _all_checks(state),
        "metrics": metrics,
        "alerts": alert_rows,
        "an08": an08,
        "reviews": sorted(state.current_reviews().values(), key=lambda d: str(d.get("alert_id"))),
        "completeness": completeness,
        "missing_shown": completeness["missing"][:MISSING_SHOWN_IN_REPORT],
        "exclusion_summary": sorted(excl.items(), key=lambda x: (-x[1], x[0])),
        "environment": env,
        "replay_tolerance": tol,
        "reproduce_commands": [
            f".venv\\Scripts\\python -m aegis verify {rid}",
            f".venv\\Scripts\\python -m aegis replay {rid}",
        ],
        "replays": replays,
        "files": run_entries,
        "generated_files": generated_files,
        "catalogue_version": cat.version if cat else None,
    }


# --------------------------------------------------------------------------- main entry point
def _new_version_dir(run_dir: Path) -> tuple[int, Path]:
    """Create the next evidence_v<k> folder; never reuses an existing one (NFR-06)."""
    k = (max(evidence_versions(run_dir)) if evidence_versions(run_dir) else 0) + 1
    for _ in range(100):
        d = run_dir / f"{EVIDENCE_PREFIX}{k}"
        try:
            d.mkdir(parents=False, exist_ok=False)
            return k, d
        except FileExistsError:
            k += 1
    raise RuntimeError(f"Could not create a new evidence folder in {run_dir}")


def _expected_missing(state: RunState, checklist: dict) -> list[dict]:
    out = []
    for rel in checklist.get("expected_run_files") or []:
        if not state.exists(rel):
            out.append(mf.missing_entry(rel, f"Expected file {rel} not found"))
    for pat in checklist.get("expected_run_patterns") or []:
        if not list(state.run_dir.glob(pat["pattern"])):
            out.append(mf.missing_entry(pat["pattern"], f"{pat.get('label', 'File')} not found ({pat['pattern']})"))
    return out


def _previous_manifests(run_dir: Path, k: int) -> dict[int, dict]:
    out = {}
    for j in evidence_versions(run_dir):
        if j >= k:
            continue
        p = run_dir / f"{EVIDENCE_PREFIX}{j}" / MANIFEST_FILE
        if p.is_file():
            try:
                out[j] = io_utils.read_json(p)
            except (OSError, ValueError):
                continue
    return out


def _ev03_previous(run_dir: Path, k: int) -> dict:
    """EV-03 on the latest earlier evidence version (NOT_RUN for v1). D-021."""
    prev = [j for j in evidence_versions(run_dir)
            if j < k and (run_dir / f"{EVIDENCE_PREFIX}{j}" / MANIFEST_FILE).is_file()]
    if not prev:
        return {"result": "NOT_RUN", "detail": "No earlier evidence version to re-check.",
                "version_checked": None}
    from aegis.evidence.verify import verify

    v = verify(run_dir, version=prev[-1])
    return {"result": "PASS" if v["intact"] else "FAIL", "detail": v["message"],
            "version_checked": prev[-1], "changed": v["changed"], "missing": v["missing"]}


def _ev04_latest_replay(state: RunState) -> dict:
    """EV-04 outcome of the latest replay of this run (NOT_RUN if never replayed). D-021."""
    if not state.replays:
        return {"result": "NOT_RUN", "detail": "Not yet replayed.", "replay_file": None}
    name, rec = sorted(state.replays, key=lambda x: str(x[1].get("replayed_at", "")))[-1]
    ok = bool(rec.get("identical")) and rec.get("replay_status", "COMPLETED") == "COMPLETED"
    return {"result": "PASS" if ok else "FAIL", "detail": rec.get("message", ""), "replay_file": name,
            "max_score_diff": rec.get("max_score_diff"), "ids_identical": rec.get("ids_identical")}


def _shown_path(path: Optional[Path], run_dir: Path) -> str:
    if path is None:
        return "none"
    for base in (run_dir, PROJECT_ROOT):
        try:
            return Path(path).resolve().relative_to(Path(base).resolve()).as_posix()
        except ValueError:
            continue
    return str(path)


def append_only_rule(state: RunState, checklist: dict) -> tuple[list[str], list[str]]:
    """Append-only log files for a NEW evidence version (NFR-06, FR-EVD-10, decision D-071).

    The run's own checklist (its config_snapshot/ copy) gives the list. The active checklist named in
    the app settings may add file names (e.g. v1.1 adds ``ai_suggestions.jsonl``, the AI reviewer
    log of D-070): which files the application only ever appends to is a property of the software
    writing them, not an assessment setting, and a run started before v1.1 must not report its AI
    log as "changed" when it grows. Nothing is removed from the run's list, no checklist item is
    added, and growth is still accepted only when the recorded bytes are unchanged (prefix hash).
    Existing manifests keep their own list (verify reads the manifest), so earlier evidence
    versions verify exactly as before. Returns (file names, sources of the list).
    """
    names = [str(n) for n in (checklist.get("append_only_files") or [])]
    sources = [_shown_path(state.checklist_path, state.run_dir)]
    try:
        active = load_app_settings().checklist_path
    except ConfigError:
        return names, sources
    same = (state.checklist_path is not None and active.is_file()
            and active.resolve() == Path(state.checklist_path).resolve())
    if same or not active.is_file():
        return names, sources
    try:
        extra = [str(n) for n in (read_yaml_file(active).get("append_only_files") or [])
                 if str(n) not in names]
    except ConfigError:
        return names, sources
    if extra:
        names += extra
        sources.append(_shown_path(active, state.run_dir))
    return names, sources


def build_evidence(
    run_dir: str | Path,
    *,
    profile: Optional[Profile] = None,
    catalogue: Optional[Catalogue] = None,
    trigger: str = "run",
) -> dict:
    """Build the next evidence version of a run (stage 6). Works on completed, partial and failed runs.

    Returns ``{run_id, version, dir, completion_pct, status, status_reason, numerator, denominator,
    missing, missing_count, blockers, an08_alert, manifest}`` (interfaces section 3).
    Raises FileNotFoundError if the run folder does not exist, ConfigError if no evidence checklist
    can be read, RuntimeError if the files just written do not match the manifest.
    """
    run_dir = Path(run_dir).resolve()
    if not run_dir.is_dir():
        raise FileNotFoundError(f"The run folder does not exist: {run_dir}")
    state = load_run_state(run_dir, profile=profile, catalogue=catalogue)
    if state.checklist is None:
        raise ConfigError(
            f"No evidence checklist could be read for {state.run_id} (config_snapshot/ or default)")
    checklist = validate_checklist(state.checklist, str(state.checklist_path))
    append_only, append_only_sources = append_only_rule(state, checklist)
    checklist = {**checklist, "append_only_files": append_only}
    prof = state.profile
    # EV-01 threshold from the profile (NFR-01). Without any readable profile the strictest value
    # (100%) is used and this is written in completeness.json (threshold_source).
    threshold = float(prof.evidence.completion_threshold_pct) if prof is not None else 100.0
    threshold_source = ("profile evidence.completion_threshold_pct" if prof is not None
                        else "no readable profile: strictest value 100% used")
    max_words = int(prof.explanation.max_words) if prof is not None else None

    k, ev_dir = _new_version_dir(run_dir)
    ev_rel = ev_dir.name + "/"
    tz = state.tz
    now = datetime.now(tz) if tz is not None else datetime.now().astimezone()

    # 1. content built in memory first (so completeness can describe it before anything is written)
    env = build_environment(state, k, now, trigger)
    alert_rows = build_alert_rows(state)
    metrics = build_summary_metrics(state, k, now)
    reproduce = reproduce_text(state, k, env)
    run_files = mf.list_run_files(run_dir, exclude_prefixes=[ev_rel])
    run_entries = [mf.entry_for(run_dir, rel, tz) for rel in run_files]
    missing_files = _expected_missing(state, checklist)

    gen = Generated(
        evidence_version=k,
        report_html=True,  # confirmed below: set to False if the template cannot be rendered
        alerts_dataset=True,
        summary_metrics=True,
        reproduce_md=bool(reproduce),
        environment=env,
        manifest_entries=run_entries,
        missing_files=missing_files,
        previous_manifests=_previous_manifests(run_dir, k),
    )

    ev03 = _ev03_previous(run_dir, k)
    ev04 = _ev04_latest_replay(state)

    def assess() -> tuple[dict, Optional[dict]]:
        comp = evaluate_checklist(checklist, state, gen, threshold, max_words)
        meta = checklist_meta(checklist)
        comp = {
            "run_id": state.run_id,
            "evidence_version": k,
            "created_at": now.isoformat(timespec="seconds"),
            "trigger": trigger,
            "run_status": state.run_status,
            "checklist_id": meta["id"],
            "checklist_version": meta["version"],
            "checklist_effective_date": meta["effective_date"],
            "checklist_source": state.checklist_source,
            "control_ids": ["EV-01", "EV-02", "EV-03", "EV-04"],
            "threshold_source": threshold_source,
            **comp,
        }
        comp["controls"] = {
            "EV-01": {"result": "PASS" if comp["pct"] >= threshold and not comp["missing_required_count"]
                      else "FAIL",
                      "detail": f"{comp['pct']:.2f}% complete (threshold {threshold:g}%), "
                                f"{comp['missing_required_count']} required item(s) missing"},
            "EV-02": {"result": "FAIL" if comp["blockers"] else "PASS",
                      "detail": ("Blockers missing: " + ", ".join(b["id"] for b in comp["blockers"]))
                      if comp["blockers"] else "All 4 blockers present"},
            "EV-03": ev03,
            "EV-04": ev04,
        }
        an = None
        if comp["status"] == PACK_INCOMPLETE:
            an = make_an08_alert(state, k, comp, state.catalogue, max_words)
        comp["an08_alert_id"] = an["alert_id"] if an else None
        return comp, an

    completeness, an08 = assess()
    generated_files = [ENVIRONMENT_FILE, SUMMARY_FILE, ALERTS_DATASET_FILE, REPRODUCE_FILE,
                       COMPLETENESS_FILE] + ([AN08_FILE] if an08 else []) + [REPORT_FILE, MANIFEST_FILE]

    def finish_metrics(comp: dict, an: Optional[dict]) -> dict:
        m = json.loads(json.dumps(metrics))
        m["evidence"] = {
            "completion_pct": comp["pct"],
            "status": comp["status"],
            "numerator": comp["numerator"],
            "denominator": comp["denominator"],
            "missing_count": comp["missing_count"],
            "missing_required_count": comp["missing_required_count"],
            "excluded_count": comp["excluded_count"],
            "blockers_missing": len(comp["blockers"]),
            "evidence_gap_alerts": 1 if an else 0,
        }
        m["run_level_alerts"] = {"AN08": 1 if an else 0}
        return m

    metrics_final = finish_metrics(completeness, an08)
    rows_final = alert_rows + ([_an08_row(an08)] if an08 else [])
    try:
        html = render_report(_report_context(state, k, now, trigger, env, metrics_final, completeness,
                                             an08, rows_final, run_entries, generated_files))
    except Exception as exc:  # noqa: BLE001 - a broken template must not lose the evidence
        html = None
        gen.report_html = False
        completeness, an08 = assess()
        completeness["report_error"] = f"{type(exc).__name__}: {exc}"
        metrics_final = finish_metrics(completeness, an08)
        rows_final = alert_rows + ([_an08_row(an08)] if an08 else [])

    # 2. write (never overwrite), manifest last
    io_utils.write_json_new(ev_dir / ENVIRONMENT_FILE, env)
    io_utils.write_json_new(ev_dir / SUMMARY_FILE, metrics_final)
    io_utils.write_text_new(ev_dir / ALERTS_DATASET_FILE, alerts_csv_text(rows_final))
    io_utils.write_text_new(ev_dir / REPRODUCE_FILE, reproduce)
    io_utils.write_json_new(ev_dir / COMPLETENESS_FILE, completeness)
    if an08:
        io_utils.write_json_new(ev_dir / AN08_FILE, an08)
    if html is not None:
        io_utils.write_text_new(ev_dir / REPORT_FILE, html)

    own = [f"{ev_rel}{n}" for n in (ENVIRONMENT_FILE, SUMMARY_FILE, ALERTS_DATASET_FILE, REPRODUCE_FILE,
                                    COMPLETENESS_FILE, AN08_FILE, REPORT_FILE) if (ev_dir / n).is_file()]
    entries = run_entries + [mf.entry_for(run_dir, rel, tz) for rel in own] + missing_files
    manifest = {
        "run_id": state.run_id,
        "evidence_version": k,
        "created_at": now.isoformat(timespec="seconds"),
        "trigger": trigger,
        "hash_algorithm": "sha256",
        "checklist_version": completeness["checklist_version"],
        "completion_pct": completeness["pct"],
        "evidence_status": completeness["status"],
        "file_count": sum(1 for e in entries if e["status"] == mf.STATUS_OK),
        "missing_count": sum(1 for e in entries if e["status"] == mf.STATUS_MISSING),
        "append_only_files": list(checklist.get("append_only_files") or []),
        "append_only_sources": append_only_sources,
        "note": "manifest.json itself is not listed; the next evidence version records its hash.",
        "files": entries,
    }
    io_utils.write_json_new(ev_dir / MANIFEST_FILE, manifest)

    # 3. self-check (EV-03 right after writing)
    from aegis.evidence.verify import verify

    check = verify(run_dir, version=k)
    if not check["intact"]:
        raise RuntimeError(
            f"Evidence v{k} of {state.run_id} does not match its own manifest: "
            f"changed {check['changed']}, missing {check['missing']}")

    return {
        "run_id": state.run_id,
        "version": k,
        "dir": str(ev_dir),
        "completion_pct": completeness["pct"],
        "status": completeness["status"],
        "status_reason": completeness["status_reason"],
        "numerator": completeness["numerator"],
        "denominator": completeness["denominator"],
        "missing": completeness["missing"],
        "missing_count": completeness["missing_count"],
        "blockers": completeness["blockers"],
        "an08_alert": an08,
        "manifest": str(ev_dir / MANIFEST_FILE),
    }


__all__ = ["build_evidence", "append_only_rule", "build_environment", "build_summary_metrics", "build_alert_rows",
           "make_an08_alert", "git_commit", "installed_packages", "PACK_COMPLETE", "PACK_INCOMPLETE"]
