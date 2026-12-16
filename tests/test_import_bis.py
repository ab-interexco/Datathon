"""Import of raw BIS downloads (V2, settings config/import_settings_v1.1.yaml; owner: data-engineer).

aegis/data/bis_flat.py (streaming converter) and POST /api/imports with .zip / .csv BIS files, one
or several per import.

SAFETY: data/raw is only READ (in memory) and hashed before and after; AEGIS_RUNS_DIR and
AEGIS_IMPORTS_DIR point to scratch folders; the real runs/ folder is compared before and after;
data/sealed is never listed, opened or read.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import time
import tracemalloc
import zipfile
from pathlib import Path

import pytest
import yaml

from conftest import PROJECT_ROOT, make_app_settings, sign_in

from aegis.data import bis_flat

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

RAW = PROJECT_ROOT / "data" / "raw"
TC_ZIP = RAW / "WS_TC_csv_flat.zip"
GAP_ZIP = RAW / "WS_CREDIT_GAP_csv_flat.zip"
REF_CSV = PROJECT_ROOT / "data" / "reference" / "reference_v1.csv"
PROFILE = PROJECT_ROOT / "config" / "profile_bis_credit_v1.0.yaml"
SETTINGS = PROJECT_ROOT / "config" / "import_settings_v1.1.yaml"
POLL_S = 240

NEITHER = ("This file is neither the AEGIS format nor a BIS download. Use the template, or the CSV/ZIP file "
           "downloaded from the BIS data portal (WS_TC or WS_CREDIT_GAP).")
SEMI = "This file uses ';' as separator. Save it as 'CSV UTF-8 (comma delimited)' or use the template."
GAP_NOTE = "Only credit and ratio series were found; the credit gap (WS_CREDIT_GAP) was not included."

pytestmark = pytest.mark.skipif(not (TC_ZIP.is_file() and GAP_ZIP.is_file() and REF_CSV.is_file()
                                     and SETTINGS.is_file()), reason="raw BIS zips, reference or settings missing")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _snap(folder: Path) -> dict[str, str]:
    if not folder.exists():
        return {}
    return {p.relative_to(folder).as_posix(): f"{p.stat().st_size}:{p.stat().st_mtime_ns}"
            for p in folder.rglob("*") if p.is_file()}


@pytest.fixture(scope="module")
def raw_bytes() -> dict[str, bytes]:
    return {"tc": TC_ZIP.read_bytes(), "gap": GAP_ZIP.read_bytes()}


@pytest.fixture(scope="module")
def gap_csv(raw_bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(raw_bytes["gap"])) as zf:
        return zf.read("WS_CREDIT_GAP_csv_flat.csv")


@pytest.fixture(scope="module")
def spec() -> bis_flat.ConvertSpec:
    return bis_flat.ConvertSpec.from_profile(yaml.safe_load(PROFILE.read_text(encoding="utf-8")))


@pytest.fixture(scope="module", autouse=True)
def raw_and_runs_unchanged():
    """data/raw byte-identical; nothing written by these tests into the real runs/ folder."""
    import sys

    sys.path.insert(0, str(PROJECT_ROOT / "tests" / "browser"))
    from b6_smoke import real_changes

    raw_before = {p.name: _sha(p) for p in RAW.iterdir() if p.is_file()}
    runs_before = _snap(PROJECT_ROOT / "runs")
    yield
    assert {p.name: _sha(p) for p in RAW.iterdir() if p.is_file()} == raw_before, "data/raw changed"
    problems = real_changes("runs", runs_before, _snap(PROJECT_ROOT / "runs"))
    assert not problems, "\n".join(problems)


# =========================================================================== converter (module)
def _sources(name: str, data: bytes) -> list[bis_flat.Source]:
    fh = io.BytesIO(data)
    if name.endswith(".zip"):
        return bis_flat.zip_sources(name, fh, 10, 1 << 30)
    return [bis_flat.csv_source(name, fh)]


def test_rules_clean_header_and_code() -> None:
    assert bis_flat.clean_header("BORROWERS_CTY:Borrowers' country") == "BORROWERS_CTY"
    assert bis_flat.clean_code("HU: Hungary") == "HU"
    assert bis_flat.clean_code("770: Percentage of GDP") == "770"
    assert bis_flat.clean_cell("OBS_VALUE", " 12.5 ") == "12.5"
    assert bis_flat.dataflow_id("BIS:WS_TC(2.0): Total credit") == "WS_TC"
    assert bis_flat.dataflow_id("BIS:WS_CREDIT_GAP(1.0): Credit-to-GDP gaps") == "WS_CREDIT_GAP"
    assert bis_flat.quarter_index("2010-Q1") == 2010 * 4 and bis_flat.quarter_index("2010") is None


def test_both_zips_give_exactly_the_reference_file(raw_bytes, spec) -> None:
    """Same profile v1.0 window: the converted table is byte-identical to data/reference/reference_v1.csv."""
    results = [bis_flat.convert_source(s, spec) for n, k in (("WS_TC_csv_flat.zip", "tc"),
                                                              ("WS_CREDIT_GAP_csv_flat.zip", "gap"))
               for s in _sources(n, raw_bytes[k])]
    assert [(r.dataset, r.rows_kept) for r in results] == [("WS_TC", 792), ("WS_CREDIT_GAP", 396)]
    assert all(r.bad_periods == 0 for r in results)
    rows = bis_flat.tidy_table(results, spec)
    assert len(rows) == 1188
    assert bis_flat.csv_bytes(rows, spec) == REF_CSV.read_bytes()


def test_order_of_files_does_not_matter(raw_bytes, spec) -> None:
    a = [bis_flat.convert_source(s, spec) for s in _sources("g.zip", raw_bytes["gap"]) + _sources("t.zip", raw_bytes["tc"])]
    assert bis_flat.csv_bytes(bis_flat.tidy_table(a, spec), spec) == REF_CSV.read_bytes()


def test_streaming_memory_and_time_on_ws_tc(raw_bytes, spec) -> None:
    """The 75 MB WS_TC CSV is streamed from the zip: peak traced memory stays far below the file size."""
    src = _sources("WS_TC_csv_flat.zip", raw_bytes["tc"])[0]
    assert src.size > 70 * 1024 * 1024
    tracemalloc.start()
    t0 = time.perf_counter()
    try:
        res = bis_flat.convert_source(src, spec)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    took = time.perf_counter() - t0
    print(f"\nWS_TC zip: {res.rows_read} rows read, {res.rows_kept} kept, peak {peak / 2**20:.2f} MB, {took:.1f} s (traced)")
    assert res.rows_kept == 792 and res.rows_read > 100_000
    assert peak < 32 * 1024 * 1024, f"peak {peak / 2**20:.1f} MB: not streaming"


def test_sniff_formats() -> None:
    req = ["series_id", "country", "series", "source_dataset", "unit", "period", "value"]
    assert bis_flat.sniff(["FREQ:Frequency", "TIME_PERIOD:Time period or range", "OBS_VALUE:Observation Value"], req) == "bis_flat"
    assert bis_flat.sniff(req, req) == "aegis"
    assert bis_flat.sniff(["series_id", "country"], req) == "aegis"  # the AEGIS pre-check names the missing columns
    assert bis_flat.sniff([";".join(req)], req) == "semicolon"
    assert bis_flat.sniff(["a", "b"], req) == "unknown"


# =========================================================================== API
@pytest.fixture
def sc(tmp_path, monkeypatch):
    root = tmp_path / "qa_bis_import"
    runs, imports = root / "runs", root / "imports"
    runs.mkdir(parents=True)
    imports.mkdir()
    monkeypatch.delenv("AEGIS_IMPORT_SETTINGS", raising=False)  # the default = v1.1
    monkeypatch.setenv("AEGIS_APP_SETTINGS", str(make_app_settings(root / "settings").source_path))
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    monkeypatch.setenv("AEGIS_IMPORTS_DIR", str(imports))
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        sign_in(c)
        yield {"c": c, "imports": imports, "runs": runs, "mp": monkeypatch, "root": root}


def _post(c, files: list[tuple[str, bytes]], label: str | None = None):
    mp = [("file", (n, d, "application/zip" if n.endswith(".zip") else "text/csv")) for n, d in files]
    return c.post("/api/imports", data={"label": label} if label else {}, files=mp)


def _refused(r, message: str, field: str = "file") -> None:
    assert r.status_code == 422, r.text
    assert r.json() == {"detail": "The file cannot be imported.", "fields": [{"field": field, "message": message}]}


def _zip(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for n, d in members.items():
            zf.writestr(n, d)
    return buf.getvalue()


def test_api_both_zips_saved_as_the_reference_table(sc, raw_bytes) -> None:
    c, imports = sc["c"], sc["imports"]
    r = _post(c, [("WS_TC_csv_flat.zip", raw_bytes["tc"]), ("WS_CREDIT_GAP_csv_flat.zip", raw_bytes["gap"])], "bis both")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["rows"] == 1188 and body["source"] == "BIS download"
    assert body["countries"] == ["DE", "ES", "FR", "GB", "IT", "US"] and body["series"] == ["CREDIT", "GAP", "RATIO"]
    assert (body["first_period"], body["last_period"]) == ("2010-Q1", "2026-Q2")
    assert body["original_names"] == ["WS_TC_csv_flat.zip", "WS_CREDIT_GAP_csv_flat.zip"]
    assert [(x["name"], x["format"], x["dataset"], x["member"], x["rows_kept"]) for x in body["converted_from"]] == [
        ("WS_TC_csv_flat.zip", "bis_flat", "WS_TC", "WS_TC_csv_flat.csv", 792),
        ("WS_CREDIT_GAP_csv_flat.zip", "bis_flat", "WS_CREDIT_GAP", "WS_CREDIT_GAP_csv_flat.csv", 396)]
    assert [x["sha256"] for x in body["converted_from"]] == [_sha(TC_ZIP), _sha(GAP_ZIP)]
    assert all(x["rows_read"] > x["rows_kept"] for x in body["converted_from"])
    assert len(body["notes"]) == 1 and body["notes"][0].startswith("Converted from the BIS downloads: 1188 rows kept")
    saved = imports / body["file_name"]
    assert saved.read_bytes() == REF_CSV.read_bytes() and body["sha256"] == _sha(REF_CSV)
    assert sorted(p.name for p in imports.iterdir()) == sorted([saved.name, saved.stem + ".meta.json"]), \
        "uploaded originals must not be kept"
    meta = json.loads((imports / (saved.stem + ".meta.json")).read_text(encoding="utf-8"))
    assert meta["source"] == "BIS download" and meta["originals_kept"] is False
    assert meta["converter"]["version"] == bis_flat.CONVERTER_VERSION
    assert meta["profile"]["id"] == "BIS-CREDIT" and meta["profile"]["version"]
    assert [s["file"] for s in meta["sources"]] == ["WS_TC_csv_flat.zip", "WS_CREDIT_GAP_csv_flat.zip"]
    # listed like any import, and the normal run accepts it: the 5 load checks pass
    assert c.get("/api/imports").json()[0]["converted_from"] == body["converted_from"]
    rr = c.post("/api/runs", json={"dataset": "imported", "import_id": body["import_id"]})
    assert rr.status_code == 202, rr.text
    jid, deadline = rr.json()["job_id"], time.monotonic() + POLL_S
    while (j := c.get(f"/api/jobs/{jid}").json())["status"] == "RUNNING":
        assert time.monotonic() < deadline, "run still running"
        time.sleep(0.3)
    assert j["status"] == "COMPLETED", j
    run_dir = sc["runs"] / j["run_id"]
    lc = json.loads((run_dir / "stage1_load.json").read_text(encoding="utf-8"))["checks"]
    assert {x["control_id"]: x["result"] for x in lc} == {f"LD-0{i}": "PASS" for i in range(1, 6)}


def test_api_single_ws_tc_zip_says_gap_missing(sc, raw_bytes) -> None:
    r = _post(sc["c"], [("WS_TC_csv_flat.zip", raw_bytes["tc"])])
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["rows"] == 792 and b["series"] == ["CREDIT", "RATIO"]
    assert GAP_NOTE in b["notes"]
    assert b["converted_from"][0]["format"] == "bis_flat" and b["converted_from"][0]["rows_kept"] == 792
    ref = [l for l in REF_CSV.read_text(encoding="utf-8").splitlines() if ".GAP," not in l]
    assert (sc["imports"] / b["file_name"]).read_text(encoding="utf-8").splitlines() == ref


def test_api_csv_inside_the_zip_works(sc, gap_csv) -> None:
    r = _post(sc["c"], [("WS_CREDIT_GAP_csv_flat.csv", gap_csv)])
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["rows"] == 396 and b["series"] == ["GAP"] and b["converted_from"][0]["member"] is None
    assert b["converted_from"][0]["sha256"] == hashlib.sha256(gap_csv).hexdigest()
    assert "Only credit gap series were found; the credit and ratio (WS_TC) were not included." in b["notes"]
    ref = [l for l in REF_CSV.read_text(encoding="utf-8").splitlines() if ".GAP," in l or l.startswith("series_id")]
    assert (sc["imports"] / b["file_name"]).read_text(encoding="utf-8").splitlines() == ref


def test_api_aegis_file_unchanged_and_reports_format(sc) -> None:
    data = REF_CSV.read_bytes()
    r = _post(sc["c"], [("mine.csv", data)])
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["source"] == "AEGIS file" and b["notes"] == []
    assert b["converted_from"] == [{"name": "mine.csv", "member": None, "format": "aegis", "dataset": None,
                                    "rows_read": 1188, "rows_kept": 1188, "sha256": _sha(REF_CSV)}]
    assert (sc["imports"] / b["file_name"]).read_bytes() == data
    # the same AEGIS file inside a zip: the CSV member is saved unchanged
    r = _post(sc["c"], [("mine.zip", _zip({"mine.csv": data}))])
    assert r.status_code == 201, r.text
    assert (sc["imports"] / r.json()["file_name"]).read_bytes() == data
    assert r.json()["notes"] == ["The CSV file mine.csv inside mine.zip was imported."]


def test_api_neither_format_and_semicolon(sc) -> None:
    c = sc["c"]
    _refused(_post(c, [("other.csv", b"a,b,c\n1,2,3\n")]), NEITHER)
    semi = "\n".join(l.replace(",", ";") for l in REF_CSV.read_text(encoding="utf-8").splitlines()[:5]).encode()
    _refused(_post(c, [("excel_fr.csv", semi)]), SEMI)
    _refused(_post(c, [("other.zip", _zip({"x.csv": b"a,b\n1,2\n"}))]), f"other.zip (x.csv): {NEITHER}")
    assert list(sc["imports"].iterdir()) == []


def test_api_guards(sc, raw_bytes, gap_csv, tmp_path) -> None:
    c = sc["c"]
    _refused(_post(c, [("data.xlsx", b"x")]), "Only these file types can be imported: .csv, .zip.")
    five = [(f"f{i}.zip", raw_bytes["gap"] + bytes([i])) for i in range(5)]
    _refused(_post(c, five), "You can import at most 4 files at once.")
    _refused(_post(c, [("a.zip", raw_bytes["gap"]), ("b.zip", raw_bytes["gap"])]),
             "The same file was chosen twice: a.zip and b.zip.")
    _refused(_post(c, [("WS_CREDIT_GAP_csv_flat.zip", raw_bytes["gap"]), ("WS_CREDIT_GAP_csv_flat.csv", gap_csv)]),
             "Two files are the same BIS dataset (WS_CREDIT_GAP): WS_CREDIT_GAP_csv_flat.zip (WS_CREDIT_GAP_csv_flat.csv) "
             "and WS_CREDIT_GAP_csv_flat.csv. Please choose only one of them.")
    _refused(_post(c, [("mine.csv", REF_CSV.read_bytes()), ("WS_CREDIT_GAP_csv_flat.zip", raw_bytes["gap"])]),
             "A file in the AEGIS format must be imported on its own. Several files can be imported together "
             "only when they are all BIS downloads.")
    _refused(_post(c, [("bad.zip", b"PK not really a zip")]), "bad.zip is not a valid ZIP file.")
    _refused(_post(c, [("notes.zip", _zip({"readme.txt": b"hello"}))]), "notes.zip contains no CSV file.")
    many = _zip({f"m{i}.txt": b"x" for i in range(11)})
    _refused(_post(c, [("many.zip", many)]), "many.zip contains too many files (11); the limit is 10.")
    # zip bomb: 160 MB of zeros compress to a few hundred KB; refused from the declared size, never inflated
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        with zf.open("bomb.csv", "w", force_zip64=True) as fh:
            block = b"\0" * (1 << 20)
            for _ in range(160):
                fh.write(block)
    assert len(buf.getvalue()) < 1024 * 1024
    _refused(_post(c, [("bomb.zip", buf.getvalue())]), "bomb.zip is too big once unzipped (160 MB); the limit is 150 MB.")
    # a BIS dataset the profile does not use
    other = gap_csv.replace(b"BIS:WS_CREDIT_GAP(1.0)", b"BIS:WS_OTHER(1.0)")
    _refused(_post(c, [("WS_OTHER.csv", other)]),
             "WS_OTHER.csv is the BIS dataset WS_OTHER, which AEGIS does not use here. Use the BIS download(s) "
             "WS_TC and WS_CREDIT_GAP.")
    # rows outside the profile only
    head = gap_csv.split(b"\n", 1)[0]
    _refused(_post(c, [("india.csv", head + b"\n" + b"dataflow,BIS:WS_CREDIT_GAP(1.0): Credit-to-GDP gaps,I,Q: Quarterly,"
                                              b"IN: India,P: Private,A: All,C: Credit-to-GDP gaps,2015-Q1,1.0,,,,,,,,,\n")]),
             "No row of the file matches the active profile (countries FR, DE, IT, ES, GB, US; series CREDIT, RATIO, GAP; "
             "periods 2010-Q1 to 2026-Q2). Nothing was imported.")
    # size limits come from the settings: a smaller zip limit (scratch copy of v1.1)
    doc = yaml.safe_load(SETTINGS.read_text(encoding="utf-8"))
    doc["import_settings"]["bis"]["max_zip_bytes"] = 1000
    small = tmp_path / "qa_import_settings_small.yaml"
    small.write_text(yaml.safe_dump(doc), encoding="utf-8")
    sc["mp"].setenv("AEGIS_IMPORT_SETTINGS", str(small))
    _refused(_post(c, [("WS_TC_csv_flat.zip", raw_bytes["tc"])]), "The file is too big: the limit is 1000 bytes.")
    assert list(sc["imports"].iterdir()) == [], "a refused import was saved"


def test_api_v10_settings_keep_the_old_behaviour(sc, raw_bytes) -> None:
    sc["mp"].setenv("AEGIS_IMPORT_SETTINGS", str(PROJECT_ROOT / "config" / "import_settings_v1.0.yaml"))
    c = sc["c"]
    _refused(_post(c, [("WS_TC_csv_flat.zip", raw_bytes["tc"])]), "Only these file types can be imported: .csv.")
    _refused(_post(c, [("a.csv", REF_CSV.read_bytes()), ("b.csv", b"x")]), "Please import one file at a time.")
    r = _post(c, [("mine.csv", REF_CSV.read_bytes())])
    assert r.status_code == 201 and r.json()["converted_from"][0]["format"] == "aegis"
