"""Defect D-24 (FR-GOV-03, D-030): the runner's default profile follows the governance settings file named
in the app settings, like /api/profiles. Owner: pipeline-engineer. Only scratch files are written; the real
governance/ folder is read-only here."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from conftest import PROJECT_ROOT

from aegis.context import default_profile_path


def _gov(tmp: Path, active: str | None) -> Path:
    store = tmp / "gov_store"
    store.mkdir()
    if active:
        (store / "active_profile.jsonl").write_text(json.dumps({"path": active, "version": "x"}) + "\n",
                                                    encoding="utf-8")
    f = tmp / "governance_scratch.yaml"
    f.write_text(f"governance:\n  version: '1.0'\n  storage_dir: '{store.as_posix()}'\n", encoding="utf-8")
    return f


def test_D24_default_profile_reads_named_governance_file(tmp_path) -> None:
    v10 = PROJECT_ROOT / "config" / "profile_bis_credit_v1.0.yaml"
    other = tmp_path / "profile_scratch.yaml"
    other.write_bytes(v10.read_bytes())
    app = SimpleNamespace(governance_settings=str(_gov(tmp_path, other.as_posix())), profile_path=v10)
    assert default_profile_path(app) == other


def test_D24_empty_named_store_gives_app_default(tmp_path) -> None:
    from aegis.config import load_app_settings

    real = load_app_settings()
    app = SimpleNamespace(governance_settings=str(_gov(tmp_path, None)), profile_path=real.profile_path)
    assert Path(default_profile_path(app)).resolve() == Path(real.profile_path).resolve()


def test_D24_standard_install_unchanged() -> None:
    from aegis.config import load_app_settings
    from aegis.governance.change import active_profile_path

    app = load_app_settings()
    assert Path(default_profile_path(app)).resolve() == Path(active_profile_path()).resolve()
