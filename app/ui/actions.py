"""Buttons -> aegis functions. The interface never re-implements pipeline logic.

Every call goes through ``call_backend``: if the aegis function is not built yet the user sees
"Available after integration"; if it fails the user sees a friendly message and the detail is
logged in app/logs/ui.log (no raw stack traces on screen).
"""
from __future__ import annotations

import importlib
import inspect
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from ui.state import get_logger

NOT_READY = "Available after integration: this part of AEGIS is not connected yet."


@dataclass
class Outcome:
    ok: bool
    result: Any = None
    message: str = ""
    available: bool = True


def resolve(module: str, names: Sequence[str]) -> Optional[Callable]:
    """Return the first function found in ``module`` among ``names`` (None if not importable)."""
    try:
        mod = importlib.import_module(module)
    except Exception:  # noqa: BLE001 - module not built yet
        get_logger().info("backend module %s not importable yet", module)
        return None
    for n in names:
        fn = getattr(mod, n, None)
        if callable(fn):
            return fn
    return None


def call_backend(module: str, names: Sequence[str], *args: Any, friendly: str = "", **kwargs: Any) -> Outcome:
    fn = resolve(module, names)
    if fn is None:
        return Outcome(ok=False, message=NOT_READY, available=False)
    try:
        return Outcome(ok=True, result=fn(*args, **kwargs))
    except Exception as exc:  # noqa: BLE001 - show a plain message, log the detail
        name = type(exc).__name__
        if name.endswith("Refused") or name in ("ReviewValidationError", "ReviewerTimeError"):
            # a planned refusal (not frozen yet, nothing to replay...): its message is written for users
            get_logger().info("backend %s refused: %s", module, exc)
            errors = getattr(exc, "errors", None)
            msg = " ".join(map(str, errors)) if errors else str(exc)
            return Outcome(ok=False, message=msg, result={"refused": True})
        get_logger().exception("backend call %s.%s failed", module, getattr(fn, "__name__", "?"))
        text = str(exc).strip()
        msg = friendly or "AEGIS could not finish this step."
        if text and len(text) < 400 and "Traceback" not in text:
            msg += f" Details: {text}"
        msg += " The technical details were written to the interface log (app/logs/ui.log)."
        return Outcome(ok=False, message=msg)


def _run_arg(fn: Callable, run_dir: Path) -> Any:
    """Always pass the full run folder: aegis functions accept a run ID or a folder, and a bare ID would be
    looked up in the default runs/ folder (wrong when the UI shows a run from another folder)."""
    return run_dir


def call_on_run(module: str, names: Sequence[str], run_dir: str | Path, *, friendly: str = "", **kwargs: Any) -> Outcome:
    run_dir = Path(run_dir)
    fn = resolve(module, names)
    if fn is None:
        return Outcome(ok=False, message=NOT_READY, available=False)
    return call_backend(module, [fn.__name__], _run_arg(fn, run_dir), friendly=friendly, **kwargs)


# --------------------------------------------------------------------------- named actions
def is_available(module: str, names: Sequence[str]) -> bool:
    return resolve(module, names) is not None


RUNNER = ("aegis.pipeline.runner", ("run",))
VALIDATE = ("aegis.pipeline.review", ("validate_decision",))
RECORD = ("aegis.pipeline.review", ("record_decision",))
BUILD_EVIDENCE = ("aegis.evidence.pack", ("build_evidence",))
VERIFY = ("aegis.evidence.verify", ("verify_run", "verify"))
REPLAY = ("aegis.evidence.replay", ("replay_run", "replay"))
FREEZE = ("aegis.evaluation.freeze", ("freeze_run", "freeze"))
EVALUATE = ("aegis.evaluation.evaluate", ("evaluate_run", "evaluate"))
GOV_CHANGE = ("aegis.governance.change", ("change",))
GOV_ACTIVATE = ("aegis.governance.change", ("activate_profile",))

def run_pipeline(dataset: str, profile_path: Optional[str], run_by: str) -> Outcome:
    try:
        from aegis.models import RunRequest
    except Exception:  # noqa: BLE001
        return Outcome(ok=False, message=NOT_READY, available=False)
    req = RunRequest(dataset=dataset, profile_path=profile_path, run_by=run_by or "ui")
    return call_backend(*RUNNER, req, friendly="The run could not be completed.")


def validate_decision(decision: dict, profile: Any) -> Outcome:
    return call_backend(*VALIDATE, decision, profile, friendly="The decision could not be checked.")


def record_decision(run_dir: str | Path, decision: dict, profile: Any) -> Outcome:
    return call_backend(*RECORD, Path(run_dir), decision, profile, friendly="The decision could not be saved.")


def build_evidence(run_dir: str | Path, trigger: str = "review") -> Outcome:
    return call_backend(*BUILD_EVIDENCE, Path(run_dir), trigger=trigger,
                        friendly="The evidence pack could not be regenerated.")


def verify(run_dir: str | Path, version: Optional[int] = None) -> Outcome:
    return call_on_run(*VERIFY, run_dir, friendly="The integrity check could not be completed.", version=version)


def replay(run_dir: str | Path) -> Outcome:
    return call_on_run(*REPLAY, run_dir, friendly="The replay could not be completed.")


def freeze(run_dir: str | Path, frozen_by: str = "ui") -> Outcome:
    return call_on_run(*FREEZE, run_dir, friendly="The alerts could not be frozen.", frozen_by=frozen_by)


def evaluate(run_dir: str | Path) -> Outcome:
    return call_on_run(*EVALUATE, run_dir, friendly="The comparison could not be completed.")


def request_change(param: str, value: str, requested_by: str, reason: str, *, approved_by: Optional[str] = None,
                   activate: bool = True) -> Outcome:
    return call_backend(*GOV_CHANGE, param, value, requested_by, reason, approved_by=approved_by,
                        run_non_regression=True, activate=activate, friendly="The change request could not be processed.")


def activate_profile(path: str, set_by: str, reason: str) -> Outcome:
    return call_backend(*GOV_ACTIVATE, path, set_by, reason, friendly="The profile version could not be activated.")


def as_dict(obj: Any) -> dict:
    """Backend results may be pydantic models, dataclasses or dicts: show them as a dict."""
    if obj is None:
        return {}
    if isinstance(obj, dict):
        return obj
    for attr in ("model_dump", "dict", "_asdict"):
        fn = getattr(obj, attr, None)
        if callable(fn):
            try:
                return dict(fn())
            except Exception:  # noqa: BLE001
                continue
    if hasattr(obj, "__dict__"):
        return dict(vars(obj))
    return {"result": obj}
