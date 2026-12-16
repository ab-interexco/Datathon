"""Web API tests – "Import new data" (D-060 / D-061, docs/API.md v1.9 §10; owner: qa-tester).

POST /api/imports (multipart), GET /api/imports, GET /api/imports/template.csv, POST /api/runs with
dataset "imported", freeze / evaluate refused for imported runs, GET /api/datasets import item.

SAFETY: AEGIS_RUNS_DIR and AEGIS_IMPORTS_DIR point to qa_ scratch folders (AEGIS_IMPORT_SETTINGS to a
scratch copy for the size limit). The real data/ folder (every sub-folder except data/sealed, which is
never listed, opened or read), runs/ and config/ are fingerprinted before and after.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import shutil
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml

from conftest import PROJECT_ROOT, QA_EMAIL, make_app_settings, sign_in

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

REF_ID = "RUN-20261214-152919-reference-539c"
REF_CSV = PROJECT_ROOT / "data" / "reference" / "reference_v1.csv"
IMPORT_SETTINGS = PROJECT_ROOT / "config" / "import_settings_v1.0.yaml"
REQUIRED = ["series_id", "country", "series", "source_dataset", "unit", "period", "value"]
NAME_REFUSED = "The file name is not allowed: please use a plain file name, without folders."
POLL_S = 240

pytestmark = pytest.mark.skipif(not (IMPORT_SETTINGS.is_file() and REF_CSV.is_file()
                                     and (PROJECT_ROOT / "runs" / REF_ID).is_dir()),
                                reason="import settings, reference data or official run missing")


# --------------------------------------------------------------------------- helpers
def _snap(folder: Path) -> dict[str, str]:
    if not folder.exists():
        return {}
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def _made_by_qa(path: Path) -> bool:
    """A new file under data/: ours if it (or its .meta.json) says it was uploaded by a qa name."""
    meta = path if path.name.endswith(".meta.json") else path.with_name(path.stem + ".meta.json")
    try:
        by = str(json.loads(meta.read_text(encoding="utf-8")).get("uploaded_by") or "")
    except (OSError, ValueError):
        return path.parent.name != "imported"  # anything new outside data/imported is suspicious
    return by.lower().startswith("qa")


def _data_snapshot() -> dict[str, str]:
    """Every file of data/ except data/sealed (that folder is skipped by name, never entered)."""
    out: dict[str, str] = {}
    data = PROJECT_ROOT / "data"
    for child in sorted(data.iterdir()):
        if child.name.lower() == "sealed":
            continue
        if child.is_file():
            out[child.name] = hashlib.sha256(child.read_bytes()).hexdigest()
        else:
            out.update({f"{child.name}/{k}": v for k, v in _snap(child).items()})
    return out


def _json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _tz() -> ZoneInfo:
    prof = yaml.safe_load((PROJECT_ROOT / "config" / "profile_bis_credit_v1.0.yaml").read_text(encoding="utf-8"))
    return ZoneInfo(prof["review"]["timezone"])


def _upload(c, name: str, data: bytes, by: str = "qa-imp", label: str | None = None):
    form = {"uploaded_by": by} | ({"label": label} if label is not None else {})
    return c.post("/api/imports", data=form, files={"file": (name, data, "text/csv")})


def _run(c, import_id: str) -> dict:
    r = c.post("/api/runs", json={"dataset": "imported", "import_id": import_id, "run_by": "qa-imp"})
    assert r.status_code == 202, r.text
    jid = r.json()["job_id"]
    deadline = time.monotonic() + POLL_S
    while True:
        j = c.get(f"/api/jobs/{jid}").json()
        if j["status"] != "RUNNING":
            return j
        assert time.monotonic() < deadline, "import run still running"
        time.sleep(0.3)


def _alerts(run_dir: Path) -> list[dict]:
    return _json(run_dir / "stage4_alerts.json")["alerts"]


REF_BYTES = REF_CSV.read_bytes()
REF_LINES = REF_BYTES.decode("utf-8").splitlines()


# --------------------------------------------------------------------------- fixtures
@pytest.fixture(scope="module", autouse=True)
def real_project_unchanged():
    """Nothing written to the real data/ (sealed skipped), config/ or runs/ (other users' runs tolerated)."""
    import sys

    sys.path.insert(0, str(PROJECT_ROOT / "tests" / "browser"))
    from b6_smoke import real_changes

    before = {"data": _data_snapshot(), "config": _snap(PROJECT_ROOT / "config"), "runs": _snap(PROJECT_ROOT / "runs")}
    yield
    after = {"data": _data_snapshot(), "config": _snap(PROJECT_ROOT / "config"), "runs": _snap(PROJECT_ROOT / "runs")}
    # Teammates keep working while the suite runs (new config files, uploads in the live app): every file
    # that existed before must be byte-identical; a NEW file counts only if these tests could have made it.
    for part in ("data", "config"):
        changed = sorted(k for k in before[part] if after[part].get(k) != before[part][k])
        assert not changed, f"the real {part}/ folder was changed: {changed}"
    new_data = [k for k in set(after["data"]) - set(before["data"]) if _made_by_qa(PROJECT_ROOT / "data" / k)]
    assert not new_data, f"these tests wrote into the real data/ folder: {sorted(new_data)}"
    new_cfg = [k for k in set(after["config"]) - set(before["config"]) if k.startswith(("profile_", "control_catalogue_"))]
    assert not new_cfg, f"a settings version was written into the real config/ folder: {sorted(new_cfg)}"
    problems = real_changes("runs", before["runs"], after["runs"])
    assert not problems, "\n".join(problems)


@pytest.fixture
def sc(tmp_path, monkeypatch):
    root = tmp_path / "qa_imports"
    runs, imports = root / "runs", root / "imports"
    runs.mkdir(parents=True)
    imports.mkdir()
    monkeypatch.delenv("AEGIS_IMPORT_SETTINGS", raising=False)
    # app settings copy with profile v1.0 pinned (the real default is v1.1 since D-073)
    monkeypatch.setenv("AEGIS_APP_SETTINGS", str(make_app_settings(root / "settings").source_path))
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    monkeypatch.setenv("AEGIS_IMPORTS_DIR", str(imports))
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        sign_in(c)
        yield {"root": root, "runs": runs, "imports": imports, "c": c, "mp": monkeypatch}


# =========================================================================== template, list, datasets
def test_D060_template_and_empty_list(sc) -> None:
    c = sc["c"]
    r = c.get("/api/imports/template.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert 'filename="aegis_import_template.csv"' in r.headers["content-disposition"]
    lines = r.text.splitlines()
    assert lines == REF_LINES[:4], "template is not header + first 3 reference rows"
    assert lines[0].split(",") == REQUIRED
    assert c.get("/api/imports").json() == []
    ds = c.get("/api/datasets").json()
    imp = [d for d in ds if d["key"] == "imported"]
    assert len(imp) == 1 and imp[0]["kind"] == "import" and ds[-1]["key"] == "imported"
    assert imp[0]["imports_count"] == 0 and imp[0]["latest_import"] is None and imp[0]["file_found"] is False
    assert imp[0]["required_columns"] == REQUIRED and imp[0]["allowed_extensions"] == [".csv", ".zip"]  # settings v1.1 (BIS import)
    assert imp[0]["max_bytes"] == 10 * 1024 * 1024
    assert imp[0]["description"] == ("Your own file: the AEGIS template, or the WS_TC / WS_CREDIT_GAP files "
                                     "downloaded from the BIS data portal (.zip or .csv, several at once).")
    assert imp[0]["bis_limits"] == {"max_files": 4, "max_zip_bytes": 20971520, "max_csv_bytes": 104857600}


# =========================================================================== renamed copy of reference
def test_D060_renamed_reference_copy_same_61_alerts_and_saved_bytes(sc) -> None:
    c, imports, runs = sc["c"], sc["imports"], sc["runs"]
    r = _upload(c, "my credit data (copy).csv", REF_BYTES, label="copy test")
    assert r.status_code == 201, r.text
    b = r.json()
    iid = b["import_id"]
    today = datetime.now(_tz()).date().isoformat()
    assert iid.startswith("my_credit_data_copy_") and b["file_name"] == f"{iid}.csv"
    assert b["original_name"] == "my credit data (copy).csv" and b["uploaded_by"] == QA_EMAIL and b["label"] == "copy test"  # D-065
    assert b["rows"] == 1188 and b["columns"] == REQUIRED
    assert b["countries"] == ["DE", "ES", "FR", "GB", "IT", "US"] and b["series"] == ["CREDIT", "GAP", "RATIO"]
    assert (b["first_period"], b["last_period"]) == ("2010-Q1", "2026-Q2")
    saved = imports / b["file_name"]
    assert saved.read_bytes() == REF_BYTES, "saved file is not byte-identical"
    meta = _json(imports / f"{iid}.meta.json")
    assert meta["sha256"] == b["sha256"] == hashlib.sha256(REF_BYTES).hexdigest()
    assert meta["dataset_name"] == "imported" and meta["file_name"] == b["file_name"] and meta["row_count"] == 1188
    assert meta["download_date"] == today and meta["import_id"] == iid and meta["columns"] == REQUIRED
    assert meta["sources"] == [{"dataset": "user upload", "file": "my credit data (copy).csv", "uploaded_by": QA_EMAIL}]
    assert sorted(p.name for p in imports.iterdir()) == sorted([b["file_name"], f"{iid}.meta.json"])
    assert c.get("/api/imports").json() == [b]
    assert c.get("/api/datasets").json()[-1]["latest_import"] == b
    # run on it: same 61 alerts (IDs and scores) as the official reference run
    j = _run(c, iid)
    assert j["status"] == "COMPLETED", j
    rid = j["run_id"]
    assert "-imported-" in rid
    d = c.get(f"/api/runs/{rid}").json()
    assert d["dataset"] == "imported" and d["status"] == "COMPLETED"
    assert d["evidence"]["status"] == "COMPLETE" and d["evidence"]["completion_pct"] == 100.0
    assert d["input"]["sha256"] == meta["sha256"] and d["input"]["row_count"] == 1188
    new = {a["alert_id"]: a for a in _alerts(runs / rid)}
    ref = {a["alert_id"]: a for a in _alerts(PROJECT_ROOT / "runs" / REF_ID)}
    assert len(new) == 61 and set(new) == set(ref), "renamed copy does not give the same alert IDs"
    for k, a in ref.items():
        if isinstance(a.get("score"), (int, float)):
            assert abs(new[k]["score"] - a["score"]) <= 1e-9, k
    s1 = _json(runs / rid / "stage1_load.json")
    res = {x["control_id"]: x["result"] for x in s1["checks"]}
    assert res == {"LD-01": "PASS", "LD-02": "PASS", "LD-03": "PASS", "LD-04": "PASS", "LD-05": "PASS"}
    copies = [p for p in (runs / rid / "input").iterdir() if p.suffix == ".csv"]
    assert len(copies) == 1 and copies[0].read_bytes() == REF_BYTES, "input copy in the run differs"
    listed = c.get("/api/runs?dataset=imported").json()
    assert [x["run_id"] for x in listed] == [rid]
    # file names on imported runs (list + detail); other runs keep exactly their keys
    names = {"import_file_name": "my credit data (copy).csv", "import_saved_name": b["file_name"]}
    assert {k: listed[0][k] for k in names} == names and {k: d[k] for k in names} == names
    shutil.copytree(PROJECT_ROOT / "runs" / REF_ID, sc["runs"] / REF_ID)  # an official run for comparison
    other = next(x for x in c.get("/api/runs").json() if x["run_id"] == REF_ID)
    assert not set(names) & set(other) and not set(names) & set(c.get(f"/api/runs/{REF_ID}").json())
    # downstream: alerts list, verify intact, replay identical
    assert c.get(f"/api/runs/{rid}/alerts").json()["total"] == 61
    v = c.post(f"/api/runs/{rid}/verify", json={}).json()
    assert v["intact"] is True and v["changed"] == [] and v["missing"] == [], v
    rp = c.post(f"/api/runs/{rid}/replay", json={"run_by": "qa-imp"})
    assert rp.status_code == 202, rp.text
    deadline = time.monotonic() + POLL_S
    while True:
        jr = c.get(f"/api/jobs/{rp.json()['job_id']}").json()
        if jr["status"] != "RUNNING":
            break
        assert time.monotonic() < deadline
        time.sleep(0.3)
    assert jr["status"] == "COMPLETED", jr
    assert jr["result"]["identical"] is True and jr["result"]["alerts_compared"] == 61
    # practice: freeze and evaluate refused (409, nothing written)
    msg = f"Run {rid} is on the 'imported' dataset; the error register describes the 'test' dataset."
    st = c.get(f"/api/runs/{rid}/evaluation").json()["state"]
    assert st["can_freeze"] is False and st["can_evaluate"] is False and st["is_practice_dataset"] is False
    before = _snap(runs / rid)
    for ep in ("freeze", "evaluate"):
        rr = c.post(f"/api/runs/{rid}/{ep}", json={"by": "qa-imp"})
        assert rr.status_code == 409 and rr.json()["detail"] == msg, (ep, rr.text)
    assert _snap(runs / rid) == before and not (runs / rid / "frozen.json").exists()


def test_D060_edited_values_give_new_alerts(sc) -> None:
    c, runs = sc["c"], sc["runs"]
    ref_alerts = _alerts(PROJECT_ROOT / "runs" / REF_ID)
    flagged = {(a.get("series_id"), a.get("period")) for a in ref_alerts}
    target = ("DE.CREDIT", "2015-Q2")
    assert target not in flagged
    out = [REF_LINES[0]]
    changed = 0
    for line in REF_LINES[1:]:
        f = line.split(",")
        if (f[0], f[5]) == target:
            f[6] = str(round(float(f[6]) * 3, 3))
            changed += 1
        out.append(",".join(f))
    assert changed == 1
    r = _upload(c, "edited.csv", ("\n".join(out) + "\n").encode("utf-8"))
    assert r.status_code == 201, r.text
    j = _run(c, r.json()["import_id"])
    assert j["status"] == "COMPLETED", j
    new = _alerts(runs / j["run_id"])
    assert any((a.get("series_id"), a.get("period")) == target for a in new), "edited value raised no alert"
    assert {a["alert_id"] for a in new} - {a["alert_id"] for a in ref_alerts}, "no new alert ID"


# =========================================================================== 422 pre-checks
def _latin1_bytes() -> bytes:
    return (REF_LINES[0] + "\n" + "FR.CREDIT,FR,CREDIT,WS_TC,Crédit,2010-Q1,1.0\n").encode("latin-1")


CASES = [
    # (file name, bytes, field, message)
    ("data.txt", REF_BYTES, "file", "Only these file types can be imported: .csv, .zip."),
    ("data.xlsx", REF_BYTES, "file", "Only these file types can be imported: .csv, .zip."),
    ("data", REF_BYTES, "file", "Only these file types can be imported: .csv, .zip."),
    ("empty.csv", b"", "file", "The file is empty."),
    ("blank.csv", b"\n\n  \n", "file", "The file is empty."),
    ("header_only.csv", (REF_LINES[0] + "\n").encode(), "file", "The file has column names but no data rows."),
    ("latin1.csv", _latin1_bytes(), "file",
     "The file could not be read as UTF-8 text. Save it as CSV UTF-8 and try again."),
    ("nocol.csv", "\n".join(",".join(x for i, x in enumerate(l.split(",")) if i != 3) for l in REF_LINES[:5]).encode(),
     "columns", "Missing column(s): source_dataset. The file needs these columns: series_id, country, series, "
                "source_dataset, unit, period, value (see the template)."),
    ("../evil.csv", REF_BYTES, "file", NAME_REFUSED),
    ("..\\evil.csv", REF_BYTES, "file", NAME_REFUSED),
    ("sub/evil.csv", REF_BYTES, "file", NAME_REFUSED),
    ("C:evil.csv", REF_BYTES, "file", NAME_REFUSED),
    ("..csv", REF_BYTES, "file", NAME_REFUSED),
]


@pytest.mark.parametrize("name,data,field,msg", CASES, ids=[c[0] for c in CASES])
def test_D060_import_precheck_422(sc, name, data, field, msg) -> None:
    c = sc["c"]
    r = _upload(c, name, data)
    assert r.status_code == 422, r.text
    assert r.json() == {"detail": "The file cannot be imported.", "fields": [{"field": field, "message": msg}]}
    assert list(sc["imports"].iterdir()) == [], "a refused file was saved"


def test_D060_import_form_422_missing_name_and_file(sc) -> None:
    c = sc["c"]
    from api.main import app  # D-065: not signed in -> 401; uploaded_by is never asked (sign-in email)
    r = TestClient(app).post("/api/imports", data={"uploaded_by": "qa"}, files={"file": ("a.csv", REF_BYTES, "text/csv")})
    assert r.status_code == 401 and r.json() == {"detail": "Please sign in first: type your email address on the sign-in page."}
    r = c.post("/api/imports", data={"uploaded_by": "qa"})
    assert r.status_code == 422 and r.json()["fields"] == [{"field": "file", "message": "Please choose a file to import."}]
    r = c.post("/api/imports", data={})
    assert r.status_code == 422 and {f["field"] for f in r.json()["fields"]} == {"file"}
    assert list(sc["imports"].iterdir()) == []


def test_D060_bom_tolerated_and_saved_unchanged(sc) -> None:
    data = b"\xef\xbb\xbf" + REF_BYTES
    r = _upload(sc["c"], "bom.csv", data)
    assert r.status_code == 201, r.text
    assert r.json()["columns"] == REQUIRED
    assert (sc["imports"] / r.json()["file_name"]).read_bytes() == data
    assert r.json()["sha256"] == hashlib.sha256(data).hexdigest()


def test_D060_too_big_default_10MB_and_tiny_scratch_limit(sc, tmp_path) -> None:
    c = sc["c"]
    big = REF_BYTES + b"x" * (10 * 1024 * 1024 - len(REF_BYTES) + 1)
    r = _upload(c, "big.csv", big)
    assert r.status_code == 422 and r.json()["fields"] == [{"field": "file", "message": "The file is too big: the limit is 10 MB."}]
    doc = yaml.safe_load(IMPORT_SETTINGS.read_text(encoding="utf-8"))
    doc["import_settings"]["max_bytes"] = 1000
    tiny = tmp_path / "qa_import_settings_tiny.yaml"
    tiny.write_text(yaml.safe_dump(doc), encoding="utf-8")
    sc["mp"].setenv("AEGIS_IMPORT_SETTINGS", str(tiny))
    r = _upload(c, "small.csv", REF_BYTES)
    assert r.status_code == 422 and r.json()["fields"] == [{"field": "file", "message": "The file is too big: the limit is 1000 bytes."}]
    ok = "\n".join(REF_LINES[:5]).encode()
    assert len(ok) <= 1000
    assert _upload(c, "small.csv", ok).status_code == 201
    assert c.get("/api/datasets").json()[-1]["max_bytes"] == 1000
    assert len(list(sc["imports"].glob("*.csv"))) == 1


# =========================================================================== never overwritten
def test_D060_two_uploads_same_name_never_overwrite(sc) -> None:
    c, imports = sc["c"], sc["imports"]
    tz = _tz()
    now = datetime.now(tz)
    planted = {}
    for d in range(-1, 6):  # occupy the names of the next seconds: the API must pick another name
        name = f"same_{(now + timedelta(seconds=d)):%Y%m%d-%H%M%S}.csv"
        (imports / name).write_bytes(b"planted " + name.encode())
        planted[name] = (imports / name).read_bytes()
    a = "\n".join(REF_LINES[:10]).encode()
    b = "\n".join(REF_LINES[:20]).encode()
    ra, rb = _upload(c, "same.csv", a), _upload(c, "same.csv", b)
    assert ra.status_code == rb.status_code == 201, (ra.text, rb.text)
    fa, fb = ra.json()["file_name"], rb.json()["file_name"]
    assert fa != fb and fa not in planted and fb not in planted
    assert (imports / fa).read_bytes() == a and (imports / fb).read_bytes() == b
    for name, content in planted.items():
        assert (imports / name).read_bytes() == content, f"{name} was overwritten"
    # same second, module level: exclusive create gives -2
    from api import imports_view

    s = imports_view.load_import_settings()
    fixed = datetime(2030, 1, 2, 3, 4, 5, tzinfo=tz)
    one = imports_view.save_import("twice.csv", a, "qa", None, fixed, s)
    two = imports_view.save_import("twice.csv", b, "qa", None, fixed, s)
    assert one["import_id"] == "twice_20300102-030405" and two["import_id"] == "twice_20300102-030405-2"
    assert (imports / one["file_name"]).read_bytes() == a and (imports / two["file_name"]).read_bytes() == b
    ids = [x["import_id"] for x in c.get("/api/imports").json()]
    assert ids[:2] == [two["import_id"], one["import_id"]], "not newest first"
    assert ra.json()["import_id"] in ids and rb.json()["import_id"] in ids


# =========================================================================== runs on imported data
def test_D060_start_run_imported_422(sc) -> None:
    c = sc["c"]
    for body, msg in (({"dataset": "imported", "run_by": "qa"}, "Please choose or import the file to check."),
                      ({"dataset": "imported", "run_by": "qa", "import_id": "nope_20261215-101010"},
                       "No imported file with the ID nope_20261215-101010."),
                      ({"dataset": "imported", "run_by": "qa", "import_id": "../../data/reference/reference_v1"},
                       "No imported file with the ID ../../data/reference/reference_v1.")):
        r = c.post("/api/runs", json=body)
        assert r.status_code == 422, r.text
        assert {"field": "import_id", "message": msg} in r.json()["fields"], r.json()
    assert list(sc["runs"].iterdir()) == []


def _unknown_country_bytes(copies: int) -> bytes:
    """Reference + FR rows copied as unknown countries XA, XB, ... (one country = 198 rows)."""
    fr = [l for l in REF_LINES[1:] if l.split(",")[1] == "FR"]
    extra = []
    for k in range(copies):
        cc = "X" + chr(ord("A") + k)
        extra += [l.replace("FR.", f"{cc}.", 1).replace(",FR,", f",{cc},", 1) for l in fr]
    return ("\n".join(REF_LINES + extra) + "\n").encode("utf-8")


def test_D060_unknown_country_ld04_dq01_warnings_run_completes(sc) -> None:
    c, runs = sc["c"], sc["runs"]
    r = _upload(c, "unknown_country.csv", _unknown_country_bytes(1))
    assert r.status_code == 201 and "XA" in r.json()["countries"] and r.json()["rows"] == 1386
    j = _run(c, r.json()["import_id"])
    assert j["status"] == "COMPLETED", j
    rd = runs / j["run_id"]
    ld = {x["control_id"]: x for x in _json(rd / "stage1_load.json")["checks"]}
    assert ld["LD-04"]["result"] == "WARN"
    assert ld["LD-04"]["detail"] == "1386 rows received, 1188 expected; difference 16.67% (tolerance 2%)."
    dq = {x["control_id"]: x for x in _json(rd / "stage2_quality.json")["checks"]}
    assert dq["DQ-01"]["result"] == "WARN"
    assert "198 row(s) outside the countries, series or periods of the profile were set aside." in dq["DQ-01"]["detail"]
    d = c.get(f"/api/runs/{j['run_id']}").json()
    assert d["counts"]["rows_loaded"] == 1386 and d["counts"]["rows_excluded"] == 198
    st = {s["key"]: s for s in d["stages"]}
    assert st["load"]["warnings"] == 1 and st["quality"]["warnings"] == 1
    # the aegis texts are reachable through the files endpoint
    f = c.get(f"/api/runs/{j['run_id']}/files/stage1_load.json").json()
    assert any(x["control_id"] == "LD-04" and x["result"] == "WARN" for x in f["checks"])


def test_D060_D18_warning_messages_shown_in_run_steps(sc) -> None:
    """D-18: every step carries its warning texts verbatim (run detail and job), plus input.warnings."""
    c = sc["c"]
    r = _upload(c, "unknown_country.csv", _unknown_country_bytes(1))
    j = _run(c, r.json()["import_id"])
    ld04 = "LD-04 Row count: 1386 rows received, 1188 expected; difference 16.67% (tolerance 2%)."
    log = [json.loads(x) for x in (sc["runs"] / j["run_id"] / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]
    want = {k: [{"control_id": x.get("control_id"), "message": x.get("message")} for x in log
                if x.get("stage") == k and x.get("event") == "warning"] for k in ("load", "quality")}
    assert want["load"] == [{"control_id": "LD-04", "message": ld04}]
    assert [w["control_id"] for w in want["quality"]] == ["DQ-01"]
    assert "198 row(s) outside the countries, series or periods of the profile were set aside." in want["quality"][0]["message"]
    d = c.get(f"/api/runs/{j['run_id']}").json()
    for stages in (d["stages"], j["stages"]):
        st = {s["key"]: s for s in stages}
        assert st["load"]["warning_messages"] == want["load"] and st["load"]["warnings"] == 1
        assert st["quality"]["warning_messages"] == want["quality"] and st["quality"]["warnings"] == 1
        for k in ("detect", "explain", "review", "evidence"):
            assert st[k]["warning_messages"] == [] and st[k]["warnings"] == 0, k
    assert d["input"]["warnings"] == [w["message"] for w in want["load"] + want["quality"]]


def test_D060_LoadNote_short_file_5_rows(sc) -> None:
    """Data behind the designer's rows note (LoadNote): a 5-row file -> 5 of 1,188 and the LD-04 text."""
    c, runs = sc["c"], sc["runs"]
    r = _upload(c, "five_rows.csv", ("\n".join(REF_LINES[:6]) + "\n").encode("utf-8"))
    assert r.status_code == 201 and r.json()["rows"] == 5
    j = _run(c, r.json()["import_id"])
    rid = j["run_id"]
    d = c.get(f"/api/runs/{rid}").json()
    inp = d["input"]
    assert inp["row_count"] == 5 and inp["expected_rows"] == 1188
    s1 = {x["control_id"]: x for x in _json(runs / rid / "stage1_load.json")["checks"]}
    assert s1["LD-04"]["result"] == "WARN"
    assert s1["LD-04"]["detail"].startswith("5 rows received, 1188 expected; difference 99.58% (tolerance 2%)")
    lc = {x["control_id"]: x for x in inp["load_checks"]}
    assert set(lc) == {"LD-01", "LD-02", "LD-03", "LD-04", "LD-05"}
    for k, x in s1.items():
        assert (lc[k]["result"], lc[k]["detail"], lc[k]["name"]) == (x["result"], x["detail"], x["name"]), k
    ld04 = f"LD-04 Row count: {s1['LD-04']['detail']}"
    assert ld04 in inp["warnings"]
    load = next(s for s in d["stages"] if s["key"] == "load")
    assert {"control_id": "LD-04", "message": ld04} in load["warning_messages"]
    # whatever the outcome of the later steps, it is aegis' own (status + verbatim failure message)
    assert d["status"] in ("COMPLETED", "FAILED_QUALITY", "FAILED_DETECT"), d["status"]
    if d["status"] != "COMPLETED":
        fails = [json.loads(x) for x in (runs / rid / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]
        assert d["failure_message"] == next(x["message"] for x in fails if x.get("event") == "failure")


def test_D060_example_file_download_public_reference_only(sc) -> None:
    c = sc["c"]
    ds = {d["key"]: d for d in c.get("/api/datasets").json()}
    assert ds["reference"]["download_path"] == "/api/datasets/reference/file.csv"
    assert ds["test"]["download_path"] is None and ds["imported"]["download_path"] is None
    r = c.get("/api/datasets/reference/file.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.content == REF_BYTES and "reference_v1.csv" in r.headers["content-disposition"]
    for key in ("test", "imported", "nope", "raw", "sealed"):  # the practice file has hidden mistakes
        rr = c.get(f"/api/datasets/{key}/file.csv")
        assert rr.status_code == 404 and rr.json() == {"detail": "This data file cannot be downloaded."}, key
    for key in ("..", "..%2Fsealed", "%2e%2e", "..%5Craw"):  # path tricks: 404, never a file
        rr = c.get(f"/api/datasets/{key}/file.csv")
        assert rr.status_code == 404 and "detail" in rr.json(), (key, rr.status_code)


def test_D060_too_many_unknown_rows_failed_quality_message(sc) -> None:
    c, runs = sc["c"], sc["runs"]
    r = _upload(c, "many_unknown.csv", _unknown_country_bytes(2))  # 396 of 1584 = 25% set aside
    assert r.status_code == 201
    j = _run(c, r.json()["import_id"])
    rid = j["run_id"]
    d = c.get(f"/api/runs/{rid}").json()
    assert d["status"] == "FAILED_QUALITY", d["status"]
    assert d["failure_message"] and "20" in d["failure_message"], d["failure_message"]
    log_fail = [x for x in (json.loads(l) for l in (runs / rid / "execution_log.jsonl").read_text(encoding="utf-8").splitlines())
                if x.get("event") == "failure"]
    assert d["failure_message"] == log_fail[0]["message"], "failure message not verbatim"
    st = {s["key"]: s["status"] for s in d["stages"]}
    assert st["quality"] == "failed" and st["detect"] == "not_run"


# =========================================================================== storage rules
def test_D060_imported_user_files_are_git_ignored() -> None:
    def ignored(rel: str) -> bool:
        return subprocess.run(["git", "-C", str(PROJECT_ROOT), "check-ignore", "-q", rel]).returncode == 0

    if shutil.which("git") is None:
        pytest.skip("git not available")
    assert ignored("data/imported/my_file_20261215-101010.csv")
    assert ignored("data/imported/my_file_20261215-101010.meta.json")
    assert not ignored("data/imported/README.md")
    tracked = subprocess.run(["git", "-C", str(PROJECT_ROOT), "ls-files", "data/imported"],
                             capture_output=True, text=True).stdout.split()
    assert tracked == ["data/imported/README.md"]


def test_D060_import_folder_refuses_protected_data_folders(monkeypatch, tmp_path) -> None:
    from aegis.config import ConfigError
    from api import imports_view

    s = imports_view.load_import_settings()
    for bad in ("data/raw/x", "data/sealed", str(tmp_path / "data" / "sealed" / "y")):
        monkeypatch.setenv("AEGIS_IMPORTS_DIR", bad)
        with pytest.raises(ConfigError):
            imports_view.imports_dir(s)
    monkeypatch.delenv("AEGIS_IMPORTS_DIR")
    assert imports_view.imports_dir(s) == (PROJECT_ROOT / "data" / "imported")
