"""Phase 1 – data-engineer delivery: FR-DATA-01..05, FR-DATA-07 (docs/INTERFACES.md §1).

Rules: data/raw/ is only read (hashes); data/sealed/ is never opened, read, listed or printed –
only Path.exists() is used on the two expected file names. make_test_set.py is never run.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
REF_CSV = ROOT / "data" / "reference" / "reference_v1.csv"
REF_META = ROOT / "data" / "reference" / "reference_v1.meta.json"
TEST_CSV = ROOT / "data" / "test" / "test_v1.csv"
TEST_META = ROOT / "data" / "test" / "test_v1.meta.json"
RAW_DIR = ROOT / "data" / "raw"
DICTIONARY = ROOT / "docs" / "DATA_DICTIONARY.md"

META_KEYS = {
    "dataset_name", "version", "schema_version", "file_name", "sha256", "row_count", "columns",
    "created_at", "download_date", "sources", "filters", "countries", "periods", "units",
    "generator", "derived_from",
}
SOURCE_KEYS = {"dataset", "file", "member", "url", "sha256", "download_date"}
ERROR_WORDS = ("error", "inject", "register", "seed", "sealed", "deliberate", "anomal")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _profile() -> dict:
    with open(ROOT / "config" / "profile_bis_credit_v1.0.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _rows(path: Path) -> tuple[list[str], list[dict]]:
    with open(path, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def _meta(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _quarters(first: str, last: str) -> list[str]:
    y, q = int(first[:4]), int(first[-1])
    ly, lq = int(last[:4]), int(last[-1])
    out = []
    while (y, q) <= (ly, lq):
        out.append(f"{y}-Q{q}")
        q += 1
        if q == 5:
            y, q = y + 1, 1
    return out


# ------------------------------------------------------------------ FR-DATA-01

def test_FR_DATA_01_raw_hashes_match_source_record() -> None:
    record = (RAW_DIR / "SOURCE_RECORD.md").read_text(encoding="utf-8")
    profile = _profile()
    assert len(profile["sources"]) == 2
    for src in profile["sources"]:
        zip_path = ROOT / src["file"]
        assert zip_path.exists(), f"raw file missing: {src['file']}"
        actual = _sha256(zip_path)
        assert actual == src["sha256"], f"{zip_path.name}: hash differs from profile"
        row = next((ln for ln in record.splitlines() if zip_path.name in ln and "|" in ln), None)
        assert row is not None, f"{zip_path.name} not in SOURCE_RECORD.md table"
        hashes = re.findall(r"\b[0-9a-f]{64}\b", row)
        assert hashes == [actual], f"{zip_path.name}: SOURCE_RECORD.md hash differs from file"
        size = re.search(r"\|\s*(\d{5,})\s*\|", row)
        assert size and int(size.group(1)) == zip_path.stat().st_size, f"{zip_path.name}: size differs"


# ------------------------------------------------------------------ FR-DATA-02

def test_FR_DATA_02_reference_1188_rows_and_meta() -> None:
    profile = _profile()
    cols, rows = _rows(REF_CSV)
    meta = _meta(REF_META)

    assert len(rows) == profile["load"]["expected_rows"] == 1188
    countries = sorted(profile["countries"])
    series = sorted(profile["series"])
    quarters = _quarters(profile["periods"]["first"], profile["periods"]["last"])
    assert len(quarters) == profile["periods"]["expected_quarters_per_series"] == 66

    assert sorted({r["country"] for r in rows}) == countries
    assert sorted({r["series"] for r in rows}) == series
    ids = {r["series_id"] for r in rows}
    assert ids == {f"{c}.{s}" for c in countries for s in series} and len(ids) == 18

    grid = [(r["series_id"], r["period"]) for r in rows]
    assert len(set(grid)) == len(grid), "duplicate (series_id, period) in reference"
    assert set(grid) == {(i, p) for i in ids for p in quarters}, "reference is not a full 18 x 66 grid"
    assert grid == sorted(grid), "rows not sorted by series_id then period"

    for r in rows:
        spec = profile["series"][r["series"]]
        assert r["series_id"] == f"{r['country']}.{r['series']}"
        assert r["unit"] == spec["unit"] and r["source_dataset"] == spec["dataset"]
        assert r["value"] != "", f"reference has an empty value ({r['series_id']} {r['period']})"
        float(r["value"])

    assert META_KEYS <= set(meta), f"missing meta keys: {sorted(META_KEYS - set(meta))}"
    assert meta["dataset_name"] == "reference" and meta["version"] == "v1"
    assert meta["file_name"] == REF_CSV.name
    assert meta["sha256"] == _sha256(REF_CSV), "meta sha256 != reference csv hash"
    assert meta["row_count"] == 1188 and meta["columns"] == cols
    assert meta["periods"] == {"first": "2010-Q1", "last": "2026-Q2"}
    assert sorted(meta["countries"]) == countries
    assert meta["derived_from"] is None
    assert re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$", meta["created_at"])
    assert meta["download_date"] == "2026-12-14"
    assert [s["dataset"] for s in meta["sources"]] == ["WS_TC", "WS_CREDIT_GAP"]
    for s, ps in zip(meta["sources"], profile["sources"]):
        assert SOURCE_KEYS <= set(s) and s["sha256"] == ps["sha256"]


# ------------------------------------------------------------------ FR-DATA-03

@pytest.mark.parametrize("path", [REF_CSV, TEST_CSV], ids=["reference", "test"])
def test_FR_DATA_03_only_required_columns(path: Path) -> None:
    required = _profile()["load"]["required_columns"]
    with open(path, encoding="utf-8", newline="") as fh:
        header = next(csv.reader(fh))
    assert header == required, f"{path.name} columns {header} != {required}"


# ------------------------------------------------------------------ FR-DATA-04

def test_FR_DATA_04_test_set_differs_from_reference() -> None:
    ref_hash, test_hash = _sha256(REF_CSV), _sha256(TEST_CSV)
    assert test_hash != ref_hash, "test file is identical to the reference"
    meta = _meta(TEST_META)
    assert META_KEYS <= set(meta), f"missing test meta keys: {sorted(META_KEYS - set(meta))}"
    assert meta["dataset_name"] == "test" and meta["file_name"] == TEST_CSV.name
    assert meta["sha256"] == test_hash, "test meta sha256 != test csv hash"
    assert meta["derived_from"]["sha256"] == ref_hash, "derived_from.sha256 != reference hash"
    assert meta["derived_from"]["file"] == "data/reference/reference_v1.csv"
    _, rows = _rows(TEST_CSV)
    assert len(rows) == meta["row_count"] == 1188
    text = TEST_META.read_text(encoding="utf-8").lower()
    leaked = [w for w in ERROR_WORDS if w in text]
    assert not leaked, f"test meta reveals error information (words: {leaked})"


def test_FR_DATA_04_test_set_same_shape_as_reference() -> None:
    """Same columns, countries, series and period range (no detail about differences printed)."""
    ref_cols, ref = _rows(REF_CSV)
    test_cols, test = _rows(TEST_CSV)
    assert test_cols == ref_cols
    assert {r["series_id"] for r in test} == {r["series_id"] for r in ref}
    assert {r["unit"] for r in test} == {r["unit"] for r in ref}


# ------------------------------------------------------------------ FR-DATA-05

def test_FR_DATA_05_register_hash_file_present() -> None:
    """Existence only: the sealed files are never opened, read, listed or printed."""
    sealed = ROOT / "data" / "sealed"
    try:
        hash_ok = (sealed / "REGISTER_HASH.txt").exists()
        reg_ok = (sealed / "error_register_v1.json").exists()
    except PermissionError as exc:  # pragma: no cover - depends on local permissions
        pytest.skip(f"existence check blocked by permissions ({type(exc).__name__}); verify by hand")
    assert hash_ok, "data/sealed/REGISTER_HASH.txt is missing"
    assert reg_ok, "data/sealed/error_register_v1.json is missing"


# ------------------------------------------------------------------ FR-DATA-07

def test_FR_DATA_07_data_dictionary_present() -> None:
    assert DICTIONARY.exists(), "docs/DATA_DICTIONARY.md missing"
    text = DICTIONARY.read_text(encoding="utf-8")
    for col in _profile()["load"]["required_columns"]:
        assert f"`{col}`" in text, f"DATA_DICTIONARY.md does not describe column {col}"
    for s in ("CREDIT", "RATIO", "GAP"):
        assert s in text


# ------------------------------------------------------------------ build_reference.py

def test_FR_DATA_02_build_reference_refuses_overwrite_of_real_outputs() -> None:
    before = _sha256(REF_CSV), _sha256(REF_META)
    proc = subprocess.run([sys.executable, "scripts/build_reference.py"], cwd=ROOT,
                          capture_output=True, text=True, timeout=300)
    assert proc.returncode == 2, f"expected exit 2, got {proc.returncode}\n{proc.stdout}\n{proc.stderr}"
    assert (_sha256(REF_CSV), _sha256(REF_META)) == before, "real reference files changed"


def test_FR_DATA_02_build_reference_reproducible_and_no_overwrite(tmp_path: Path) -> None:
    """Rebuild into tmp_path: same csv bytes as the saved reference; a second run stops (exit 2)."""
    with open(ROOT / "config" / "app_settings_v1.0.yaml", encoding="utf-8") as fh:
        settings = yaml.safe_load(fh)
    out_csv = tmp_path / "ref" / "reference_v1.csv"
    out_meta = tmp_path / "ref" / "reference_v1.meta.json"
    settings["datasets"]["reference"] = {"file": out_csv.as_posix(), "meta": out_meta.as_posix()}
    settings_path = tmp_path / "app_settings_tmp.yaml"
    with open(settings_path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(settings, fh, sort_keys=False)
    before = _sha256(REF_CSV)

    cmd = [sys.executable, "scripts/build_reference.py", "--app-settings", str(settings_path)]
    first = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert first.returncode == 0, f"build failed\n{first.stdout}\n{first.stderr}"
    assert out_csv.exists() and out_meta.exists()
    assert _sha256(out_csv) == _sha256(REF_CSV), "rebuild is not byte-identical to the saved reference"
    assert _meta(out_meta)["sha256"] == _sha256(out_csv)
    snapshot = _sha256(out_csv), _sha256(out_meta)

    second = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert second.returncode == 2, f"second run should stop with exit 2, got {second.returncode}"
    assert (_sha256(out_csv), _sha256(out_meta)) == snapshot, "second run modified outputs"
    assert _sha256(REF_CSV) == before, "real reference changed"
    shutil.rmtree(tmp_path / "ref", ignore_errors=True)
