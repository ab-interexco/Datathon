"""Read saved runs for the interface, the CLI and the evidence tools (docs/INTERFACES.md section 4).

SRS: FR-UI (run history, alerts, evidence pages read saved runs), FR-REV-03 (current status = latest
decision version), FR-EVD-01 (evidence versions listed, never overwritten), NFR-02 (UI and CLI share
the same reader). This module only READS run folders; it never writes.

Rule: a missing or unreadable file gives ``None`` (or an empty list), never an exception, so a
partial or failed run can always be displayed.

    list_runs(runs_root=None) -> list[dict]     # newest first
    load_run(run_dir) -> dict                   # keys listed in LOAD_RUN_KEYS
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

from aegis import io_utils

RUN_PREFIX = "RUN-"
EVIDENCE_DIR_RE = re.compile(r"^evidence_v(\d+)$")

LIST_RUN_KEYS = (
    "run_id", "run_dir", "started_at", "ended_at", "dataset", "run_by", "status", "recorded_status",
    "profile_version", "catalogue_version", "replay_of", "evidence_version", "completion_pct",
    "evidence_status", "alerts_total", "alerts_by_severity",
)
LOAD_RUN_KEYS = (
    "run_id", "run_dir", "identity", "stage1", "stage2", "stage3", "model_evidence", "alerts",
    "groups", "ex01", "reviews", "current_status", "evidence_versions", "frozen", "evaluation",
    "replays", "execution_log",
)


# --------------------------------------------------------------------------- safe readers
def _json(path: Path) -> Any:
    try:
        return io_utils.read_json(path) if path.is_file() else None
    except (OSError, ValueError):
        return None


def _jsonl(path: Path) -> Optional[list]:
    """Records of a JSON-lines file; bad lines are skipped. None if the file does not exist."""
    if not path.is_file():
        return None
    out: list = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        return None
    return out


def _default_runs_root() -> Optional[Path]:
    try:
        from aegis.context import runs_root

        return runs_root()
    except Exception:  # noqa: BLE001 - settings problems must not break a reader
        return None


def _resolve_run_dir(run_dir: str | Path) -> Path:
    """Accept a folder path or a bare run ID."""
    p = Path(run_dir)
    if p.is_dir():
        return p
    s = str(run_dir)
    if s.startswith(RUN_PREFIX) and not any(c in s for c in "/\\"):
        root = _default_runs_root()
        if root is not None and (root / s).is_dir():
            return root / s
    return p


def evidence_dirs(run_dir: Path) -> list[tuple[int, Path]]:
    """[(k, evidence_v<k> folder)] sorted by k."""
    out: list[tuple[int, Path]] = []
    try:
        for d in Path(run_dir).iterdir():
            m = EVIDENCE_DIR_RE.match(d.name)
            if m and d.is_dir():
                out.append((int(m.group(1)), d))
    except OSError:
        return []
    return sorted(out)


def _completion(c: Optional[dict]) -> Optional[float]:
    if not isinstance(c, dict):
        return None
    v = c.get("completion_pct", c.get("pct"))
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _alerts_payload(run_dir: Path) -> Optional[dict]:
    data = _json(run_dir / "stage4_alerts.json")
    return data if isinstance(data, dict) else None


def compute_current_status(alerts: Optional[list], reviews: Optional[list]) -> dict[str, str]:
    """{alert_id: status}: 'New' unless a decision exists; then the status of the highest version
    (FR-REV-03). Decisions on unknown alert IDs (e.g. run-level AN08) are included too."""
    out: dict[str, str] = {}
    for a in alerts or []:
        if isinstance(a, dict) and a.get("alert_id"):
            out[a["alert_id"]] = a.get("review_status") or "New"
    best: dict[str, tuple[int, int]] = {}
    for i, d in enumerate(reviews or []):
        if not isinstance(d, dict) or not d.get("alert_id") or not d.get("status"):
            continue
        try:
            ver = int(d.get("version", 0))
        except (TypeError, ValueError):
            ver = 0
        aid = d["alert_id"]
        if aid not in best or (ver, i) >= best[aid]:
            best[aid] = (ver, i)
            out[aid] = d["status"]
    return out


def evidence_failed(run_dir: Path) -> bool:
    """True if the execution log records a failure of the evidence stage."""
    for rec in _jsonl(Path(run_dir) / "execution_log.jsonl") or []:
        if isinstance(rec, dict) and rec.get("stage") == "evidence" and rec.get("event") == "failure":
            return True
    return False


# --------------------------------------------------------------------------- public API
def run_summary(run_dir: str | Path) -> dict:
    """One row of the run list (keys LIST_RUN_KEYS). Never raises."""
    d = _resolve_run_dir(run_dir)
    ident = _json(d / "run.json")
    ident = ident if isinstance(ident, dict) else {}
    evs = evidence_dirs(d)
    ev_v, comp = (evs[-1][0], _json(evs[-1][1] / "completeness.json")) if evs else (None, None)
    payload = _alerts_payload(d)
    alerts = payload.get("alerts") if payload else None
    by_sev = None
    if isinstance(alerts, list):
        by_sev = {"High": 0, "Medium": 0, "Low": 0}
        for a in alerts:
            s = a.get("severity") if isinstance(a, dict) else None
            if s in by_sev:
                by_sev[s] += 1
    recorded = ident.get("status")
    status = recorded or "UNKNOWN"
    # run.json is final before the evidence pack is built (D-013). If building the pack then
    # crashed, the execution log says so: the effective status is FAILED_EVIDENCE.
    if recorded == "COMPLETED" and evidence_failed(d):
        status = "FAILED_EVIDENCE"
    return {
        "run_id": ident.get("run_id") or d.name,
        "run_dir": str(d),
        "started_at": ident.get("started_at"),
        "ended_at": ident.get("ended_at"),
        "dataset": ident.get("dataset"),
        "run_by": ident.get("run_by"),
        "status": status,
        "recorded_status": recorded,
        "profile_version": ident.get("profile_version"),
        "catalogue_version": ident.get("catalogue_version"),
        "replay_of": ident.get("replay_of"),
        "evidence_version": ev_v,
        "completion_pct": _completion(comp),
        "evidence_status": comp.get("status") if isinstance(comp, dict) else None,
        "alerts_total": len(alerts) if isinstance(alerts, list) else None,
        "alerts_by_severity": by_sev,
    }


def list_runs(runs_root: str | Path | None = None) -> list[dict]:
    """All runs under the runs folder, newest first (by start time, then run ID). Never raises."""
    root = Path(runs_root) if runs_root is not None else _default_runs_root()
    if root is None or not root.is_dir():
        return []
    rows: list[dict] = []
    try:
        dirs = [p for p in root.iterdir() if p.is_dir() and p.name.startswith(RUN_PREFIX)]
    except OSError:
        return []
    for d in dirs:
        try:
            rows.append(run_summary(d))
        except Exception:  # noqa: BLE001 - one broken folder must not hide the others
            rows.append({k: None for k in LIST_RUN_KEYS} | {"run_id": d.name, "run_dir": str(d),
                                                             "status": "UNKNOWN"})
    rows.sort(key=lambda r: (r.get("started_at") or "", r.get("run_id") or ""), reverse=True)
    return rows


def load_run(run_dir: str | Path) -> dict:
    """Everything saved for one run (keys LOAD_RUN_KEYS). Missing files -> None. Never raises.

    - ``alerts``/``groups``/``ex01`` come from stage4_alerts.json;
    - ``reviews`` = all decisions of reviews.jsonl (append-only, every version);
    - ``current_status`` = {alert_id: status of the latest decision, else 'New'};
    - ``evidence_versions`` = [{version, dir, completeness, manifest}] oldest first;
    - ``replays`` = contents of every replay_*.json (oldest first by file name).
    """
    d = _resolve_run_dir(run_dir)
    out: dict[str, Any] = {k: None for k in LOAD_RUN_KEYS}
    out["run_dir"] = str(d)
    out["run_id"] = d.name
    if not d.is_dir():
        return out
    ident = _json(d / "run.json")
    out["identity"] = ident
    if isinstance(ident, dict) and ident.get("run_id"):
        out["run_id"] = ident["run_id"]
    out["stage1"] = _json(d / "stage1_load.json")
    out["stage2"] = _json(d / "stage2_quality.json")
    out["stage3"] = _json(d / "stage3_detect.json")
    out["model_evidence"] = _json(d / "model_evidence.json")
    payload = _alerts_payload(d)
    if payload is not None:
        out["alerts"] = payload.get("alerts")
        out["groups"] = payload.get("groups")
        out["ex01"] = payload.get("ex01")
    out["reviews"] = _jsonl(d / "reviews.jsonl")
    if out["alerts"] is not None or out["reviews"] is not None:
        out["current_status"] = compute_current_status(out["alerts"], out["reviews"])
    evs = evidence_dirs(d)
    if evs:
        out["evidence_versions"] = [
            {"version": k, "dir": str(p), "completeness": _json(p / "completeness.json"),
             "manifest": _json(p / "manifest.json")}
            for k, p in evs
        ]
    out["frozen"] = _json(d / "frozen.json")
    out["evaluation"] = _json(d / "evaluation.json")
    try:
        replay_files = sorted(d.glob("replay_*.json"))
    except OSError:
        replay_files = []
    if replay_files:
        out["replays"] = [r for r in (_json(p) for p in replay_files) if r is not None]
    out["execution_log"] = _jsonl(d / "execution_log.jsonl")
    return out


__all__ = ["list_runs", "load_run", "run_summary", "compute_current_status", "evidence_dirs",
           "evidence_failed",
           "LIST_RUN_KEYS", "LOAD_RUN_KEYS"]
