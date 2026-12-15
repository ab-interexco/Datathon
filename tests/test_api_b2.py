"""Web API tests – batch B2: start a check with live progress (docs/API.md §3; owner: qa-tester).

FR-UI-01 (start a check, 6 steps live), FR-LOAD-04 (failed load stops the run), FR-EVD-12 (evidence
for failed runs), NFR-02 (the API calls the same runner as the CLI: same alert IDs as the official
test run), NFR-07 (local folder path never sent).

SAFETY: every run goes to a scratch runs folder (AEGIS_APP_SETTINGS + AEGIS_RUNS_DIR -> tmp); the
real runs/ folder is checked unchanged. Freeze/evaluate are never called; data/sealed is never read.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from conftest import PROJECT_ROOT, QA_EMAIL, make_app_settings, reference_rows, write_dataset, sign_in

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

REAL_RUNS = PROJECT_ROOT / "runs"
OFFICIAL_TEST = REAL_RUNS / "RUN-20261214-152922-test-592b"
STAGES = ["load", "quality", "detect", "explain", "review", "evidence"]
STAGE_ROW_KEYS = {"key", "status", "started_at", "ended_at", "duration_s", "rows_in", "rows_out",
                  "warnings", "message"}
JOB_KEYS = {"job_id", "kind", "status", "dataset", "run_by", "run_id", "created_at", "ended_at",
            "stages", "result", "message"}
RESULT_KEYS = {"run_id", "status", "rows_loaded", "checks_passed", "checks_warned", "checks_failed",
               "alerts_total", "alerts_by_severity", "evidence_version", "completion_pct",
               "evidence_status", "message"}
POLL_TIMEOUT_S = 180


# --------------------------------------------------------------------------- fixtures
def _real_runs_names() -> set[str]:
    """Run folders of the real runs/ that this test could have written: the official runs and any
    run started by QA (run_by 'qa…'). Runs of users working on the live app meanwhile are ignored."""
    import json

    out = set()
    for p in (REAL_RUNS.iterdir() if REAL_RUNS.is_dir() else []):
        if p.name in ("RUN-20261214-152919-reference-539c", "RUN-20261214-152922-test-592b",
                      "RUN-20261214-152928-reference-7c3d"):
            out.add(p.name)
            continue
        try:
            by = str(json.loads((p / "run.json").read_text(encoding="utf-8")).get("run_by") or "")
        except (OSError, ValueError):
            by = ""
        if not by or by.lower().startswith(("qa", "governance-non-regression")):
            out.add(p.name)
    return out


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    """App settings with a scratch runs folder + an extra dataset 'badhash' (LD-03 will fail)."""
    hdr, rows = reference_rows()
    csv_p, meta_p = write_dataset(tmp_path / "data", "badhash", hdr, rows,
                                  meta_updates={"sha256": "0" * 64})
    app = make_app_settings(tmp_path / "iso", {"badhash": (csv_p, meta_p)})
    monkeypatch.setenv("AEGIS_APP_SETTINGS", str(app.source_path))
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(app.runs_path))
    Path(app.runs_path).mkdir(parents=True, exist_ok=True)
    return app


@pytest.fixture
def client(scratch):
    from api import jobs
    from api.main import app

    before = _real_runs_names()
    with TestClient(app, raise_server_exceptions=False) as c:
        yield sign_in(c)
    # never leave a job running for the next test
    deadline = time.monotonic() + POLL_TIMEOUT_S
    while jobs.registry.running() is not None and time.monotonic() < deadline:
        time.sleep(0.2)
    assert _real_runs_names() == before, "the real runs/ folder was changed"


def _poll(client, job_id: str, seen: list | None = None) -> dict:
    deadline = time.monotonic() + POLL_TIMEOUT_S
    while True:
        r = client.get(f"/api/jobs/{job_id}")
        assert r.status_code == 200, r.text
        body = r.json()
        assert set(body) == JOB_KEYS, sorted(set(body) ^ JOB_KEYS)
        assert [s["key"] for s in body["stages"]] == STAGES
        for s in body["stages"]:
            # D-18 adds warning_messages (the step's warning texts) to the documented keys
            assert STAGE_ROW_KEYS <= set(s) <= STAGE_ROW_KEYS | {"warning_messages"}, sorted(set(s) ^ STAGE_ROW_KEYS)
        if seen is not None:
            seen.append(body)
        if body["status"] != "RUNNING":
            return body
        assert time.monotonic() < deadline, "job did not finish in time"
        time.sleep(0.05)


def _start(client, **body) -> dict:
    r = client.post("/api/runs", json=body)
    assert r.status_code == 202, r.text
    out = r.json()
    assert set(out) == {"job_id", "run_id", "status"} and out["status"] == "RUNNING"
    assert out["job_id"].startswith("JOB-")
    assert r.headers.get("cache-control") == "no-store"
    return out


def _alert_ids(run_dir: Path) -> list[str]:
    with open(run_dir / "stage4_alerts.json", encoding="utf-8") as fh:
        return [a["alert_id"] for a in json.load(fh)["alerts"]]


# --------------------------------------------------------------------------- 422 / 409 / 404
@pytest.mark.parametrize("body,fields", [
    ({}, {"dataset"}),  # D-065: run_by is no longer asked (the signed-in email is used)
    ({"dataset": "nope", "run_by": "   "}, {"dataset"}),
    ({"dataset": "nope", "run_by": "qa"}, {"dataset"}),
    ({"dataset": "../data/sealed", "run_by": "qa"}, {"dataset"}),
    ({"dataset": "test", "run_by": "qa", "profile_version": "9.9"}, {"profile_version"}),
])
def test_FR_UI_01_start_check_refuses_invalid_input_422(client, scratch, body, fields) -> None:
    r = client.post("/api/runs", json=body)
    assert r.status_code == 422, r.text
    out = r.json()
    assert out["detail"] == "Some values are missing or not valid."
    got = {f["field"] for f in out["fields"]}
    assert got == fields, out
    assert all(isinstance(f["message"], str) and f["message"] for f in out["fields"])
    assert "Traceback" not in r.text
    assert list(Path(scratch.runs_path).iterdir()) == [], "a refused start created a run folder"


def test_FR_UI_01_start_check_documented_messages(client) -> None:
    out = client.post("/api/runs", json={}).json()
    msgs = {f["field"]: f["message"] for f in out["fields"]}
    assert "run_by" not in msgs  # D-065
    assert msgs["dataset"].startswith("Please choose the data to check:")
    assert "reference" in msgs["dataset"] and "test" in msgs["dataset"]
    out = client.post("/api/runs", json={"dataset": "test", "run_by": "qa", "profile_version": "9.9"}).json()
    assert out["fields"][0]["message"] == "There is no valid settings version 9.9."


@pytest.mark.parametrize("raw", [b"{not json", b"", b"[1,2]", b'{"dataset": 5, "run_by": []}'])
def test_FR_UI_01_start_check_bad_body_is_422_plain(client, scratch, raw) -> None:
    r = client.post("/api/runs", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422, (raw, r.status_code, r.text)
    out = r.json()
    assert isinstance(out["detail"], str) and isinstance(out.get("fields"), list)
    assert "Traceback" not in r.text and "pydantic" not in r.text.lower()
    if raw == b"{not json":
        assert out["fields"] == [{"field": None, "message": "The request is not valid JSON."}]
    assert list(Path(scratch.runs_path).iterdir()) == []


def test_API_unknown_job_is_404_plain(client) -> None:
    r = client.get("/api/jobs/JOB-000000000000")
    assert r.status_code == 404
    assert isinstance(r.json()["detail"], str) and "Traceback" not in r.text


# --------------------------------------------------------------------------- happy path
def test_FR_UI_01_NFR_02_start_test_check_polls_to_completed_same_alert_ids(client, scratch) -> None:
    started = _start(client, dataset="test", run_by="qa-b2")
    # one check at a time: a second start while the first runs is refused with 409
    r2 = client.post("/api/runs", json={"dataset": "reference", "run_by": "qa-b2"})
    if r2.status_code != 409:  # the first run may already have ended on a very fast PC
        assert r2.status_code == 202, r2.text
        _poll(client, r2.json()["job_id"])
    else:
        assert r2.json() == {"detail": "A check is already running. Please wait until it has finished."}

    seen: list[dict] = []
    final = _poll(client, started["job_id"], seen)
    assert final["status"] == "COMPLETED", final["message"]
    assert final["kind"] == "run" and final["dataset"] == "test" and final["run_by"] == QA_EMAIL  # D-065: client run_by ignored
    assert final["ended_at"] and final["run_id"]

    # live steps: while RUNNING, at most one of the 5 machine steps is running, none failed
    for body in seen:
        if body["status"] == "RUNNING":
            st = {s["key"]: s["status"] for s in body["stages"]}
            running = [k for k in STAGES if k != "review" and st[k] == "running"]
            assert len(running) <= 1, st
            assert "failed" not in st.values(), st
    st = {s["key"]: s["status"] for s in final["stages"]}
    assert st == {"load": "done", "quality": "done", "detect": "done", "explain": "done",
                  "review": "waiting", "evidence": "done"}, st

    # result = RunResult without the local folder
    res = final["result"]
    assert set(res) == RESULT_KEYS, sorted(set(res) ^ RESULT_KEYS)
    assert res["run_id"] == final["run_id"] and res["status"] == "COMPLETED"
    assert res["alerts_total"] == 82 and res["evidence_status"] == "COMPLETE"
    assert res["completion_pct"] == pytest.approx(100.0)
    text = json.dumps(final)
    assert str(scratch.runs_path) not in text and Path(scratch.runs_path).as_posix() not in text

    # the run is in the scratch folder, with the same 82 alert IDs as the official test run
    run_dir = Path(scratch.runs_path) / final["run_id"]
    assert run_dir.is_dir()
    if OFFICIAL_TEST.is_dir():
        assert _alert_ids(run_dir) == _alert_ids(OFFICIAL_TEST)
    else:
        assert len(_alert_ids(run_dir)) == 82

    # the new run is visible through the B1 endpoints, newest first
    rows = client.get("/api/runs").json()
    assert rows[0]["run_id"] == final["run_id"]
    detail = client.get(f"/api/runs/{final['run_id']}").json()
    assert detail["counts"]["alerts_total"] == 82 and detail["evidence"]["status"] == "COMPLETE"
    assert detail["frozen"] is False and detail["evaluated"] is False

    jobs_list = client.get("/api/jobs").json()
    assert started["job_id"] in [j["job_id"] for j in jobs_list]
    created = [j["created_at"] for j in jobs_list]
    assert created == sorted(created, reverse=True)


def test_FR_UI_01_start_check_with_profile_version(client, scratch) -> None:
    prof = client.get("/api/profiles").json()
    version = prof["active"]["version"]
    started = _start(client, dataset="reference", run_by="qa-b2", profile_version=version)
    final = _poll(client, started["job_id"])
    assert final["status"] == "COMPLETED", final["message"]
    assert final["result"]["alerts_total"] == 61
    detail = client.get(f"/api/runs/{final['run_id']}").json()
    assert detail["profile_version"] == version


# --------------------------------------------------------------------------- failure paths
def test_FR_LOAD_04_failed_load_is_shown_step_by_step(client, scratch) -> None:
    """A dataset whose hash does not match its meta (LD-03) stops at step 1; evidence still saved."""
    started = _start(client, dataset="badhash", run_by="qa-b2")
    final = _poll(client, started["job_id"])
    assert final["status"] == "FAILED_LOAD", final
    st = {s["key"]: s for s in final["stages"]}
    assert st["load"]["status"] == "failed"
    assert st["load"]["message"] and "Traceback" not in st["load"]["message"]
    for k in ("quality", "detect", "explain", "review"):
        assert st[k]["status"] == "not_run", (k, st[k])
    assert st["evidence"]["status"] == "done"  # FR-EVD-12: a pack is built for failed runs
    assert "LD-03" in final["message"] or "load" in final["message"].lower()
    res = final["result"]
    assert res["status"] == "FAILED_LOAD" and res["alerts_total"] in (0, None)
    assert res["evidence_status"] == "INCOMPLETE"
    detail = client.get(f"/api/runs/{final['run_id']}").json()
    assert detail["status"] == "FAILED_LOAD" and detail["failure_message"]
    assert [s["status"] for s in detail["stages"]][0] == "failed"


def test_API_runner_crash_before_run_folder_is_failed_start(client, scratch, monkeypatch) -> None:
    import aegis.pipeline.runner as runner

    def refuse(*a, **k):
        raise RuntimeError("settings could not be read")

    monkeypatch.setattr(runner, "run", refuse)
    started = _start(client, dataset="test", run_by="qa-b2")
    final = _poll(client, started["job_id"])
    assert final["status"] == "FAILED_START"
    assert final["run_id"] is None and final["result"] is None
    assert final["message"].startswith("The check could not start")
    assert "Traceback" not in json.dumps(final)
    # the registry is free again: a new start is accepted (and refused cleanly by the fake runner)
    again = _start(client, dataset="test", run_by="qa-b2")
    assert _poll(client, again["job_id"])["status"] == "FAILED_START"


# --------------------------------------------------------------------------- datasets / profiles
def test_FR_UI_01_datasets_endpoint(client) -> None:
    r = client.get("/api/datasets")
    assert r.status_code == 200
    items = {d["key"]: d for d in r.json()}
    assert {"reference", "test"} <= set(items)
    for key in ("reference", "test"):
        d = items[key]
        assert d["file_found"] is True and d["rows"] == 1188
        assert d["countries"] == ["FR", "DE", "IT", "ES", "GB", "US"]
        assert d["country_names"]["GB"] == "United Kingdom"
        assert [s["key"] for s in d["series"]] == ["CREDIT", "RATIO", "GAP"]
    assert items["reference"]["derived_from_reference"] is False
    assert items["test"]["derived_from_reference"] is True
    low = r.text.lower()
    for word in ("sealed", "register", "injected", "error_id", "error_type"):
        assert word not in low, f"/api/datasets mentions {word!r} (no error information allowed)"


def test_FR_GOV_03_profiles_endpoint(client) -> None:
    r = client.get("/api/profiles")
    assert r.status_code == 200
    body = r.json()
    assert body["active"]["version"] == "1.0"
    actives = [v for v in body["versions"] if v.get("active")]
    assert len(actives) == 1 and actives[0]["valid"] is True
