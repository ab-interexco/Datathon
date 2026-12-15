"""Run context: run identifier, run folder, append-only writer, execution log and clock.

SRS: FR-EVD-12 (each stage writes as it finishes; failures logged), NFR-06 (never overwrite),
FR-EVD-11 (retention from the profile), FR-GOV-02 (config versions recorded via config_snapshot/),
NFR-03 (seed from the profile). Technical design sections 2, 4 and 6.

Typical use (runner):

    ctx = create_run_context(RunRequest(dataset="reference", run_by="ui"))
    with ctx.stage("load") as info:
        ...
        ctx.write_json("stage1_load.json", payload)
        info["rows_out"] = 1188
    ctx.finalize_run_identity("COMPLETED")
"""
from __future__ import annotations

import os
import re
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Iterator, Optional
from zoneinfo import ZoneInfo

from aegis import io_utils
from aegis.config import (
    PROJECT_ROOT,
    AppSettings,
    Catalogue,
    ConfigError,
    Profile,
    load_app_settings,
    load_catalogue,
    load_profile,
    load_yaml_version,
    resolve_path,
)
from aegis.models import RUN_RUNNING, RUN_STATUSES, RunIdentity, RunRequest
from aegis.version import AEGIS_VERSION

LOG_FILE = "execution_log.jsonl"
RUN_FILE = "run.json"
SNAPSHOT_DIR = "config_snapshot"
INPUT_DIR = "input"
LOG_EVENTS = ("start", "end", "warning", "failure", "info")

RUN_ID_RE = re.compile(r"^RUN-\d{8}-\d{6}-[A-Za-z0-9_]+-[0-9a-f]{4}$")

# File-name patterns used to find config files inside a config_snapshot/ folder (replay).
SNAPSHOT_PATTERNS = {
    "profile": "profile_*.yaml",
    "catalogue": "control_catalogue_*.yaml",
    "checklist": "evidence_checklist_*.yaml",
    "matching_rule": "matching_rule_*.yaml",
}


# --------------------------------------------------------------------------- identifiers
def make_run_id(dataset: str, now: datetime) -> str:
    """``RUN-YYYYMMDD-HHMMSS-<dataset>-<4 hex>``, e.g. ``RUN-20261214-153012-test-a1f3``.

    The 4 hex characters come from os.urandom: they only make the folder name unique and are not
    part of any detection result (alert IDs are run-independent, FR-EXP-02).
    """
    safe = re.sub(r"[^A-Za-z0-9_]", "_", dataset) or "dataset"
    return f"RUN-{now:%Y%m%d-%H%M%S}-{safe}-{os.urandom(2).hex()}"


def add_years(d: date, years: float) -> date:
    """Date plus a (possibly fractional) number of years; 29 Feb falls back to 28 Feb."""
    whole = int(years)
    try:
        out = d.replace(year=d.year + whole)
    except ValueError:  # 29 February
        out = d.replace(year=d.year + whole, day=28)
    frac = years - whole
    if frac:
        out += timedelta(days=round(frac * 365.25))
    return out


def rel_to_root(path: Path) -> str:
    """POSIX path relative to the project root when possible (portable in evidence), else absolute."""
    p = Path(path).resolve()
    try:
        return p.relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


# --------------------------------------------------------------------------- writer
class RunWriter:
    """Writes files inside one run folder and refuses to overwrite anything (NFR-06)."""

    def __init__(self, run_dir: Path):
        self.run_dir = Path(run_dir)

    def path(self, rel: str | Path) -> Path:
        """Absolute path of a file inside the run folder; refuses paths escaping the folder."""
        p = (self.run_dir / rel).resolve()
        root = self.run_dir.resolve()
        if p != root and root not in p.parents:
            raise ValueError(f"Path {rel} is outside the run folder {self.run_dir}")
        return p

    def exists(self, rel: str | Path) -> bool:
        return self.path(rel).exists()

    def write_json(self, rel: str | Path, obj: Any) -> Path:
        return io_utils.write_json_new(self.path(rel), obj)

    def write_text(self, rel: str | Path, text: str) -> Path:
        return io_utils.write_text_new(self.path(rel), text)

    def write_bytes(self, rel: str | Path, data: bytes) -> Path:
        return io_utils.write_bytes_new(self.path(rel), data)

    def write_csv(self, rel: str | Path, df: Any) -> Path:
        """Write a pandas DataFrame as UTF-8 CSV with "\\n" line endings and no index."""
        text = df.to_csv(index=False, lineterminator="\n")
        return io_utils.write_text_new(self.path(rel), text)

    def copy_file(self, src: str | Path, rel: str | Path) -> Path:
        return io_utils.copy_file_new(src, self.path(rel))

    def append_jsonl(self, rel: str | Path, obj: Any) -> Path:
        return io_utils.append_jsonl(self.path(rel), obj)


# --------------------------------------------------------------------------- context
@dataclass
class RunContext:
    """Everything a stage needs: identity, folder, settings, seed, clock, writer and logger."""

    run_id: str
    run_dir: Path
    profile: Profile
    catalogue: Catalogue
    app_settings: AppSettings
    request: RunRequest
    started_at: datetime
    dataset_file: Path
    config_files: dict[str, Optional[Path]] = field(default_factory=dict)
    checklist_version: Optional[str] = None
    now_fn: Optional[Callable[[], datetime]] = None  # injectable clock for tests
    current_stage: Optional[str] = None

    def __post_init__(self) -> None:
        self.run_dir = Path(self.run_dir)
        self.writer = RunWriter(self.run_dir)

    # ---- settings shortcuts
    @property
    def seed(self) -> int:
        """Random seed from the profile (NFR-03)."""
        return int(self.profile.random_seed)

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.profile.review.timezone)

    def clock(self) -> datetime:
        """Current time, timezone-aware, in the profile time zone (Europe/Paris)."""
        if self.now_fn is not None:
            return self.now_fn().astimezone(self.tz)
        return datetime.now(self.tz)

    def now_iso(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    # ---- writing (never overwrite)
    def path(self, rel: str | Path) -> Path:
        return self.writer.path(rel)

    def rel(self, path: str | Path) -> str:
        """POSIX path of a file relative to the run folder."""
        return Path(path).resolve().relative_to(self.run_dir.resolve()).as_posix()

    def write_json(self, rel: str | Path, obj: Any) -> Path:
        return self.writer.write_json(rel, obj)

    def write_text(self, rel: str | Path, text: str) -> Path:
        return self.writer.write_text(rel, text)

    def write_csv(self, rel: str | Path, df: Any) -> Path:
        return self.writer.write_csv(rel, df)

    def copy_file(self, src: str | Path, rel: str | Path) -> Path:
        return self.writer.copy_file(src, rel)

    def copy_input(self, src: str | Path | None = None) -> tuple[Path, str]:
        """Copy the exact input file into ``input/`` plus ``input/<name>.sha256`` (FR-EVD-08).

        Returns (path of the copy, SHA-256). Default source: the run's dataset file.
        """
        src_p = Path(src) if src is not None else self.dataset_file
        dst = self.writer.copy_file(src_p, f"{INPUT_DIR}/{src_p.name}")
        digest = io_utils.sha256_file(dst)
        self.writer.write_text(f"{INPUT_DIR}/{src_p.name}.sha256", f"{digest}  {src_p.name}\n")
        return dst, digest

    # ---- execution log (FR-EVD-12)
    def log(self, stage: str, event: str, message: str = "", **fields: Any) -> None:
        """Append one record to execution_log.jsonl: ts, run_id, stage, event, message + fields
        (e.g. rows_in, rows_out, warnings, failures, duration_s)."""
        if event not in LOG_EVENTS:
            raise ValueError(f"Unknown log event '{event}'. Use one of {', '.join(LOG_EVENTS)}")
        rec = {"ts": self.now_iso(), "run_id": self.run_id, "stage": stage, "event": event,
               "message": message}
        rec.update(fields)
        self.writer.append_jsonl(LOG_FILE, rec)

    def warn(self, stage: str, message: str, **fields: Any) -> None:
        self.log(stage, "warning", message, **fields)

    def info(self, stage: str, message: str, **fields: Any) -> None:
        self.log(stage, "info", message, **fields)

    @contextmanager
    def stage(self, name: str) -> Iterator[dict]:
        """Log stage start/end. The yielded dict collects fields for the 'end' record
        (rows_in, rows_out, ...). On exception: log 'failure' with the reason, then re-raise."""
        info: dict[str, Any] = {}
        t0 = datetime.now()
        self.current_stage = name
        self.log(name, "start", f"Stage {name} started")
        try:
            yield info
        except BaseException as exc:  # noqa: BLE001 - logged then re-raised
            self.log(
                name, "failure", f"Stage {name} failed: {exc}",
                error_type=type(exc).__name__,
                duration_s=round((datetime.now() - t0).total_seconds(), 3),
                **info,
            )
            raise
        else:
            self.log(
                name, "end", f"Stage {name} finished",
                duration_s=round((datetime.now() - t0).total_seconds(), 3),
                **info,
            )
        finally:
            self.current_stage = None

    # ---- run identity (run.json)
    def build_run_identity(self, status: str, ended_at: Optional[str] = None) -> RunIdentity:
        """Run identity for run.json (FR-EVD-11: retention from the profile, never hard-coded)."""
        years = float(self.profile.evidence.retention_years)
        return RunIdentity(
            run_id=self.run_id,
            started_at=self.started_at.isoformat(timespec="seconds"),
            ended_at=ended_at,
            run_by=self.request.run_by,
            dataset=self.request.dataset,
            dataset_file=rel_to_root(self.dataset_file),
            status=status,
            profile_id=self.profile.profile.id,
            profile_version=self.profile.profile.version,
            catalogue_version=self.catalogue.catalogue.version,
            checklist_version=self.checklist_version,
            aegis_version=AEGIS_VERSION,
            retention_years=years,
            retention_until=add_years(self.started_at.date(), years),
            replay_of=self.request.replay_of,
        )

    def write_run_identity(self, status: str, ended_at: Optional[str] = None) -> Path:
        """Write run.json. It is the only file that may be rewritten, and only while the run is
        open (status RUNNING, no ended_at). Once ended (ended_at set), it is frozen forever."""
        if status not in RUN_STATUSES:
            raise ValueError(f"Unknown run status '{status}'")
        target = self.path(RUN_FILE)
        if target.exists():
            current = io_utils.read_json(target)
            if current.get("ended_at") or current.get("status") != RUN_RUNNING:
                raise FileExistsError(
                    f"run.json of {self.run_id} is final (status {current.get('status')}); "
                    "it cannot be changed"
                )
        identity = self.build_run_identity(status, ended_at)
        tmp = target.with_name(RUN_FILE + ".tmp")
        if tmp.exists():
            tmp.unlink()
        io_utils.write_json_new(tmp, identity)
        os.replace(tmp, target)  # atomic swap
        return target

    def finalize_run_identity(self, status: str) -> Path:
        """Close the run: final status (COMPLETED or FAILED_<STAGE>) and ended_at."""
        return self.write_run_identity(status, ended_at=self.now_iso())


# --------------------------------------------------------------------------- creation
def _find_in_dir(folder: Path, pattern: str, kind: str, required: bool) -> Optional[Path]:
    hits = sorted(folder.glob(pattern))
    if len(hits) > 1:
        raise ConfigError(f"Several {kind} files in {folder}: {', '.join(h.name for h in hits)}")
    if not hits:
        if required:
            raise ConfigError(f"No {kind} file ({pattern}) found in {folder}")
        return None
    return hits[0]


def default_profile_path(app: AppSettings) -> Path:
    """The ACTIVE profile (decision D-030, FR-GOV-03): ``aegis.governance.change.active_profile_path()``
    (last line of governance/active_profile.jsonl), with the governance settings file named in the app
    settings (``governance_settings``, defect D-24; the default file when not set). Falls back to the app settings default profile if
    the governance module or its files are not available or the path does not exist."""
    try:
        from aegis.governance.change import active_profile_path, load_settings

        # defect D-24: the governance file named in the app settings, as /api/profiles and monitoring read it
        gov = getattr(app, "governance_settings", None)
        p = Path(active_profile_path(load_settings(gov) if gov else None))
        if p.is_file():
            return p
    except Exception:  # noqa: BLE001 - governance problems must never block a run
        pass
    return app.profile_path


def _config_files(request: RunRequest, app: AppSettings) -> dict[str, Optional[Path]]:
    """Which config files this run uses: explicit request paths, else the snapshot folder
    (replay), else the defaults from app settings."""
    snap = resolve_path(request.config_dir) if request.config_dir else None
    if snap is not None and not snap.is_dir():
        raise ConfigError(f"The configuration folder to replay from does not exist: {snap}")
    defaults = {
        # only used when no explicit path and no snapshot folder (replays keep their snapshot)
        "profile": default_profile_path(app) if (snap is None and not request.profile_path) else None,
        "catalogue": app.catalogue_path,
        "checklist": app.checklist_path,
        "matching_rule": app.matching_rule_path,
    }
    out: dict[str, Optional[Path]] = {}
    for kind, pattern in SNAPSHOT_PATTERNS.items():
        explicit = {"profile": request.profile_path, "catalogue": request.catalogue_path}.get(kind)
        if explicit:
            out[kind] = resolve_path(explicit)
        elif snap is not None:
            out[kind] = _find_in_dir(snap, pattern, kind.replace("_", " "),
                                     required=kind in ("profile", "catalogue"))
        else:
            out[kind] = defaults[kind]
        if kind in ("checklist", "matching_rule") and out[kind] is not None and not out[kind].exists():
            out[kind] = None  # optional until the evidence engineer delivers them
    return out


def create_run_context(
    request: RunRequest,
    *,
    app_settings: Optional[AppSettings] = None,
    now: Optional[datetime] = None,
    now_fn: Optional[Callable[[], datetime]] = None,
) -> RunContext:
    """Load settings, create a NEW run folder (never reused) and snapshot the config files used.

    Raises ConfigError for invalid settings or an unknown dataset; FileNotFoundError if the
    dataset file does not exist (the run folder is then not created).
    """
    app = app_settings or load_app_settings()
    files = _config_files(request, app)
    profile = load_profile(files["profile"])
    catalogue = load_catalogue(files["catalogue"])

    if request.dataset not in app.datasets and not request.input_path:
        raise ConfigError(
            f"Unknown dataset '{request.dataset}'. Choose one of: {', '.join(app.datasets)}"
        )
    dataset_file = resolve_path(request.input_path) if request.input_path else app.dataset_file(
        request.dataset
    )
    if not dataset_file.is_file():
        raise FileNotFoundError(f"The dataset file was not found: {dataset_file}")

    tz = ZoneInfo(profile.review.timezone)
    started = (now or (now_fn() if now_fn else datetime.now(tz))).astimezone(tz)

    runs_root = resolve_path(request.runs_dir) if request.runs_dir else app.runs_path
    if "sealed" in {part.lower() for part in runs_root.parts}:  # guard, decision D-008
        raise ConfigError(f"The runs folder {runs_root} points into the sealed folder; not allowed")
    runs_root.mkdir(parents=True, exist_ok=True)
    run_dir: Optional[Path] = None
    run_id = ""
    for _ in range(20):
        run_id = make_run_id(request.dataset, started)
        candidate = runs_root / run_id
        try:
            candidate.mkdir(parents=False, exist_ok=False)
        except FileExistsError:
            continue
        run_dir = candidate
        break
    if run_dir is None:
        raise RuntimeError("Could not create a new, unique run folder")

    ctx = RunContext(
        run_id=run_id,
        run_dir=run_dir,
        profile=profile,
        catalogue=catalogue,
        app_settings=app,
        request=request,
        started_at=started,
        dataset_file=dataset_file,
        config_files=files,
        checklist_version=load_yaml_version(files["checklist"]) if files["checklist"] else None,
        now_fn=now_fn,
    )
    # Configuration evidence (FR-GOV-02, brief App. B "Configuration")
    for kind, src in files.items():
        if src is not None:
            ctx.copy_file(src, f"{SNAPSHOT_DIR}/{src.name}")
    ctx.write_run_identity(RUN_RUNNING)
    ctx.log(
        "run", "start", "Run created",
        dataset=request.dataset, dataset_file=rel_to_root(dataset_file), run_by=request.run_by,
        profile_version=profile.profile.version, catalogue_version=catalogue.catalogue.version,
        checklist_version=ctx.checklist_version, replay_of=request.replay_of,
        config_files={k: (v.name if v else None) for k, v in files.items()},
        catalogue_warnings=catalogue.warnings,
    )
    return ctx


# --------------------------------------------------------------------------- lookup helpers
def runs_root(app_settings: Optional[AppSettings] = None) -> Path:
    return (app_settings or load_app_settings()).runs_path


def run_dir_for(run_id: str, app_settings: Optional[AppSettings] = None) -> Path:
    """Folder of an existing run. Raises FileNotFoundError with a plain message."""
    if not run_id or any(c in run_id for c in "/\\") or run_id in (".", ".."):
        raise FileNotFoundError(f"'{run_id}' is not a valid run ID")
    d = runs_root(app_settings) / run_id
    if not d.is_dir():
        raise FileNotFoundError(f"No run with ID {run_id} in {runs_root(app_settings)}")
    return d


def read_run_identity(run_dir: Path) -> Optional[dict]:
    """Content of run.json, or None if it does not exist."""
    p = Path(run_dir) / RUN_FILE
    return io_utils.read_json(p) if p.exists() else None


__all__ = [
    "default_profile_path",
    "RunContext",
    "RunWriter",
    "create_run_context",
    "make_run_id",
    "run_dir_for",
    "read_run_identity",
    "runs_root",
    "add_years",
]
