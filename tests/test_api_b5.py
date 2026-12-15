"""Web API tests – batch B5 "Proof folder" (docs/API.md §6; owner: qa-tester).

FR-UI-06 / FR-EVD-01..12 (evidence view = what aegis wrote), EV-01/EV-02 (completion, blockers),
EV-03 (verify: intact on the official runs, detects a changed and a missing file on a tampered copy,
writes nothing), EV-04 (replay job: identical alert IDs 61/61, score difference <= 1e-9, writes only
the replay run + replay_<id>.json), file serving (path traversal refused), zip built in memory.

SAFETY: tmp copies of the official runs only (AEGIS_RUNS_DIR); the real runs/ folder is checked
unchanged. data/sealed is never read; freeze/evaluate are never called.
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import time
import zipfile
from pathlib import Path

import pytest

from conftest import PROJECT_ROOT, sign_in

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261214-152919-reference-539c"
TEST_ID = "RUN-20261214-152922-test-592b"
OFFICIAL = [REF_ID, TEST_ID]
COMPONENTS = 10
POLL_TIMEOUT_S = 180

pytestmark = pytest.mark.skipif(not all((RUNS / r).is_dir() for r in OFFICIAL),
                                reason="official runs not present")


def _snapshot(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


def _json(path: Path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


@pytest.fixture(scope="module")
def real_before():
    return {rid: _snapshot(RUNS / rid) for rid in OFFICIAL}


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    runs = tmp_path_factory.mktemp("qa_b5_shared") / "runs"
    runs.mkdir()
    for rid in OFFICIAL:
        shutil.copytree(RUNS / rid, runs / rid)
    return runs


def _client(runs: Path, monkeypatch):
    monkeypatch.delenv("AEGIS_APP_SETTINGS", raising=False)
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    from api.main import app

    return sign_in(TestClient(app, raise_server_exceptions=False))


@pytest.fixture
def client(shared, monkeypatch, real_before):
    with _client(shared, monkeypatch) as c:
        yield c
    for rid in OFFICIAL:
        assert _snapshot(RUNS / rid) == real_before[rid], f"real runs/{rid} changed"


@pytest.fixture
def own(tmp_path, monkeypatch, real_before):
    runs = tmp_path / "qa_b5_own"
    runs.mkdir()
    for rid in OFFICIAL:
        shutil.copytree(RUNS / rid, runs / rid)
    with _client(runs, monkeypatch) as c:
        yield runs, c
    for rid in OFFICIAL:
        assert _snapshot(RUNS / rid) == real_before[rid], f"real runs/{rid} changed"


# --------------------------------------------------------------------------- evidence view
@pytest.mark.parametrize("run_id", OFFICIAL)
def test_FR_UI_06_evidence_view_equals_completeness_file(client, run_id) -> None:
    r = client.get(f"/api/runs/{run_id}/evidence")
    assert r.status_code == 200, r.text
    b = r.json()
    comp = _json(RUNS / run_id / "evidence_v1" / "completeness.json")
    man = _json(RUNS / run_id / "evidence_v1" / "manifest.json")
    assert b["run_id"] == run_id and b["version"] == 1 and b["versions"] == [1] and b["latest_version"] == 1
    assert b["status"] == comp["status"] == "COMPLETE"
    assert b["completion_pct"] == comp["pct"] and b["completion_pct"] >= 95
    assert b["threshold"] == comp["threshold_pct"] == 95
    assert (b["numerator"], b["denominator"], b["missing_count"]) == \
        (comp["numerator"], comp["denominator"], comp["missing_count"])
    assert b["blockers"] == comp["blockers"] == [] and b["missing"] == []
    assert b["status_reason"] == comp["status_reason"]
    assert set(b["controls"]) >= {"EV-01", "EV-02", "EV-03", "EV-04"}
    for cid, cval in comp["controls"].items():
        assert b["controls"][cid]["result"] == cval["result"] and b["controls"][cid]["detail"] == cval["detail"]
    assert len(b["items"]) == COMPONENTS
    assert [i["id"] for i in b["items"]][0] == "run_identity"
    for it in b["items"]:
        s = comp["sections"][it["id"]]
        assert (it["numerator"], it["denominator"], it["missing"]) == (s["numerator"], s["denominator"], s["missing"])
        assert it["present"] == (s["missing"] == 0)
    review = next(i for i in b["items"] if i["id"] == "review")
    assert review["applicable"] is False  # every alert is still New
    assert b["manifest"]["file_count"] == man["file_count"] == len(b["manifest"]["files"])
    assert {f["path"]: f["sha256"] for f in b["manifest"]["files"]} == {f["path"]: f["sha256"] for f in man["files"]}
    assert b["report_path"] == "evidence_v1/report.html"
    assert sorted(b["folder_files"]) == sorted(f"evidence_v1/{p.name}" for p in (RUNS / run_id / "evidence_v1").iterdir())
    assert "C:\\" not in r.text and str(PROJECT_ROOT) not in r.text, "a local folder path is sent"


def test_FR_UI_06_evidence_unknown_version_and_run_404(client) -> None:
    for url in (f"/api/runs/{REF_ID}/evidence?version=9", "/api/runs/RUN-19990101-000000-test-0000/evidence",
                f"/api/runs/{REF_ID}/evidence/9/download"):
        r = client.get(url)
        assert r.status_code == 404 and isinstance(r.json()["detail"], str), url
    r = client.get(f"/api/runs/{REF_ID}/evidence?version=abc")
    assert r.status_code == 422 and "Traceback" not in r.text


# --------------------------------------------------------------------------- verify (EV-03)
@pytest.mark.parametrize("run_id", OFFICIAL)
def test_EV_03_verify_intact_on_official_runs_and_read_only(client, shared, run_id) -> None:
    before = _snapshot(shared / run_id)
    for body in (None, {}, {"version": 1}):
        r = client.post(f"/api/runs/{run_id}/verify", json=body) if body is not None else \
            client.post(f"/api/runs/{run_id}/verify")
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["intact"] is True and b["version"] == 1
        assert b["checked"] == b["ok"] == _json(RUNS / run_id / "evidence_v1" / "manifest.json")["file_count"]
        assert b["changed"] == [] and b["missing"] == []
        assert b["manifest_path"] == "evidence_v1/manifest.json"
        assert "Integrity confirmed" in b["message"]
        assert "C:\\" not in r.text and str(PROJECT_ROOT) not in r.text, "a local folder path is sent"
    assert _snapshot(shared / run_id) == before, "verify wrote into the run folder"
    assert client.post(f"/api/runs/{run_id}/verify", json={"version": 5}).status_code == 404


def test_EV_03_verify_detects_changed_and_missing_file(own) -> None:
    runs, c = own
    run_dir = runs / REF_ID
    p = run_dir / "stage4_alerts.csv"
    p.write_bytes(p.read_bytes().replace(b"High", b"Low", 1))
    r = c.post(f"/api/runs/{REF_ID}/verify").json()
    assert r["intact"] is False and r["changed"] == ["stage4_alerts.csv"] and r["missing"] == []
    assert "Integrity problem" in r["message"]
    assert any(f["path"] == "stage4_alerts.csv" and f["result"] == "CHANGED" for f in r["files"])
    (run_dir / "stage2_clean.csv").unlink()
    r = c.post(f"/api/runs/{REF_ID}/verify").json()
    assert r["intact"] is False and r["missing"] == ["stage2_clean.csv"]
    # the other run is not affected
    assert c.post(f"/api/runs/{TEST_ID}/verify").json()["intact"] is True


# --------------------------------------------------------------------------- replay (EV-04)
def _poll(c, job_id: str) -> dict:
    deadline = time.monotonic() + POLL_TIMEOUT_S
    while time.monotonic() < deadline:
        r = c.get(f"/api/jobs/{job_id}")
        assert r.status_code == 200, r.text
        j = r.json()
        if j["status"] != "RUNNING":
            return j
        time.sleep(0.3)
    raise AssertionError("replay job did not finish")


def test_EV_04_replay_job_identical_and_writes_only_replay_files(own) -> None:
    runs, c = own
    orig = runs / REF_ID
    before_orig = _snapshot(orig)
    before_test = _snapshot(runs / TEST_ID)
    before_names = {p.name for p in runs.iterdir()}
    from api.main import app  # D-065: not signed in -> 401, nothing started (run_by is never asked)
    assert TestClient(app).post(f"/api/runs/{REF_ID}/replay", json={"run_by": "qa-b5"}).status_code == 401
    r = c.post(f"/api/runs/{REF_ID}/replay", json={"run_by": "qa-b5"})
    assert r.status_code == 202, r.text
    b = r.json()
    assert b["kind"] == "replay" and b["replay_of"] == REF_ID and b["status"] == "RUNNING"
    busy = c.post(f"/api/runs/{REF_ID}/replay", json={"run_by": "qa-b5"})
    assert busy.status_code in (409, 202)
    j = _poll(c, b["job_id"])
    assert j["status"] == "COMPLETED", j
    res = j["result"]
    assert res["identical"] is True and res["ids_identical"] is True
    assert res["alerts_compared"] == res["alerts_original"] == res["alerts_replay"] == 61
    assert res["max_score_diff"] <= 1e-9 and res["tolerance"] == 1e-9
    assert res["only_in_original"] == [] and res["only_in_replay"] == [] and res["scores_over_tolerance"] == []
    assert res["original_run_id"] == REF_ID and j["run_id"] == res["replay_run_id"]
    new_id = res["replay_run_id"]
    if busy.status_code == 202:  # a second job was accepted after the first one ended: wait for it
        _poll(c, busy.json()["job_id"])
    new = {p.name for p in runs.iterdir()} - before_names
    assert new_id in new and all(n.startswith("RUN-") for n in new)
    assert _json(runs / new_id / "run.json")["replay_of"] == REF_ID
    # original folder: only replay_<id>.json added, nothing else changed
    after = _snapshot(orig)
    added = set(after) - set(before_orig)
    assert f"replay_{new_id}.json" in added and all(a.startswith("replay_RUN-") for a in added)
    assert {k: after[k] for k in before_orig} == before_orig, "replay changed existing files of the original"
    assert (runs / new_id / f"replay_{new_id}.json").is_file()
    assert _snapshot(runs / TEST_ID) == before_test
    # the original still verifies intact; the replay run has its own complete evidence v1
    assert c.post(f"/api/runs/{REF_ID}/verify").json()["intact"] is True
    ev = c.get(f"/api/runs/{new_id}/evidence").json()
    assert ev["status"] == "COMPLETE"
    # alert IDs identical, checked from the files themselves
    ids_o = [a["alert_id"] for a in _json(orig / "stage4_alerts.json")["alerts"]]
    ids_r = [a["alert_id"] for a in _json(runs / new_id / "stage4_alerts.json")["alerts"]]
    assert ids_o == ids_r


def test_EV_04_replay_unknown_run_404(client) -> None:
    r = client.post("/api/runs/RUN-19990101-000000-test-0000/replay", json={"run_by": "qa"})
    assert r.status_code == 404


# --------------------------------------------------------------------------- files
def test_FR_UI_06_files_report_inline_and_csv_download(client) -> None:
    r = client.get(f"/api/runs/{REF_ID}/files/evidence_v1/report.html")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert r.headers["content-disposition"] == "inline"
    assert r.content == (RUNS / REF_ID / "evidence_v1" / "report.html").read_bytes()
    r = client.get(f"/api/runs/{REF_ID}/files/stage4_alerts.csv")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert r.content == (RUNS / REF_ID / "stage4_alerts.csv").read_bytes()


@pytest.mark.parametrize("path", [
    "../RUN-20261214-152922-test-592b/run.json",
    "..%2FRUN-20261214-152922-test-592b%2Frun.json",
    "%2e%2e/%2e%2e/README.md",
    "evidence_v1/../../RUN-20261214-152922-test-592b/run.json",
    "..\\RUN-20261214-152922-test-592b\\run.json",
    "evidence_v1%5C..%5C..%5Crun.json",
    "C:/Windows/win.ini",
    "C:%5CWindows%5Cwin.ini",
    "/etc/passwd",
    "%2Fetc%2Fpasswd",
    "evidence_v1",
    "evidence_v1/",
    "no_such_file.txt",
    "evidence_v1/nothing.json",
    "",
])
def test_FR_UI_06_files_outside_or_missing_refused(client, path) -> None:
    r = client.get(f"/api/runs/{REF_ID}/files/{path}")
    assert r.status_code == 404, (path, r.status_code)
    assert r.headers["content-type"].startswith("application/json")
    assert "win.ini" not in r.text.lower() or "detail" in r.json()
    assert b"[fonts]" not in r.content and b"run_id" not in r.content


# --------------------------------------------------------------------------- zip
@pytest.mark.parametrize("include", [None, "manifest"])
def test_FR_UI_06_zip_in_memory_matches_files(client, shared, include) -> None:
    before = _snapshot(shared)
    url = f"/api/runs/{REF_ID}/evidence/1/download" + ("?include=manifest" if include else "")
    r = client.get(url)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    name = f"{REF_ID}_evidence_v1{'_full' if include else ''}.zip"
    assert f'filename="{name}"' in r.headers["content-disposition"]
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    assert zf.testzip() is None
    prefix = f"{REF_ID}_evidence_v1/"
    names = zf.namelist()
    assert all(n.startswith(prefix) for n in names)
    rel = {n[len(prefix):] for n in names}
    ev_files = {f"evidence_v1/{p.name}" for p in (RUNS / REF_ID / "evidence_v1").iterdir()}
    assert ev_files <= rel
    if include:
        man = _json(RUNS / REF_ID / "evidence_v1" / "manifest.json")
        assert {f["path"] for f in man["files"]} <= rel
        assert "input" in {x.split("/")[0] for x in rel}
    else:
        assert rel == ev_files
    for n in names:
        assert zf.read(n) == (RUNS / REF_ID / n[len(prefix):]).read_bytes(), n
    assert _snapshot(shared) == before, "the zip download wrote into the runs folder"


def test_NFR_06_B5_GETs_write_nothing(client, shared) -> None:
    before = _snapshot(shared)
    for rid in OFFICIAL:
        client.get(f"/api/runs/{rid}/evidence")
        client.get(f"/api/runs/{rid}/evidence?version=1")
        client.get(f"/api/runs/{rid}/files/evidence_v1/report.html")
        client.get(f"/api/runs/{rid}/files/../x")
        client.get(f"/api/runs/{rid}/evidence/1/download?include=manifest")
        client.post(f"/api/runs/{rid}/verify")
        client.get(f"/api/runs/{rid}/reviews")
        client.get(f"/api/review-rules?run_id={rid}")
    assert _snapshot(shared) == before


@pytest.mark.parametrize("raw", [
    "../RUN-20261214-152922-test-592b/run.json", "..\\RUN-20261214-152922-test-592b\\run.json",
    "evidence_v1/../../RUN-20261214-152922-test-592b/run.json", "evidence_v1\\..\\..\\README.md",
    "C:/Windows/win.ini", "C:\\Windows\\win.ini", "/etc/passwd", "\\\\server\\share\\x.txt",
    "evidence_v1", ".", "", "run.json\x00.html", "evidence_v1/missing.json",
])
def test_FR_UI_06_safe_file_refuses_raw_paths(shared, raw) -> None:
    """The same check without the HTTP client (which may normalise '../' before sending)."""
    from api.evidence_view import safe_file

    assert safe_file(shared / REF_ID, raw) is None, raw


def test_FR_UI_06_safe_file_accepts_inside_paths(shared) -> None:
    from api.evidence_view import safe_file

    run_dir = shared / REF_ID
    for rel in ("run.json", "evidence_v1/report.html", "evidence_v1\\manifest.json", "evidence_v1/../run.json"):
        p = safe_file(run_dir, rel)
        assert p is not None and p.is_file() and p.resolve().is_relative_to(run_dir.resolve()), rel
