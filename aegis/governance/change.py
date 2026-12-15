"""Governed settings change: new profile version, old one kept, non-regression check, change log.

SRS: FR-GOV-03 (``aegis change --param <path> --value <v> --requested-by <id> --reason <text>``
creates profile v1.(n+1), the old version is archived and never overwritten, non-regression is run,
``governance/change_log.jsonl`` is appended), FR-UI-10 (profile versions, change requests, active
version, non-regression result), NFR-01 (settings only in config files), NFR-06 (append-only).
Settings: config/governance_v1.0.yaml.

The ACTIVE profile is the last line of ``governance/active_profile.jsonl`` (append-only); when the
file does not exist the default profile of config/app_settings is active. ``active_profile_path()``
is what the runner should use as its default profile.
"""
from __future__ import annotations

import copy
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

import yaml

from aegis import io_utils
from aegis.config import PROJECT_ROOT, ConfigError, load_app_settings, load_profile, resolve_path

DEFAULT_SETTINGS = "config/governance_v1.0.yaml"
CHANGE_LOG = "change_log.jsonl"
ACTIVE_FILE = "active_profile.jsonl"
ARCHIVE_DIR = "archive"


class ChangeRefused(ValueError):
    """The change request is invalid (plain message)."""


# --------------------------------------------------------------------------- settings & state
def load_settings(path: Optional[str | Path] = None) -> dict:
    p = resolve_path(path or DEFAULT_SETTINGS)
    from aegis.evidence.runstate import read_yaml_file

    data = read_yaml_file(p).get("governance")
    if not isinstance(data, dict) or "storage_dir" not in data:
        raise ConfigError(f"The governance settings file {p} has no 'governance.storage_dir'.")
    return data


def storage_root(settings: Optional[dict] = None) -> Path:
    return resolve_path((settings or load_settings())["storage_dir"])


def _rel(p: Path) -> str:
    try:
        return Path(p).resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return Path(p).resolve().as_posix()


def active_profile(settings: Optional[dict] = None) -> dict:
    """{path, version, set_at, set_by, change_id, source}. Default: the app settings profile."""
    s = settings or load_settings()
    recs = io_utils.read_jsonl(storage_root(s) / ACTIVE_FILE)
    if recs:
        return {**recs[-1], "source": ACTIVE_FILE}
    app = load_app_settings()
    prof = load_profile(app.profile_path)
    return {"path": _rel(app.profile_path), "version": prof.version, "set_at": None, "set_by": None,
            "change_id": None, "source": "app_settings default"}


def active_profile_path(settings: Optional[dict] = None) -> Path:
    """Path of the active profile (for the runner's default profile)."""
    return resolve_path(active_profile(settings)["path"])


def change_log(settings: Optional[dict] = None) -> list[dict]:
    return io_utils.read_jsonl(storage_root(settings or load_settings()) / CHANGE_LOG)


def profile_versions(settings: Optional[dict] = None) -> list[dict]:
    """All profile files in config/ with id, version, effective date and whether active."""
    act = active_profile_path(settings).resolve()
    out = []
    for p in sorted((PROJECT_ROOT / "config").glob("profile_*.yaml")):
        try:
            prof = load_profile(p)
            info = {"id": prof.id, "version": prof.version, "effective_date": prof.profile.effective_date,
                    "previous_version": getattr(prof.profile, "previous_version", None), "valid": True}
        except ConfigError as exc:
            info = {"id": None, "version": None, "effective_date": None, "previous_version": None,
                    "valid": False, "problem": str(exc)}
        out.append({"path": _rel(p), "file": p.name, **info, "active": p.resolve() == act,
                    "sha256": io_utils.sha256_file(p)})
    return out


# --------------------------------------------------------------------------- helpers
def _get(data: dict, parts: list[str]) -> Any:
    cur: Any = data
    for i, part in enumerate(parts):
        if not isinstance(cur, dict) or part not in cur:
            raise ChangeRefused(f"Setting '{'.'.join(parts)}' does not exist in the profile "
                                f"(stopped at '{'.'.join(parts[:i + 1])}').")
        cur = cur[part]
    return cur


def _set(data: dict, parts: list[str], value: Any) -> None:
    cur = data
    for part in parts[:-1]:
        cur = cur[part]
    cur[parts[-1]] = value


def _parse_value(text: Any, old: Any) -> Any:
    """YAML-typed value, checked against the type of the old value."""
    new = yaml.safe_load(text) if isinstance(text, str) else text
    if old is None:
        return new
    if isinstance(old, bool):
        ok = isinstance(new, bool)
    elif isinstance(old, (int, float)):
        ok = isinstance(new, (int, float)) and not isinstance(new, bool)
        if ok and isinstance(old, float):
            new = float(new)
    elif isinstance(old, str):
        ok = new is not None
        new = str(new)
    else:
        ok = type(new) is type(old)
    if not ok:
        raise ChangeRefused(f"New value {text!r} does not have the same type as the current value {old!r}.")
    return new


def _next_version(src: Path, old_version: str) -> tuple[str, Path]:
    m = re.fullmatch(r"(\d+)\.(\d+)", str(old_version))
    if not m:
        raise ChangeRefused(f"Profile version '{old_version}' is not of the form major.minor.")
    major, minor = int(m.group(1)), int(m.group(2))
    tag = f"v{old_version}"
    used = {str(v["version"]) for v in profile_versions() if v.get("version")}
    for n in range(minor + 1, minor + 1000):
        ver = f"{major}.{n}"
        name = src.name.replace(tag, f"v{ver}") if tag in src.name else f"{src.stem}_v{ver}.yaml"
        cand = src.parent / name
        if not cand.exists() and ver not in used:
            return ver, cand
    raise ChangeRefused("No free profile version number found.")


def _non_regression(old_path: Path, new_path: Path, s: dict) -> dict:
    """Quick non-regression: rerun the reference dataset with the old and the new profile and
    compare (both must finish with a COMPLETE evidence pack; alerts added/removed are listed)."""
    from aegis.models import RunRequest
    from aegis.pipeline.runner import run

    nr = s.get("non_regression") or {}
    ds = nr.get("dataset", "reference")
    runs = {}
    for key, p in (("baseline", old_path), ("candidate", new_path)):
        r = run(RunRequest(dataset=ds, profile_path=str(p), run_by="governance-non-regression"))
        st4 = Path(r.run_dir) / "stage4_alerts.json"
        ids = sorted(a["alert_id"] for a in io_utils.read_json(st4).get("alerts", [])) if st4.is_file() else []
        runs[key] = {"run_id": r.run_id, "status": r.status, "evidence_status": r.evidence_status,
                     "completion_pct": r.completion_pct, "alerts": len(ids), "_ids": set(ids)}
    b, c = runs["baseline"], runs["candidate"]
    problems = []
    for key, rr in runs.items():
        if nr.get("require_completed", True) and rr["status"] != "COMPLETED":
            problems.append(f"{key} run status {rr['status']}")
        if nr.get("require_evidence_complete", True) and rr["evidence_status"] != "COMPLETE":
            problems.append(f"{key} evidence {rr['evidence_status']}")
    added, removed = sorted(c["_ids"] - b["_ids"]), sorted(b["_ids"] - c["_ids"])
    for rr in runs.values():
        rr.pop("_ids")
    return {
        "result": "FAIL" if problems else "PASS",
        "dataset": ds,
        "problems": problems,
        "baseline": b,
        "candidate": c,
        "alerts_added": added,
        "alerts_removed": removed,
        "message": ("Non-regression failed: " + "; ".join(problems)) if problems else
                   (f"Both runs completed with COMPLETE evidence. Alerts {b['alerts']} -> {c['alerts']} "
                    f"({len(added)} added, {len(removed)} removed)."),
    }


# --------------------------------------------------------------------------- main
def change(param: str, value: Any, requested_by: str, reason: str, profile_path: Optional[str | Path] = None,
           *, approved_by: Optional[str] = None, run_non_regression: bool = True,
           activate: bool = True, settings_path: Optional[str | Path] = None) -> dict:
    """Create a new profile version with one setting changed (FR-GOV-03). The old file is never
    edited; a copy is archived in governance/archive/. Returns the change-log record."""
    s = load_settings(settings_path)
    if not (requested_by or "").strip():
        raise ChangeRefused("'requested by' is required.")
    if not (reason or "").strip():
        raise ChangeRefused("A reason is required.")
    if not (param or "").strip():
        raise ChangeRefused("The setting to change (param) is required.")
    if param in (s.get("protected_params") or []):
        raise ChangeRefused(f"'{param}' is managed by the workflow and cannot be changed directly.")
    src = resolve_path(profile_path) if profile_path else active_profile_path(s)
    old_prof = load_profile(src)
    from aegis.evidence.runstate import read_yaml_file

    raw = read_yaml_file(src)
    parts = param.split(".")
    old_value = _get(raw, parts)
    if isinstance(old_value, (dict, list)):
        raise ChangeRefused(f"'{param}' is a group of settings; change one value at a time.")
    new_value = _parse_value(value, old_value)
    if new_value == old_value:
        raise ChangeRefused(f"'{param}' already has the value {old_value!r}: nothing to change.")

    tz = ZoneInfo(old_prof.review.timezone)
    now = datetime.now(tz)
    change_id = f"CHG-{now:%Y%m%d-%H%M%S}-{os.urandom(2).hex()}"
    new_version, dst = _next_version(src, old_prof.version)

    new_raw = copy.deepcopy(raw)
    _set(new_raw, parts, new_value)
    new_raw["profile"]["version"] = new_version
    new_raw["profile"]["effective_date"] = now.date().isoformat()
    new_raw["profile"]["previous_version"] = old_prof.version
    new_raw["profile"]["change_id"] = change_id
    header = (
        f"# AEGIS use-case profile {old_prof.id} v{new_version} - created by the governed change workflow.\n"
        f"# Change {change_id}: {param} {old_value!r} -> {new_value!r}; requested by {requested_by}; "
        f"reason: {' '.join(reason.split())}\n"
        f"# Previous version v{old_prof.version} ({src.name}) is kept unchanged. Never edit this file: "
        "use 'python -m aegis change'.\n\n"
    )
    text = header + yaml.safe_dump(new_raw, sort_keys=False, allow_unicode=True, width=120)

    # validate before writing anything (aegis.config)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / dst.name
        tmp.write_text(text, encoding="utf-8")
        try:
            load_profile(tmp)
        except ConfigError as exc:
            raise ChangeRefused(f"The new value makes the profile invalid: {exc}") from exc

    io_utils.write_text_new(dst, text)
    root = storage_root(s)
    arch = root / ARCHIVE_DIR / src.name
    if not arch.exists():
        io_utils.copy_file_new(src, arch)

    nonreg = _non_regression(src, dst, s) if run_non_regression else {
        "result": "NOT_RUN", "message": "Non-regression not run for this request."}
    gate = s.get("activate_only_if_non_regression_passes", True)
    activated = bool(activate) and (not gate or nonreg["result"] == "PASS")
    record = {
        "change_id": change_id,
        "at": now.isoformat(timespec="seconds"),
        "requested_by": requested_by,
        "approved_by": approved_by,
        "reason": " ".join(reason.split()),
        "param": param,
        "old_value": old_value,
        "new_value": new_value,
        "profile_id": old_prof.id,
        "old_version": old_prof.version,
        "new_version": new_version,
        "old_file": _rel(src),
        "new_file": _rel(dst),
        "new_file_sha256": io_utils.sha256_file(dst),
        "archived_copy": _rel(arch),
        "non_regression": nonreg,
        "activated": activated,
    }
    io_utils.append_jsonl(root / CHANGE_LOG, record)
    if activated:
        io_utils.append_jsonl(root / ACTIVE_FILE, {
            "path": _rel(dst), "version": new_version, "set_at": record["at"], "set_by": requested_by,
            "change_id": change_id})
    return {**record, "ok": nonreg["result"] != "FAIL",
            "message": (f"Profile v{new_version} created ({param}: {old_value!r} -> {new_value!r}). "
                        f"Non-regression {nonreg['result']}. "
                        + ("It is now the active profile." if activated else
                           f"Active profile unchanged (v{active_profile(s).get('version')}).")) }


def request_change(param: str, value: Any, requested_by: str, reason: str,
                   profile_path: Optional[str | Path] = None, **kwargs: Any) -> dict:
    """Alias of change() used by the Governance page (FR-UI-10)."""
    return change(param=param, value=value, requested_by=requested_by, reason=reason,
                  profile_path=profile_path, **kwargs)


def read_change_log(settings: Optional[dict] = None) -> list[dict]:
    """All change requests, oldest first (governance/change_log.jsonl). Empty list if none."""
    return change_log(settings)


def activate_profile(path: str | Path, set_by: str, reason: str = "",
                     settings_path: Optional[str | Path] = None, change_id: Optional[str] = None) -> dict:
    """Make an existing, valid profile file the active one (e.g. roll back, or an approved change:
    ``change_id``, D-076 four-eyes). Appends, never edits."""
    s = load_settings(settings_path)
    p = resolve_path(path)
    prof = load_profile(p)
    now = datetime.now(ZoneInfo(prof.review.timezone))
    rec = {"path": _rel(p), "version": prof.version, "set_at": now.isoformat(timespec="seconds"),
           "set_by": set_by, "change_id": change_id, "reason": reason}
    io_utils.append_jsonl(storage_root(s) / ACTIVE_FILE, rec)
    return rec


__all__ = ["change", "request_change", "read_change_log", "active_profile", "active_profile_path", "activate_profile", "change_log",
           "profile_versions", "ChangeRefused", "load_settings"]
