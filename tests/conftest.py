"""Shared pytest fixtures for the AEGIS MVP test suite (owner: qa-tester).

Rules for every test:
- never edit the real files under config/ (use the tmp copies below);
- never read, list or print anything under data/sealed/;
- never write under data/raw/.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any, Callable

import pytest
import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

PROFILE_FILE = PROJECT_ROOT / "config" / "profile_bis_credit_v1.0.yaml"
PINNED_PROFILE = "config/profile_bis_credit_v1.0.yaml"  # profile the suite pins (see make_app_settings)
CATALOGUE_FILE = PROJECT_ROOT / "config" / "control_catalogue_v1.1.yaml"


@pytest.fixture(scope="session")
def project_root() -> Path:
    return PROJECT_ROOT


# =====================================================================================
# The suite never depends on the REAL governance/ folder (which profile the user or the Lead made
# active, change log entries). Every in-process call that would read the real governance settings
# (aegis default file, or the same file named in config/app_settings) is redirected to an EMPTY
# scratch governance store, so the app settings default profile (v1.0) is the active one, exactly
# as on a fresh install. Tests that pass their own governance settings file are not touched.
# Subprocesses (CLI) pin the profile with --profile where the version matters.
# =====================================================================================
REAL_GOVERNANCE_SETTINGS = (PROJECT_ROOT / "config" / "governance_v1.0.yaml").resolve()
QA_GOVERNANCE: dict = {}


@pytest.fixture(scope="session", autouse=True)
def _qa_isolated_governance(tmp_path_factory):
    import aegis.governance.change as gc

    root = tmp_path_factory.mktemp("qa_governance")
    data = _read_yaml(REAL_GOVERNANCE_SETTINGS)
    data["governance"]["storage_dir"] = (root / "governance").as_posix()  # never created by us: empty
    scratch = root / "governance_qa.yaml"
    _write_yaml(scratch, data)
    QA_GOVERNANCE.update(settings=scratch, store=root / "governance")
    orig_default, orig_load = gc.DEFAULT_SETTINGS, gc.load_settings

    def _load(path=None):
        if path is None or gc.resolve_path(path).resolve() == REAL_GOVERNANCE_SETTINGS:
            path = scratch
        return orig_load(path)

    gc.DEFAULT_SETTINGS = str(scratch)
    gc.load_settings = _load
    yield QA_GOVERNANCE
    gc.DEFAULT_SETTINGS, gc.load_settings = orig_default, orig_load


@pytest.fixture(scope="session")
def profile_path() -> Path:
    return PROFILE_FILE


@pytest.fixture(scope="session")
def catalogue_path() -> Path:
    return CATALOGUE_FILE


@pytest.fixture
def tmp_profile(tmp_path: Path) -> Path:
    """A writable copy of the provided profile, safe to mutate."""
    dst = tmp_path / "profile_copy.yaml"
    shutil.copyfile(PROFILE_FILE, dst)
    return dst


@pytest.fixture
def tmp_catalogue(tmp_path: Path) -> Path:
    """A writable copy of the provided control catalogue, safe to mutate."""
    dst = tmp_path / "catalogue_copy.yaml"
    shutil.copyfile(CATALOGUE_FILE, dst)
    return dst


def _read_yaml(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _write_yaml(path: Path, data: Any) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True)


@pytest.fixture
def mutate_yaml() -> Callable[[Path, Callable[[Any], None]], Path]:
    """Return a helper: mutate_yaml(path, fn) loads YAML, applies fn(data) in place, saves it."""

    def _mutate(path: Path, fn: Callable[[Any], None]) -> Path:
        data = _read_yaml(path)
        fn(data)
        _write_yaml(path, data)
        return path

    return _mutate


# Catalogue v1.0 (provided) is kept for history but refused by the loader (D-010: stray keys).
CATALOGUE_V1_0_FILE = PROJECT_ROOT / "config" / "control_catalogue_v1.0.yaml"


@pytest.fixture(scope="session")
def catalogue_v1_0_path() -> Path:
    return CATALOGUE_V1_0_FILE


# =====================================================================================
# Phase 1 pipeline fixtures: runs go to a temporary runs folder (the real runs/ is untouched).
# =====================================================================================
import csv as _csv
import hashlib as _hashlib
import json as _json
import time as _time
from datetime import datetime as _dt
from zoneinfo import ZoneInfo as _ZoneInfo

REFERENCE_CSV = PROJECT_ROOT / "data" / "reference" / "reference_v1.csv"
REFERENCE_META = PROJECT_ROOT / "data" / "reference" / "reference_v1.meta.json"
APP_SETTINGS_FILE = PROJECT_ROOT / "config" / "app_settings_v1.0.yaml"
FIXED_NOW = _dt(2026, 12, 14, 15, 0, 0, tzinfo=_ZoneInfo("Europe/Paris"))


def sha256_of(path: Path) -> str:
    h = _hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_app_settings(folder: Path, extra_datasets: dict | None = None):
    """AppSettings whose runs_dir is ``folder/runs``; extra datasets {name: (csv, meta)}."""
    from aegis.config import load_app_settings

    data = _read_yaml(APP_SETTINGS_FILE)
    data["runs_dir"] = (folder / "runs").as_posix()
    # Pinned: the suite's expectations (61 reference alerts, the 14 Dec official runs) are for profile v1.0.
    # The real app settings default may name another version (v1.1 since D-073); v1.1 is tested explicitly.
    data["default_profile"] = PINNED_PROFILE
    for name, (csv_path, meta_path) in (extra_datasets or {}).items():
        data["datasets"][name] = {"file": Path(csv_path).as_posix(), "meta": Path(meta_path).as_posix()}
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "app_settings_qa.yaml"
    n = 0
    while path.exists():
        n += 1
        path = folder / f"app_settings_qa_{n}.yaml"
    _write_yaml(path, data)
    return load_app_settings(path)


def reference_rows() -> tuple[list[str], list[dict]]:
    with open(REFERENCE_CSV, encoding="utf-8", newline="") as fh:
        reader = _csv.DictReader(fh)
        return list(reader.fieldnames or []), [dict(r) for r in reader]


def write_dataset(folder: Path, name: str, header: list[str], rows: list[dict],
                  meta_updates: dict | None = None, recompute_hash: bool = True) -> tuple[Path, Path]:
    """Write a synthetic csv + meta. The meta is the reference meta with file_name, row_count and
    (unless ``recompute_hash`` is False) sha256 updated, then ``meta_updates`` applied."""
    folder.mkdir(parents=True, exist_ok=True)
    csv_path = folder / f"{name}.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=header, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    with open(REFERENCE_META, encoding="utf-8") as fh:
        meta = _json.load(fh)
    meta.update(dataset_name=name, file_name=csv_path.name, row_count=len(rows), columns=header)
    if recompute_hash:
        meta["sha256"] = sha256_of(csv_path)
    meta.update(meta_updates or {})
    meta_path = folder / f"{name}.meta.json"
    meta_path.write_text(_json.dumps(meta, indent=2), encoding="utf-8")
    return csv_path, meta_path


@pytest.fixture
def synth(tmp_path: Path):
    """Factory: synth(mutate, name="synth", header=None, meta_updates=None, recompute_hash=True)
    -> (app_settings, csv_path, meta_path). ``mutate(rows) -> rows`` edits a copy of the reference."""

    def _make(mutate=None, name: str = "synth", header: list[str] | None = None,
              meta_updates: dict | None = None, recompute_hash: bool = True):
        hdr, rows = reference_rows()
        rows = mutate(rows) if mutate else rows
        csv_path, meta_path = write_dataset(tmp_path / "data", name, header or hdr, rows,
                                            meta_updates, recompute_hash)
        app = make_app_settings(tmp_path, {name: (csv_path, meta_path)})
        return app, csv_path, meta_path

    return _make


@pytest.fixture
def stage_ctx():
    """Factory: stage_ctx(app, dataset) -> RunContext (new run folder in the tmp runs dir)."""
    from aegis.context import create_run_context
    from aegis.models import RunRequest

    def _make(app, dataset: str):
        return create_run_context(RunRequest(dataset=dataset, run_by="qa"), app_settings=app,
                                  now=FIXED_NOW)

    return _make


@pytest.fixture(scope="session")
def session_app(tmp_path_factory):
    return make_app_settings(tmp_path_factory.mktemp("qa_runs"))


def _timed_run(app, dataset: str):
    from aegis.models import RunRequest
    from aegis.pipeline.runner import run

    t0 = _time.perf_counter()
    res = run(RunRequest(dataset=dataset, run_by="qa"), app_settings=app)
    return res, _time.perf_counter() - t0


@pytest.fixture(scope="session")
def reference_run(session_app):
    """(RunResult, seconds) of one real reference run in the session tmp runs folder."""
    return _timed_run(session_app, "reference")


@pytest.fixture(scope="session")
def reference_run_2(session_app, reference_run):
    return _timed_run(session_app, "reference")


@pytest.fixture(scope="session")
def test_run(session_app):
    """(RunResult, seconds) of one real test-dataset run. Report only aggregates from it."""
    return _timed_run(session_app, "test")


def read_json_file(path: Path):
    with open(path, encoding="utf-8") as fh:
        return _json.load(fh)


# =====================================================================================
# Phase 2: isolate the whole application (CLI, UI, governance, reviewer-time) in tmp folders.
# Uses the D-03 environment variables when the code honours them, and also patches
# ``load_app_settings`` in every loaded aegis module so in-process calls never touch the real runs/.
# =====================================================================================
import os as _os
import subprocess as _subprocess
import sys as _sys


def env_override_supported() -> bool:
    """True when a fresh Python process honours AEGIS_RUNS_DIR (qa D-03)."""
    probe = PROJECT_ROOT / "runs"  # any folder different from a marker
    marker = "__qa_env_probe__"
    env = dict(_os.environ, AEGIS_RUNS_DIR=str(Path(_os.environ.get("TEMP", ".")) / marker))
    code = "from aegis.config import load_app_settings as l; print(l().runs_path)"
    try:
        out = _subprocess.run([_sys.executable, "-c", code], cwd=PROJECT_ROOT, env=env, capture_output=True,
                              text=True, timeout=60)
    except Exception:  # noqa: BLE001
        return False
    return out.returncode == 0 and marker in out.stdout and str(probe) not in out.stdout


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """App settings with a tmp runs folder, active everywhere in this process (and via env vars)."""
    import aegis.config as config

    app = make_app_settings(tmp_path / "iso")
    app_file = Path(app.source_path) if getattr(app, "source_path", None) else None
    orig = config.load_app_settings

    def fake(path=None):
        return app if path is None else orig(path)

    for name, mod in list(_sys.modules.items()):
        if (name == "aegis" or name.startswith("aegis.")) and getattr(mod, "load_app_settings", None) is orig:
            monkeypatch.setattr(mod, "load_app_settings", fake)
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(app.runs_path))
    if app_file is not None:
        monkeypatch.setenv("AEGIS_APP_SETTINGS", str(app_file))
    return app


# --------------------------------------------------------------------------- sign-in (D-065 -> V2 D-076/D-078)
# Every API answer needs a signed-in AEGIS account with the right role. There are no passwords and no
# links (D-078): a person an administrator added signs in by typing their email. Client-sent person
# fields are ignored. API tests sign their TestClient in with ``sign_in``, which creates the account (in a
# SCRATCH users folder, never the real users/) with the roles it needs, then signs in by email.
#
# The whole suite runs with AEGIS_USERS_DIR = a temporary folder and AEGIS_ACCOUNTS_SETTINGS = a scratch
# copy of config/accounts_settings_v1.1.yaml whose allowed_domains also hold the test domains below
# (tests/test_accounts.py checks the real file's domain rule separately). Set in pytest_configure, i.e.
# before any test module is imported, and inherited by CLI subprocesses.
QA_EMAIL = "qa.tester@example.com"
QA_TEST_DOMAINS = ["example.com", "interexco.fr"]
QA_DEFAULT_ROLES = ["viewer", "reviewer", "analyst", "approver"]  # every permission except users.manage
REAL_ACCOUNTS_SETTINGS = PROJECT_ROOT / "config" / "accounts_settings_v1.1.yaml"   # default since D-088 (roles v1.1)
QA_ACCOUNTS: dict = {}


def pytest_configure(config) -> None:
    import tempfile

    root = Path(tempfile.mkdtemp(prefix="qa_accounts_"))
    data = _read_yaml(REAL_ACCOUNTS_SETTINGS)
    s = data["accounts_settings"]
    s["allowed_domains"] = list(s["allowed_domains"]) + [d for d in QA_TEST_DOMAINS if d not in s["allowed_domains"]]
    s["users_dir"] = (root / "users").as_posix()
    scratch = root / "accounts_settings_qa.yaml"
    _write_yaml(scratch, data)
    QA_ACCOUNTS.update(root=root, settings=scratch, users=root / "users",
                       old_env={k: _os.environ.get(k) for k in ("AEGIS_USERS_DIR", "AEGIS_ACCOUNTS_SETTINGS")})
    _os.environ["AEGIS_USERS_DIR"] = str(root / "users")
    _os.environ["AEGIS_ACCOUNTS_SETTINGS"] = str(scratch)
    # D-083: tests never reach a real storage database
    QA_ACCOUNTS["old_env"]["DATABASE_URL"] = _os.environ.pop("DATABASE_URL", None)


def pytest_unconfigure(config) -> None:
    for k, v in (QA_ACCOUNTS.get("old_env") or {}).items():
        if v is None:
            _os.environ.pop(k, None)
        else:
            _os.environ[k] = v
    if QA_ACCOUNTS.get("root"):
        shutil.rmtree(QA_ACCOUNTS["root"], ignore_errors=True)


def ensure_user(email: str = QA_EMAIL, roles: list[str] | None = None) -> str:
    """Create (or update) a test account with exactly ``roles`` (default QA_DEFAULT_ROLES), active.
    Returns the email (lower case)."""
    from api import accounts

    email = email.strip().lower()
    roles = list(roles if roles is not None else QA_DEFAULT_ROLES)
    u = accounts.get_user(email)
    if u is None:
        accounts.create_user(email, roles, None)
        return email
    if not u.get("active"):
        accounts.update_user(email, None, active=True)
    if sorted(u.get("roles") or []) != sorted(roles):
        accounts.update_user(email, None, roles=roles)
    return email


def sign_in(client: Any, email: str = QA_EMAIL, roles: list[str] | None = None) -> Any:
    """Sign a FastAPI TestClient in by email (POST /api/auth/login, D-078) for a test account holding
    ``roles`` (default: every role except admin) and return it."""
    email = ensure_user(email, roles)
    r = client.post("/api/auth/login", json={"email": email})
    assert r.status_code == 200, r.text
    return client


@pytest.fixture(autouse=True)
def _reset_sign_in_brake():
    """Refused sign-ins are counted per connection (all test clients share one address): start clean."""
    mod = sys.modules.get("api.accounts")
    if mod is not None:
        mod.reset_brake()
    yield
