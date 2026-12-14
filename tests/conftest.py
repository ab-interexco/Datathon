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
CATALOGUE_FILE = PROJECT_ROOT / "config" / "control_catalogue_v1.1.yaml"


@pytest.fixture(scope="session")
def project_root() -> Path:
    return PROJECT_ROOT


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
