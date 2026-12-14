"""Read everything the evidence stage needs from ONE run folder (and its config_snapshot/).

SRS: FR-EVD-01 (evidence built from the run folder), FR-EVD-12 (works on partial / failed runs:
a missing or unreadable file is recorded, never an exception), FR-GOV-02 (versions from the
config snapshot). Interfaces section 3: build_evidence reads only files in run_dir and
config_snapshot/. The only exception is the evidence checklist when an old run has no copy of it:
the default checklist is then used and this is written in the evidence (checklist_source).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import tzinfo
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

import yaml

from aegis import io_utils
from aegis.config import (
    Catalogue,
    ConfigError,
    Profile,
    load_app_settings,
    load_catalogue,
    load_profile,
)

SNAPSHOT_DIR = "config_snapshot"
INPUT_DIR = "input"
SNAPSHOT_PATTERNS = {
    "profile": "profile_*.yaml",
    "catalogue": "control_catalogue_*.yaml",
    "checklist": "evidence_checklist_*.yaml",
    "matching_rule": "matching_rule_*.yaml",
}
EVIDENCE_PREFIX = "evidence_v"


def evidence_versions(run_dir: Path) -> list[int]:
    """Existing evidence version numbers of a run, sorted (evidence_v1, evidence_v2, ...)."""
    out = []
    for d in Path(run_dir).glob(f"{EVIDENCE_PREFIX}*"):
        if d.is_dir():
            try:
                out.append(int(d.name[len(EVIDENCE_PREFIX):]))
            except ValueError:
                continue
    return sorted(out)


def read_yaml_file(path: Path) -> dict:
    """Read a YAML mapping; raises ConfigError with a plain message."""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise ConfigError(f"The settings file {path} could not be read: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"The settings file {path} must contain named settings (a mapping).")
    return data


@dataclass
class RunState:
    """Content of one run folder as far as it exists (None = file absent or unreadable)."""

    run_dir: Path
    run_id: str
    read_errors: dict[str, str] = field(default_factory=dict)
    run_json: Optional[dict] = None
    stage1: Optional[dict] = None
    stage2: Optional[dict] = None
    stage3: Optional[dict] = None
    stage4: Optional[dict] = None
    model_evidence: Optional[list] = None
    log: Optional[list] = None
    reviews: Optional[list] = None
    frozen: Optional[dict] = None
    replays: list[tuple[str, dict]] = field(default_factory=list)
    input_files: list[str] = field(default_factory=list)  # data copies in input/ (not .sha256)
    snapshot_files: dict[str, Optional[str]] = field(default_factory=dict)  # kind -> rel path
    profile: Optional[Profile] = None  # profile used for settings (argument or snapshot)
    snapshot_profile: Optional[Profile] = None
    catalogue: Optional[Catalogue] = None
    snapshot_catalogue: Optional[Catalogue] = None
    checklist: Optional[dict] = None
    checklist_path: Optional[Path] = None
    checklist_source: str = "snapshot"
    matching_rule_version: Optional[str] = None

    # ---- convenience
    def exists(self, rel: str) -> bool:
        return (self.run_dir / rel).is_file()

    @property
    def tz(self) -> Optional[tzinfo]:
        if self.profile is not None:
            try:
                return ZoneInfo(self.profile.review.timezone)
            except Exception:  # noqa: BLE001 - fall back to local time
                return None
        return None

    @property
    def alerts(self) -> list[dict]:
        if isinstance(self.stage4, dict) and isinstance(self.stage4.get("alerts"), list):
            return [a for a in self.stage4["alerts"] if isinstance(a, dict)]
        return []

    @property
    def groups(self) -> list[dict]:
        if isinstance(self.stage4, dict) and isinstance(self.stage4.get("groups"), list):
            return [g for g in self.stage4["groups"] if isinstance(g, dict)]
        return []

    @property
    def run_status(self) -> str:
        return str((self.run_json or {}).get("status") or "UNKNOWN")

    @property
    def dataset(self) -> str:
        return str((self.run_json or {}).get("dataset") or "")

    def current_reviews(self) -> dict[str, dict]:
        """Latest decision per alert (highest version, then last line) - FR-REV-03."""
        latest: dict[str, dict] = {}
        for d in self.reviews or []:
            if not isinstance(d, dict) or not d.get("alert_id"):
                continue
            aid = d["alert_id"]
            prev = latest.get(aid)
            if prev is None or _int(d.get("version")) >= _int(prev.get("version")):
                latest[aid] = d
        return latest

    def current_status(self) -> dict[str, str]:
        """{alert_id: current review status}; alerts without decision are 'New'."""
        cur = self.current_reviews()
        return {a.get("alert_id", ""): (cur.get(a.get("alert_id", ""), {}).get("status") or "New")
                for a in self.alerts}


def _int(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _read_json(state: RunState, rel: str) -> Any:
    p = state.run_dir / rel
    if not p.is_file():
        return None
    try:
        return io_utils.read_json(p)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        state.read_errors[rel] = f"could not be read: {exc}"
        return None


def _read_jsonl(state: RunState, rel: str) -> Optional[list]:
    p = state.run_dir / rel
    if not p.is_file():
        return None
    try:
        return io_utils.read_jsonl(p)
    except (OSError, ValueError) as exc:
        state.read_errors[rel] = f"could not be read: {exc}"
        return None


def _find_snapshot(run_dir: Path, kind: str) -> Optional[Path]:
    snap = run_dir / SNAPSHOT_DIR
    if not snap.is_dir():
        return None
    hits = sorted(snap.glob(SNAPSHOT_PATTERNS[kind]))
    return hits[-1] if hits else None


def load_run_state(
    run_dir: str | Path,
    *,
    profile: Optional[Profile] = None,
    catalogue: Optional[Catalogue] = None,
) -> RunState:
    """Load all files of a run that exist. Never raises for a missing or invalid file: the problem is
    kept in ``read_errors`` and the checklist counts the item as missing (FR-EVD-12)."""
    run_dir = Path(run_dir).resolve()
    state = RunState(run_dir=run_dir, run_id=run_dir.name)

    state.run_json = _read_json(state, "run.json")
    if isinstance(state.run_json, dict) and state.run_json.get("run_id"):
        state.run_id = str(state.run_json["run_id"])
    state.stage1 = _read_json(state, "stage1_load.json")
    state.stage2 = _read_json(state, "stage2_quality.json")
    state.stage3 = _read_json(state, "stage3_detect.json")
    state.stage4 = _read_json(state, "stage4_alerts.json")
    me = _read_json(state, "model_evidence.json")
    if isinstance(me, dict):  # tolerate {"methods": [...]}
        me = me.get("methods", me.get("model_evidence"))
    state.model_evidence = me if isinstance(me, list) else (None if me is None else [])
    state.log = _read_jsonl(state, "execution_log.jsonl")
    state.reviews = _read_jsonl(state, "reviews.jsonl")
    state.frozen = _read_json(state, "frozen.json")
    for p in sorted(run_dir.glob("replay_*.json")):
        obj = _read_json(state, p.name)
        if isinstance(obj, dict):
            state.replays.append((p.name, obj))

    inp = run_dir / INPUT_DIR
    if inp.is_dir():
        # Saved data copies (FR-EVD-08): files with a sibling <name>.sha256. The dataset meta copy
        # (<name>.meta.json) is context, not the input itself. If no file has a hash file, every
        # non-meta file counts as an input copy (so a lost .sha256 is reported as missing).
        files = [p for p in inp.iterdir() if p.is_file() and not p.name.endswith(".sha256")]
        hashed = [p for p in files if (inp / (p.name + ".sha256")).is_file()]
        chosen = hashed or [p for p in files if not p.name.endswith(".meta.json")]
        state.input_files = sorted(f"{INPUT_DIR}/{p.name}" for p in chosen)

    # ---- configuration snapshot (FR-GOV-02)
    for kind in SNAPSHOT_PATTERNS:
        p = _find_snapshot(run_dir, kind)
        state.snapshot_files[kind] = p.relative_to(run_dir).as_posix() if p else None
    if state.snapshot_files["profile"]:
        try:
            state.snapshot_profile = load_profile(run_dir / state.snapshot_files["profile"])
        except ConfigError as exc:
            state.read_errors[state.snapshot_files["profile"]] = str(exc)
    if state.snapshot_files["catalogue"]:
        try:
            state.snapshot_catalogue = load_catalogue(run_dir / state.snapshot_files["catalogue"])
        except ConfigError as exc:
            state.read_errors[state.snapshot_files["catalogue"]] = str(exc)
    state.profile = profile or state.snapshot_profile
    state.catalogue = catalogue or state.snapshot_catalogue

    if state.snapshot_files["matching_rule"]:
        try:
            raw = read_yaml_file(run_dir / state.snapshot_files["matching_rule"])
            state.matching_rule_version = str((raw.get("matching_rule") or {}).get("version") or "")
        except ConfigError as exc:
            state.read_errors[state.snapshot_files["matching_rule"]] = str(exc)

    # ---- evidence checklist: the run's copy, else the default one (written in the evidence)
    cl_path = run_dir / state.snapshot_files["checklist"] if state.snapshot_files["checklist"] else None
    if cl_path is None:
        state.checklist_source = "default (no copy in config_snapshot/)"
        try:
            cl_path = load_app_settings().checklist_path
        except ConfigError:
            cl_path = None
    if cl_path is not None and cl_path.is_file():
        try:
            state.checklist = read_yaml_file(cl_path)
            state.checklist_path = cl_path
        except ConfigError as exc:
            state.read_errors[str(cl_path)] = str(exc)
    return state


__all__ = ["RunState", "load_run_state", "evidence_versions", "read_yaml_file", "SNAPSHOT_PATTERNS"]
