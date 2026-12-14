"""EV-04 replay: rerun a saved run from its saved input and settings and compare the alerts.

SRS: FR-EVD-09 (``aegis replay <run_id>`` reruns stages 1-4 from the saved input, saved profile and
catalogue; alert IDs must be identical and scores within the profile tolerance; writes
``replay_<new_run_id>.json`` in the original run folder and in the new run), FR-DET-10 (determinism),
NFR-06 (new files only). The tolerance comes from the original run's profile copy
(``evidence.replay_score_tolerance``), never from code.
"""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from aegis import io_utils
from aegis.evidence.runstate import load_run_state


class ReplayRefused(Exception):
    """The run cannot be replayed (plain message)."""


def _resolve(run_id_or_dir: str | Path) -> Path:
    p = Path(run_id_or_dir)
    if p.is_dir():
        return p.resolve()
    from aegis.context import run_dir_for

    return run_dir_for(str(run_id_or_dir))


def _alerts(run_dir: Path) -> Optional[dict[str, dict]]:
    p = run_dir / "stage4_alerts.json"
    if not p.is_file():
        return None
    data = io_utils.read_json(p)
    return {str(a.get("alert_id")): a for a in (data.get("alerts") or []) if isinstance(a, dict)}


def _diff(a: Any, b: Any) -> float:
    """Absolute score difference; None vs None = 0, None vs a number = infinity."""
    if a is None and b is None:
        return 0.0
    if a is None or b is None:
        return math.inf
    return abs(float(a) - float(b))


def compare_alerts(orig: dict[str, dict], new: dict[str, dict], tolerance: float) -> dict:
    """Compare two alert sets by ID and score (EV-04)."""
    only_o = sorted(set(orig) - set(new))
    only_n = sorted(set(new) - set(orig))
    rows, over = [], []
    for aid in sorted(set(orig) & set(new)):
        d = _diff(orig[aid].get("score"), new[aid].get("score"))
        row = {"alert_id": aid, "score_original": orig[aid].get("score"),
               "score_replay": new[aid].get("score"), "abs_diff": None if math.isinf(d) else d,
               "same_severity": orig[aid].get("severity") == new[aid].get("severity"),
               "same_rank": orig[aid].get("rank") == new[aid].get("rank")}
        rows.append(row)
        if d > tolerance:
            over.append(aid)
    finite = [r["abs_diff"] for r in rows if r["abs_diff"] is not None]
    max_diff = max(finite) if finite else 0.0
    ids_identical = not only_o and not only_n
    return {
        "ids_identical": ids_identical,
        "alerts_original": len(orig),
        "alerts_replay": len(new),
        "only_in_original": only_o,
        "only_in_replay": only_n,
        "max_score_diff": max_diff,
        "scores_over_tolerance": over,
        "severity_changes": [r["alert_id"] for r in rows if not r["same_severity"]],
        "rank_changes": [r["alert_id"] for r in rows if not r["same_rank"]],
        "identical": ids_identical and not over,
        "compared": rows,
    }


def replay(run_id: str | Path, run_by: str = "replay") -> dict:
    """Replay a run (stages 1-4 and its own evidence v1) and write the comparison in both folders.

    Returns the comparison dict (keys: original_run_id, replay_run_id, identical, ids_identical,
    max_score_diff, tolerance, only_in_original, only_in_replay, scores_over_tolerance, ...)."""
    from aegis.models import RunRequest
    from aegis.pipeline.runner import run

    orig_dir = _resolve(run_id)
    state = load_run_state(orig_dir)
    if not isinstance(state.run_json, dict):
        raise ReplayRefused(f"Run {orig_dir.name} has no run.json: it cannot be replayed.")
    if not state.input_files:
        raise ReplayRefused(f"Run {orig_dir.name} has no saved input file in input/.")
    snap = orig_dir / "config_snapshot"
    if state.snapshot_profile is None or state.snapshot_catalogue is None:
        raise ReplayRefused(f"Run {orig_dir.name} has no usable profile/catalogue copy in config_snapshot/.")
    orig_alerts = _alerts(orig_dir)
    if orig_alerts is None:
        raise ReplayRefused(f"Run {orig_dir.name} did not reach the explanation stage: no alerts to compare.")
    tol = float(state.snapshot_profile.evidence.replay_score_tolerance)

    req = RunRequest(dataset=state.dataset or "replay", input_path=str(orig_dir / state.input_files[0]),
                     config_dir=str(snap), replay_of=state.run_id, run_by=run_by,
                     runs_dir=str(orig_dir.parent))
    result = run(req)
    new_dir = Path(result.run_dir)
    new_alerts = _alerts(new_dir) or {}
    cmp = compare_alerts(orig_alerts, new_alerts, tol)

    s1o = state.stage1 if isinstance(state.stage1, dict) else {}
    new_state = load_run_state(new_dir)
    s1n = new_state.stage1 if isinstance(new_state.stage1, dict) else {}
    tz = state.tz
    now = datetime.now(tz) if tz else datetime.now().astimezone()
    ok = cmp["identical"] and result.status == "COMPLETED"
    record = {
        "original_run_id": state.run_id,
        "replay_run_id": result.run_id,
        "replayed_at": now.isoformat(timespec="seconds"),
        "replayed_by": run_by,
        "control_id": "EV-04",
        "replay_status": result.status,
        "tolerance": tol,
        "input_sha256_original": s1o.get("sha256"),
        "input_sha256_replay": s1n.get("sha256"),
        "same_input": bool(s1o.get("sha256")) and s1o.get("sha256") == s1n.get("sha256"),
        "profile_version": state.snapshot_profile.version,
        "catalogue_version": state.snapshot_catalogue.version,
        **cmp,
        "ok": ok,
        "message": (f"Replay identical: {cmp['alerts_replay']} alert IDs identical, largest score "
                    f"difference {cmp['max_score_diff']:.3g} (tolerance {tol:g})." if ok else
                    f"Replay differs: {len(cmp['only_in_original'])} alert(s) only in the original, "
                    f"{len(cmp['only_in_replay'])} only in the replay, "
                    f"{len(cmp['scores_over_tolerance'])} score(s) beyond tolerance {tol:g}; "
                    f"replay status {result.status}."),
    }
    name = f"replay_{result.run_id}.json"
    io_utils.write_json_new(orig_dir / name, record)
    io_utils.write_json_new(new_dir / name, record)
    out = {k: v for k, v in record.items() if k != "compared"}
    out["file"] = name
    return out


__all__ = ["replay", "compare_alerts", "ReplayRefused"]
