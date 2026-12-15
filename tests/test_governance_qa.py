"""QA re-check of the active profile used by new runs (FR-GOV-03, D-030, QA defect D-24). Owner: qa-tester.

A run started without a profile version must use the ACTIVE profile of the governance file named in
the app settings (`governance_settings`): the same file that /api/profiles, /api/monitoring and the
Settings screen read. Only scratch governance stores are used; the real governance/ folder is never read.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import yaml

from aegis.config import PROJECT_ROOT, resolve_path
from aegis.context import default_profile_path
from aegis.governance.change import ACTIVE_FILE, active_profile_path, load_settings

REAL_GOVERNANCE_SETTINGS = PROJECT_ROOT / "config" / "governance_v1.0.yaml"
APP_DEFAULT_PROFILE = PROJECT_ROOT / "config" / "profile_bis_credit_v1.1.yaml"
OTHER_PROFILE = "config/profile_bis_credit_v1.2.yaml"


def _scratch_governance(tmp_path: Path, active: str | None) -> Path:
    """A governance settings file whose store is in tmp_path; `active` = profile path made active."""
    data = yaml.safe_load(REAL_GOVERNANCE_SETTINGS.read_text(encoding="utf-8"))
    store = tmp_path / "governance"
    store.mkdir()
    data["governance"]["storage_dir"] = store.as_posix()
    if active:
        rec = {"path": active, "version": "1.2", "set_at": "2026-12-15T10:00:00+01:00",
               "set_by": "qa-d24", "change_id": "CHG-QA-D24"}
        (store / ACTIVE_FILE).write_text(json.dumps(rec) + "\n", encoding="utf-8")
    settings = tmp_path / "governance_qa_d24.yaml"
    settings.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return settings


def test_FR_GOV_03_D24_runs_use_governance_file_named_in_app_settings(tmp_path: Path) -> None:
    gov = _scratch_governance(tmp_path, active=OTHER_PROFILE)
    app = SimpleNamespace(governance_settings=str(gov), profile_path=APP_DEFAULT_PROFILE)

    used = Path(default_profile_path(app)).resolve()
    shown = Path(active_profile_path(load_settings(gov))).resolve()  # what /api/profiles and Settings show

    assert used == shown == resolve_path(OTHER_PROFILE).resolve()


def test_FR_GOV_03_D24_without_governance_settings_falls_back_to_default(tmp_path: Path) -> None:
    # No governance_settings in the app settings: the default governance file is used. In the suite it
    # is redirected to an EMPTY scratch store (conftest), so the app settings default profile applies.
    app = SimpleNamespace(profile_path=APP_DEFAULT_PROFILE)
    assert Path(default_profile_path(app)).resolve() == Path(active_profile_path()).resolve()


def test_FR_GOV_03_D24_empty_store_named_in_app_settings_gives_app_default(tmp_path: Path) -> None:
    gov = _scratch_governance(tmp_path, active=None)
    app = SimpleNamespace(governance_settings=str(gov), profile_path=APP_DEFAULT_PROFILE)
    # active_profile() with an empty store answers the app settings default profile (fresh install).
    assert Path(default_profile_path(app)).resolve() == Path(active_profile_path(load_settings(gov))).resolve()
