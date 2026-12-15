"""Practice results (FR-UI-07, FR-EVAL-01..03): freeze / evaluate state of a run, stored results.

SEALED RULE (CLAUDE.md §5.3, decision D-008): this module never opens data/sealed. It reads only the
run's ``frozen.json`` / ``evaluation.json`` and the matching-rule section ``matching_rule`` (dataset
and version - never the register path). Freezing and evaluating are done by the existing functions
``aegis.evaluation.freeze.freeze`` and ``aegis.evaluation.evaluate.evaluate``; only the latter reads
the register, and only after the run is frozen (it refuses first when it is not).
"""
from __future__ import annotations

import importlib
from pathlib import Path
from typing import Optional

from api.views import json_safe, read_json


def _matching_rule_meta(run_dir: Path) -> Optional[dict]:
    """{id, version, applies_to_dataset} of the matching rule (the run's copy, else the default).
    Reads the YAML file only; the register is not touched."""
    try:
        from aegis.evaluation.evaluate import load_matching_rule

        doc, path = load_matching_rule(Path(run_dir))
    except Exception:  # noqa: BLE001
        return None
    meta = doc.get("matching_rule") or {}
    return {"id": meta.get("id"), "version": str(meta.get("version")) if meta.get("version") else None,
            "applies_to_dataset": meta.get("applies_to_dataset"), "text": meta.get("text"),
            "file": Path(path).name}


def evaluation_payload(run_dir: Path) -> dict:
    """Body of GET /api/runs/{run_id}/evaluation: stored files as they are + state flags."""
    from aegis import io_utils

    run_dir = Path(run_dir)
    ident = read_json(run_dir / "run.json")
    ident = ident if isinstance(ident, dict) else {}
    frozen = read_json(run_dir / "frozen.json")
    evaluation = read_json(run_dir / "evaluation.json")
    alerts_file = run_dir / "stage4_alerts.json"
    rule = _matching_rule_meta(run_dir)
    practice_ds = (rule or {}).get("applies_to_dataset")
    alerts_unchanged = None
    if isinstance(frozen, dict) and alerts_file.is_file():
        try:
            alerts_unchanged = io_utils.sha256_file(alerts_file) == frozen.get("sha256")
        except OSError:
            alerts_unchanged = None
    is_frozen = isinstance(frozen, dict)
    is_evaluated = isinstance(evaluation, dict)
    # the same conditions aegis checks (freeze.py / evaluate.py), shown before the person clicks
    can_freeze = (not is_frozen and ident.get("status") == "COMPLETED" and alerts_file.is_file()
                  and imported_refusal(run_dir) is None)
    can_evaluate = (is_frozen and not is_evaluated and alerts_unchanged is True
                    and (not practice_ds or ident.get("dataset") == practice_ds))
    return json_safe({
        "run_id": ident.get("run_id") or run_dir.name,
        "dataset": ident.get("dataset"),
        "state": {
            "frozen": is_frozen,
            "evaluated": is_evaluated,
            "can_freeze": can_freeze,
            "can_evaluate": can_evaluate,
            "alerts_unchanged_since_freeze": alerts_unchanged,
            "practice_dataset": practice_ds,
            "is_practice_dataset": (ident.get("dataset") == practice_ds) if practice_ds else None,
        },
        "matching_rule": rule,
        "frozen": frozen if is_frozen else None,
        "evaluation": evaluation if is_evaluated else None,
    })


def imported_refusal(run_dir: Path) -> Optional[str]:
    """For a run on an imported file (D-060): the refusal aegis' evaluate gives for a run on another
    dataset than the practice data (same wording), so it is refused before freezing too; else None.
    Other datasets keep aegis' own behaviour unchanged."""
    ident = read_json(Path(run_dir) / "run.json")
    ds = ident.get("dataset") if isinstance(ident, dict) else None
    try:
        from api.imports_view import load_import_settings

        key = load_import_settings()["dataset_key"]
    except Exception:  # noqa: BLE001 - no import settings: no imported runs to refuse
        return None
    if ds != key:
        return None
    want = (_matching_rule_meta(run_dir) or {}).get("applies_to_dataset") or "test"
    return (f"Run {Path(run_dir).name} is on the '{ds}' dataset; the error register describes the "
            f"'{want}' dataset.")


def do_freeze(run_dir: Path, by: str) -> dict:
    mod = importlib.import_module("aegis.evaluation.freeze")
    return json_safe(mod.freeze(run_dir, frozen_by=by))


def do_evaluate(run_dir: Path) -> dict:
    """aegis.evaluation.evaluate.evaluate, looked up at call time (tests can stub it)."""
    mod = importlib.import_module("aegis.evaluation.evaluate")
    return json_safe(mod.evaluate(run_dir))


__all__ = ["evaluation_payload", "do_freeze", "do_evaluate"]
