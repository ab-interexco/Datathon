"""Web API tests – batch B6 (docs/API.md §7–§9; owner: qa-tester).

Practice results (FR-UI-07, FR-EVAL-01..03): GET evaluation = stored files; freeze 422/200/already
frozen/409 verbatim; evaluate refuses an unfrozen run BEFORE touching the register (spied), success
path only with aegis evaluate STUBBED (a real comparison is never run here).
All past checks filters (FR-UI-05), reviewer timing test (FR-UI-08, FR-EVAL-05), trends (FR-UI-09),
settings / catalogue / changes / roll-back (FR-UI-10, FR-GOV-03, D-053, D-055), filtered CSV (D-055).

SAFETY
- every test uses scratch copies: AEGIS_RUNS_DIR = qa_b6 runs copy and AEGIS_APP_SETTINGS = a scratch
  app-settings file whose reviewer-time and governance settings point to qa_b6 storage folders;
- a successful settings change writes a new profile file into <project>/config/, so it is run only on a
  scratch project made with ``git archive HEAD`` (data/sealed excluded, never extracted, never read),
  in a separate Python process whose cwd is that copy;
- the real runs/, config/, governance/ and reviewer_time/ folders are fingerprinted before and after;
- data/sealed is never opened: a spy on open() fails the test if any path under a 'sealed' folder is
  opened while evaluate is called. Error positions are never printed (aggregates only).
"""
from __future__ import annotations

import builtins
import csv
import hashlib
import io
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import pytest
import yaml

from conftest import PROJECT_ROOT, QA_EMAIL, sign_in

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261214-152919-reference-539c"
TEST_ID = "RUN-20261214-152922-test-592b"
REPLAY_ID = "RUN-20261214-152928-reference-7c3d"
OFFICIAL = [REF_ID, TEST_ID]
# fixed set copied into the shared scratch (new runs the user starts on the live app must not change the tests)
SCRATCH_RUNS = [REF_ID, TEST_ID, REPLAY_ID]  # the three official runs only
REAL_FOLDERS = ["runs", "config", "governance", "reviewer_time"]
POLL_TIMEOUT_S = 240
CHANGE_ROLE_MSG = ("Your role does not allow you to request a settings change. "  # V2 (D-076)
                   "Ask an administrator if you need it.")
ACTIVATE_ROLE_MSG = ("Your role does not allow you to approve, reject or roll back a settings change. "
                     "Ask an administrator if you need it.")

pytestmark = pytest.mark.skipif(not all((RUNS / r).is_dir() for r in OFFICIAL),
                                reason="official runs not present")


# --------------------------------------------------------------------------- helpers
def _snapshot(folder: Path) -> dict[str, str]:
    if not folder.exists():
        return {}
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def _json(path: Path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _yaml(path: Path):
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _write_yaml(path: Path, data) -> Path:
    with open(path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True)
    return path


def _abs(rel: str) -> str:
    return str((PROJECT_ROOT / rel).resolve())


def make_scratch(root: Path, run_ids: list[str] | None = None) -> dict:
    """qa_b6 scratch: runs copy, reviewer-time + governance storage copies, settings files -> them."""
    root.mkdir(parents=True, exist_ok=True)
    runs = root / "runs"
    runs.mkdir()
    for p in sorted(RUNS.iterdir()):
        if p.is_dir() and p.name in (run_ids or SCRATCH_RUNS):
            shutil.copytree(p, runs / p.name)
    rt_store = root / "reviewer_time"
    shutil.copytree(PROJECT_ROOT / "reviewer_time", rt_store)
    gov_store = root / "governance"
    gov_store.mkdir()
    cfg = root / "config"
    cfg.mkdir()
    rt = _yaml(PROJECT_ROOT / "config" / "reviewer_time_test_v1.0.yaml")
    rt["reviewer_time_test"]["storage_dir"] = str(rt_store)
    rt_file = _write_yaml(cfg / "reviewer_time_test_qa.yaml", rt)
    gov = _yaml(PROJECT_ROOT / "config" / "governance_v1.0.yaml")
    gov["governance"]["storage_dir"] = str(gov_store)
    gov_file = _write_yaml(cfg / "governance_qa.yaml", gov)
    app = _yaml(PROJECT_ROOT / "config" / "app_settings_v1.0.yaml")
    app["default_profile"] = "config/profile_bis_credit_v1.0.yaml"  # pinned (real default is v1.1 since D-073)
    for ds in app["datasets"].values():
        ds["file"], ds["meta"] = _abs(ds["file"]), _abs(ds["meta"])
    for k in ("default_profile", "catalogue", "evidence_checklist", "matching_rule"):
        app[k] = _abs(app[k])
    app["runs_dir"] = str(runs)
    app["reviewer_time_settings"] = str(rt_file)
    app["governance_settings"] = str(gov_file)
    app_file = _write_yaml(cfg / "app_settings_qa.yaml", app)
    return {"root": root, "runs": runs, "rt": rt_store, "gov": gov_store, "app": app_file,
            "rt_file": rt_file, "gov_file": gov_file}


def _client(sc: dict, monkeypatch):
    monkeypatch.setenv("AEGIS_APP_SETTINGS", str(sc["app"]))
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(sc["runs"]))
    from api.main import app

    return sign_in(TestClient(app, raise_server_exceptions=False))


def _poll(c, job_id: str, timeout: float = POLL_TIMEOUT_S) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        r = c.get(f"/api/jobs/{job_id}")
        assert r.status_code == 200, r.text
        j = r.json()
        if j["status"] not in ("RUNNING", "QUEUED"):
            return j
        assert time.monotonic() < deadline, f"job {job_id} still running after {timeout}s"
        time.sleep(0.3)


def _wait_idle(c, timeout: float = POLL_TIMEOUT_S) -> None:
    """Wait until no job of the shared in-memory registry is running (one job at a time)."""
    from api import jobs

    deadline = time.monotonic() + timeout
    while jobs.registry.running() is not None:
        assert time.monotonic() < deadline, "another job is still running"
        time.sleep(0.3)


# --------------------------------------------------------------------------- fixtures
@pytest.fixture(scope="module", autouse=True)
def real_folders_unchanged():
    """The real runs/, config/, governance/, reviewer_time/ are byte-identical before and after."""
    sys.path.insert(0, str(PROJECT_ROOT / "tests" / "browser"))
    from b6_smoke import real_changes

    before = {f: _snapshot(PROJECT_ROOT / f) for f in REAL_FOLDERS}
    yield
    problems = [x for f in REAL_FOLDERS for x in real_changes(f, before[f], _snapshot(PROJECT_ROOT / f))]
    assert not problems, "real project folders written:\n" + "\n".join(problems)


@pytest.fixture(scope="module")
def shared_sc(tmp_path_factory):
    """Read-only scratch shared by the GET tests (never written by them)."""
    return make_scratch(tmp_path_factory.mktemp("qa_b6_shared"))


@pytest.fixture
def client(shared_sc, monkeypatch):
    with _client(shared_sc, monkeypatch) as c:
        yield c


@pytest.fixture
def own(tmp_path, monkeypatch):
    sc = make_scratch(tmp_path / "qa_b6_own", run_ids=[REF_ID, TEST_ID])
    with _client(sc, monkeypatch) as c:
        yield sc, c


@pytest.fixture
def no_sealed_open(monkeypatch):
    """Spy: any open() of a path inside a folder named 'sealed' fails (and is recorded)."""
    hits: list[bool] = []
    real_open = builtins.open

    def spy(file, *a, **k):
        if isinstance(file, (str, os.PathLike)):
            parts = {p.lower() for p in Path(os.fspath(file)).parts}
            if "sealed" in parts:
                hits.append(True)
                raise AssertionError("a file under data/sealed was opened")
        return real_open(file, *a, **k)

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    return hits


# =========================================================================== Practice results
def test_FR_EVAL_03_evaluation_get_equals_stored_files_official_test_run(client) -> None:
    r = client.get(f"/api/runs/{TEST_ID}/evaluation")
    assert r.status_code == 200, r.text
    b = r.json()
    stored = _json(RUNS / TEST_ID / "evaluation.json")
    frozen = _json(RUNS / TEST_ID / "frozen.json")
    assert b["run_id"] == TEST_ID and b["dataset"] == "test"
    assert b["evaluation"] == stored, "evaluation differs from the stored evaluation.json"
    assert b["frozen"] == frozen, "frozen differs from the stored frozen.json"
    c = b["evaluation"]["counts"]
    assert (c["errors_total"], c["errors_found"], c["errors_missed"]) == (11, 11, 0)
    assert (c["alerts_total"], c["alerts_matching"], c["alerts_unmatched"]) == (82, 23, 59)
    assert b["evaluation"]["recall"] == 1.0 and b["evaluation"]["precision"] == 0.2805
    st = b["state"]
    assert st == {"frozen": True, "evaluated": True, "can_freeze": False, "can_evaluate": False,
                  "alerts_unchanged_since_freeze": True, "practice_dataset": "test", "is_practice_dataset": True}
    mr = b["matching_rule"]
    assert mr["id"] == "AEGIS-MATCHING-RULE" and mr["version"] == "1.0" and mr["applies_to_dataset"] == "test"
    assert set(mr) == {"id", "version", "applies_to_dataset", "text", "file"}, "matching rule section leaks more"
    low = r.text.lower().replace("\\\\", "/")
    assert "data/sealed" not in low and str(PROJECT_ROOT).lower() not in low, "a sealed/local path is sent"


def test_FR_EVAL_01_evaluation_state_of_reference_run(client) -> None:
    b = client.get(f"/api/runs/{REF_ID}/evaluation").json()
    assert b["frozen"] is None and b["evaluation"] is None
    st = b["state"]
    assert st["frozen"] is False and st["evaluated"] is False
    assert st["can_freeze"] is True and st["can_evaluate"] is False
    assert st["is_practice_dataset"] is False and st["practice_dataset"] == "test"
    assert client.get("/api/runs/RUN-19990101-000000-test-0000/evaluation").status_code == 404


def test_FR_EVAL_01_freeze_422_then_200_then_already_frozen(own) -> None:
    sc, c = own
    rd = sc["runs"] / REF_ID
    from api.main import app  # D-065: not signed in -> 401 (the name is never asked: sign-in email)
    for body in ({}, {"by": ""}, {"by": "qa-b6"}):
        r = TestClient(app).post(f"/api/runs/{REF_ID}/freeze", json=body)
        assert r.status_code == 401, r.text
        assert r.json() == {"detail": "Please sign in first: type your email address on the sign-in page."}
    assert not (rd / "frozen.json").exists(), "a refused freeze wrote frozen.json"
    r = c.post(f"/api/runs/{REF_ID}/freeze", json={"by": "qa-b6"})
    assert r.status_code == 200, r.text
    b = r.json()
    on_disk = _json(rd / "frozen.json")
    assert b["already_frozen"] is False and b["ok"] is True
    assert b["message"] == f"{on_disk['alert_count']} alerts frozen; the run can now be evaluated."
    assert {k: b[k] for k in on_disk} == on_disk
    assert on_disk["frozen_by"] == QA_EMAIL and on_disk["run_id"] == REF_ID  # D-065
    assert on_disk["sha256"] == hashlib.sha256((rd / "stage4_alerts.json").read_bytes()).hexdigest()
    assert on_disk["alert_count"] == len(_json(rd / "stage4_alerts.json")["alerts"])
    raw = (rd / "frozen.json").read_bytes()
    r2 = c.post(f"/api/runs/{REF_ID}/freeze", json={"by": "someone-else"})
    assert r2.status_code == 200 and r2.json()["already_frozen"] is True
    assert "nothing changed" in r2.json()["message"]
    assert (rd / "frozen.json").read_bytes() == raw, "frozen.json was rewritten"
    st = c.get(f"/api/runs/{REF_ID}/evaluation").json()["state"]
    assert st["frozen"] is True and st["can_freeze"] is False
    assert st["can_evaluate"] is False, "reference run must not be offered for comparison"


def test_FR_EVAL_01_freeze_official_test_copy_already_frozen_writes_nothing(own) -> None:
    sc, c = own
    before = _snapshot(sc["runs"] / TEST_ID)
    r = c.post(f"/api/runs/{TEST_ID}/freeze", json={"by": "qa-b6"})
    assert r.status_code == 200 and r.json()["already_frozen"] is True
    assert _snapshot(sc["runs"] / TEST_ID) == before


@pytest.mark.parametrize("damage", ["status", "no_alerts"])
def test_FR_EVAL_01_freeze_refusal_409_verbatim(own, damage) -> None:
    sc, c = own
    rd = sc["runs"] / REF_ID
    if damage == "status":
        ident = _json(rd / "run.json")
        ident["status"] = "FAILED_EXPLAIN"
        (rd / "run.json").write_text(json.dumps(ident), encoding="utf-8")
    else:
        (rd / "stage4_alerts.json").unlink()
    st = c.get(f"/api/runs/{REF_ID}/evaluation").json()["state"]
    assert st["can_freeze"] is False
    r = c.post(f"/api/runs/{REF_ID}/freeze", json={"by": "qa-b6"})
    assert r.status_code == 409, r.text
    from aegis.evaluation.freeze import FreezeRefused, freeze

    with pytest.raises(FreezeRefused) as exc:
        freeze(rd, frozen_by="qa-b6")
    assert r.json()["detail"] == str(exc.value), "freeze refusal not verbatim"
    assert not (rd / "frozen.json").exists()


def _spy_evaluate_internals(monkeypatch) -> dict:
    """Record whether evaluate went past its first checks (matching rule / register reading)."""
    import aegis.evaluation.evaluate as ev

    called = {"load_matching_rule": 0, "parse_register": 0}
    real_lmr, real_pr = ev.load_matching_rule, ev.parse_register

    def lmr(*a, **k):
        called["load_matching_rule"] += 1
        return real_lmr(*a, **k)

    def pr(*a, **k):
        called["parse_register"] += 1
        raise AssertionError("the register would be parsed in a QA test")

    monkeypatch.setattr(ev, "load_matching_rule", lmr)
    monkeypatch.setattr(ev, "parse_register", pr)
    return called


def test_FR_EVAL_01_evaluate_refused_before_freeze_without_touching_register(own, monkeypatch, no_sealed_open) -> None:
    """Real aegis evaluate on an UNFROZEN practice run: 409 verbatim, register never touched."""
    sc, c = own
    rd = sc["runs"] / TEST_ID
    (rd / "frozen.json").unlink()
    (rd / "evaluation.json").unlink()
    (rd / "evaluation.md").unlink()
    called = _spy_evaluate_internals(monkeypatch)
    before = _snapshot(rd)
    st = c.get(f"/api/runs/{TEST_ID}/evaluation").json()["state"]
    assert st["frozen"] is False and st["can_freeze"] is True and st["can_evaluate"] is False
    from api.main import app  # D-065: not signed in -> 401
    assert TestClient(app).post(f"/api/runs/{TEST_ID}/evaluate", json={"by": ""}).status_code == 401
    called.update(load_matching_rule=0)  # GET evaluation reads the matching-rule YAML (allowed)
    r = c.post(f"/api/runs/{TEST_ID}/evaluate", json={"by": "qa-b6"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == (f"Run {TEST_ID} is not frozen. Freeze it first (python -m aegis freeze {TEST_ID}); "
                                  "the register stays sealed until then.")
    assert called == {"load_matching_rule": 0, "parse_register": 0}, "evaluate went past the frozen check"
    assert no_sealed_open == [], "data/sealed was opened"
    assert _snapshot(rd) == before, "a refused evaluate wrote files"


def test_FR_EVAL_01_evaluate_refused_when_alerts_changed_since_freeze(own, monkeypatch, no_sealed_open) -> None:
    sc, c = own
    rd = sc["runs"] / TEST_ID
    (rd / "evaluation.json").unlink()
    (rd / "evaluation.md").unlink()
    data = _json(rd / "stage4_alerts.json")
    data["alerts"] = data["alerts"][1:]
    (rd / "stage4_alerts.json").write_text(json.dumps(data), encoding="utf-8")
    called = _spy_evaluate_internals(monkeypatch)
    st = c.get(f"/api/runs/{TEST_ID}/evaluation").json()["state"]
    assert st["alerts_unchanged_since_freeze"] is False and st["can_evaluate"] is False
    called.update(load_matching_rule=0)
    r = c.post(f"/api/runs/{TEST_ID}/evaluate", json={"by": "qa-b6"})
    assert r.status_code == 409
    assert r.json()["detail"] == f"The alerts of run {TEST_ID} changed since they were frozen; comparison refused."
    assert called["load_matching_rule"] == 0 and no_sealed_open == []
    assert not (rd / "evaluation.json").exists()


def test_FR_EVAL_01_evaluate_refused_on_reference_dataset(own, monkeypatch, no_sealed_open) -> None:
    sc, c = own
    assert c.post(f"/api/runs/{REF_ID}/freeze", json={"by": "qa-b6"}).status_code == 200
    called = _spy_evaluate_internals(monkeypatch)
    r = c.post(f"/api/runs/{REF_ID}/evaluate", json={"by": "qa-b6"})
    assert r.status_code == 409
    assert r.json()["detail"] == (f"Run {REF_ID} is on the 'reference' dataset; the error register describes "
                                  "the 'test' dataset.")
    assert called["parse_register"] == 0 and no_sealed_open == []
    assert not (sc["runs"] / REF_ID / "evaluation.json").exists()


def test_FR_EVAL_03_evaluate_already_evaluated_returns_saved_result(own, monkeypatch, no_sealed_open) -> None:
    sc, c = own
    called = _spy_evaluate_internals(monkeypatch)
    before = _snapshot(sc["runs"] / TEST_ID)
    r = c.post(f"/api/runs/{TEST_ID}/evaluate", json={"by": "qa-b6"})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["already_evaluated"] is True and b["ok"] is True
    stored = _json(RUNS / TEST_ID / "evaluation.json")
    assert {k: b[k] for k in stored} == stored
    assert called == {"load_matching_rule": 0, "parse_register": 0} and no_sealed_open == []
    assert _snapshot(sc["runs"] / TEST_ID) == before


def test_FR_EVAL_03_evaluate_success_path_with_aegis_evaluate_stubbed(own, monkeypatch, no_sealed_open) -> None:
    """New practice-run copy: freeze (real) then compare with aegis evaluate STUBBED (no real comparison)."""
    sc, c = own
    rd = sc["runs"] / TEST_ID
    for f in ("frozen.json", "evaluation.json", "evaluation.md"):
        (rd / f).unlink()
    import aegis.evaluation.evaluate as ev

    seen: list[Path] = []
    stub_result = {"run_id": TEST_ID, "counts": {"errors_total": 1, "errors_found": 1}, "recall": 1.0,
                   "precision": 0.5, "ok": True, "message": "QA stub: no register was read.",
                   "already_evaluated": False}

    def stub(run_id, **kwargs):
        seen.append(Path(run_id))
        return dict(stub_result)

    monkeypatch.setattr(ev, "evaluate", stub)
    assert c.post(f"/api/runs/{TEST_ID}/freeze", json={"by": "qa-b6"}).status_code == 200
    st = c.get(f"/api/runs/{TEST_ID}/evaluation").json()["state"]
    assert st["frozen"] and not st["evaluated"] and st["can_evaluate"] is True
    r = c.post(f"/api/runs/{TEST_ID}/evaluate", json={"by": "qa-b6"})
    assert r.status_code == 200, r.text
    assert r.json() == stub_result
    assert len(seen) == 1 and seen[0].resolve() == rd.resolve()
    assert no_sealed_open == []


# =========================================================================== All past checks filters
def test_FR_UI_05_run_list_filters(client) -> None:
    allr = client.get("/api/runs").json()
    ids = [r["run_id"] for r in allr]
    assert len(allr) >= 3 and {REF_ID, TEST_ID, REPLAY_ID} <= set(ids)

    def got(qs: str) -> list[str]:
        r = client.get(f"/api/runs?{qs}")
        assert r.status_code == 200, (qs, r.text)
        return [x["run_id"] for x in r.json()]

    def want(pred) -> list[str]:
        return [r["run_id"] for r in allr if pred(r)]

    assert got("dataset=test") == want(lambda r: r["dataset"] == "test") == [TEST_ID]
    assert got("dataset=reference,test") == ids
    assert got("status=COMPLETED") == want(lambda r: r["status"] == "COMPLETED")
    assert got("status=FAILED_LOAD") == []
    assert got("replay_of=" + REF_ID) == [REPLAY_ID]
    assert got("replays=exclude") == want(lambda r: not r["replay_of"]) and REPLAY_ID not in got("replays=exclude")
    assert got("replays=only") == want(lambda r: bool(r["replay_of"]))
    assert got("q=592b") == [TEST_ID]
    assert got("q=LEAD-OFFICIAL") == want(lambda r: r["run_by"] == "lead-official")
    assert got("q=replay") == want(lambda r: "replay" in (r["run_by"] or "") or bool(r["replay_of"]))
    assert got("date_from=2026-12-14&date_to=2026-12-14") == want(lambda r: r["started_at"][:10] == "2026-12-14")
    assert got("date_from=2026-12-15") == want(lambda r: r["started_at"][:10] >= "2026-12-15")
    assert got("date_to=2026-12-13") == []
    assert got("dataset=reference&replays=exclude&q=lead") == [REF_ID]
    for qs, field in (("date_from=14/12/2026", "date_from"), ("date_to=2026-13-01", "date_to"),
                      ("replays=maybe", "replays")):
        r = client.get(f"/api/runs?{qs}")
        assert r.status_code == 422 and r.json()["fields"][0]["field"] == field, (qs, r.text)


def test_FR_UI_05_D13_evidence_status_and_min_completion_filters(own) -> None:
    """D-13 (classic Runs page parity): evidence_status / evidence and min_completion filters, 422."""
    sc, c = own
    # make one INCOMPLETE run: a copy of the reference run whose evidence says INCOMPLETE 90 %
    inc = "RUN-20261214-152919-reference-0001"
    shutil.copytree(sc["runs"] / REF_ID, sc["runs"] / inc)
    ident = _json(sc["runs"] / inc / "run.json")
    ident["run_id"] = inc
    (sc["runs"] / inc / "run.json").write_text(json.dumps(ident), encoding="utf-8")
    comp_p = sc["runs"] / inc / "evidence_v1" / "completeness.json"
    comp = _json(comp_p)
    comp["status"], comp["pct"] = "INCOMPLETE", 90.0
    comp_p.write_text(json.dumps(comp), encoding="utf-8")
    allr = c.get("/api/runs").json()
    by = {r["run_id"]: r for r in allr}
    assert by[inc]["evidence_status"] == "INCOMPLETE" and by[inc]["completion_pct"] == 90.0, by[inc]

    def got(qs: str) -> list[str]:
        r = c.get(f"/api/runs?{qs}")
        assert r.status_code == 200, (qs, r.text)
        return [x["run_id"] for x in r.json()]

    ids = [r["run_id"] for r in allr]
    assert got("evidence_status=INCOMPLETE") == [inc]
    assert got("evidence_status=incomplete") == [inc]
    assert got("evidence=INCOMPLETE") == [inc]
    assert got("evidence_status=COMPLETE") == [i for i in ids if i != inc]
    assert got("evidence_status=COMPLETE,INCOMPLETE") == ids
    assert got("min_completion=95") == [i for i in ids if i != inc]
    assert got("min_completion=90") == ids
    assert got("min_completion=0") == ids
    assert got("min_completion=") == ids
    assert got("min_completion=100") == [i for i in ids if by[i]["completion_pct"] >= 100]
    assert got("evidence_status=INCOMPLETE&min_completion=95") == []
    assert got("dataset=test&evidence_status=COMPLETE&min_completion=99.5") == [TEST_ID]
    # a run without evidence (no completion value) is left out by min_completion, kept without it
    bare = "RUN-20261214-152919-reference-0002"
    (sc["runs"] / bare).mkdir()
    (sc["runs"] / bare / "run.json").write_text(json.dumps({**ident, "run_id": bare}), encoding="utf-8")
    assert bare in got("") and bare not in got("min_completion=0")
    for qs, field, msg in (("evidence_status=DONE", "evidence_status", "Use COMPLETE or INCOMPLETE."),
                           ("evidence=COMPLETED", "evidence_status", "Use COMPLETE or INCOMPLETE."),
                           ("min_completion=abc", "min_completion", "Please give a number from 0 to 100."),
                           ("min_completion=101", "min_completion", "Please give a number from 0 to 100."),
                           ("min_completion=-1", "min_completion", "Please give a number from 0 to 100."),
                           ("min_completion=nan", "min_completion", "Please give a number from 0 to 100.")):
        r = c.get(f"/api/runs?{qs}")
        assert r.status_code == 422, (qs, r.text)
        assert r.json()["fields"] == [{"field": field, "message": msg}], (qs, r.json())


# =========================================================================== Reviewer timing test
def test_FR_UI_08_reviewer_time_settings_and_sessions(client) -> None:
    s = client.get("/api/reviewer-time/settings").json()
    cfg = _yaml(PROJECT_ROOT / "config" / "reviewer_time_test_v1.0.yaml")["reviewer_time_test"]
    assert (s["min_alerts"], s["max_alerts"], s["default_alerts"]) == (10, 20, 12)
    assert s["orders"] == ["AB", "BA"] and s["labels"] == ["real", "rehearsal"]
    assert set(s["formats"]) == {"A", "B"} and s["max_seconds_per_decision"] == cfg["max_seconds_per_decision"]
    assert "storage_dir" not in s and "_source" not in s
    sess = client.get("/api/reviewer-time/sessions").json()
    assert len(sess) == 2 and all(x["label"] == "rehearsal" for x in sess)
    assert [x["session_id"] for x in sess] == sorted(x["session_id"] for x in sess)
    assert client.get(f"/api/reviewer-time/sessions?run_id={REF_ID}").json() == \
        [x for x in sess if x["run_id"] == REF_ID]
    assert client.get("/api/reviewer-time/sessions/RT-nope").status_code == 404
    assert client.get("/api/reviewer-time/sessions/RT-nope/results.md").status_code == 404


def test_FR_UI_08_reviewer_time_422_field_errors(own) -> None:
    sc, c = own
    base = {"run_id": TEST_ID, "reviewer_id": "qa-b6", "format_order": "AB", "n_alerts": 10, "label": "rehearsal"}
    cases = [
        ({"run_id": ""}, "run_id", "Please choose the check to use."),
        ({"n_alerts": 30}, "n_alerts", "Choose between 10 and 20 alerts (30 given)."),
        ({"n_alerts": 9}, "n_alerts", "Choose between 10 and 20 alerts (9 given)."),
        ({"format_order": "XY"}, "format_order", "Format order must be one of AB, BA."),
        ({"label": "fake"}, "label", "Label must be one of real, rehearsal."),
        ({"alert_ids": ["NOT-AN-ALERT"]}, "alert_ids", None),
    ]
    for over, field, msg in cases:
        r = c.post("/api/reviewer-time/sessions", json={**base, **over})
        assert r.status_code == 422, (over, r.text)
        f = r.json()["fields"]
        assert f[0]["field"] == field, (over, f)
        if msg:
            assert f[0]["message"] == msg, (over, f)
    r = c.post("/api/reviewer-time/sessions", json={**base, "run_id": "RUN-19990101-000000-test-0000"})
    assert r.status_code == 404
    assert len(list((sc["rt"] / "sessions").glob("*.json"))) == 2, "a refused session was saved"


def test_FR_UI_08_reviewer_time_full_10_alert_session(own) -> None:
    sc, c = own
    r = c.post("/api/reviewer-time/sessions", json={"run_id": TEST_ID, "reviewer_id": "qa-b6", "format_order": "BA",
                                                    "n_alerts": 10, "label": "rehearsal"})
    assert r.status_code == 201, r.text
    s = r.json()
    sid = s["session_id"]
    assert s["n_alerts"] == 10 and len(s["alert_ids"]) == 10 and s["format_order"] == "BA" and s["label"] == "rehearsal"
    assert (sc["rt"] / "sessions" / f"{sid}.json").is_file()
    stored = {a["alert_id"]: a for a in _json(sc["runs"] / TEST_ID / "stage4_alerts.json")["alerts"]}
    groups = [stored[a].get("group_id") or a for a in s["alert_ids"]]
    assert len(set(groups)) == 10, "more than one alert of the same group"
    # same seeded selection as aegis
    os.environ["AEGIS_APP_SETTINGS"], os.environ["AEGIS_RUNS_DIR"] = str(sc["app"]), str(sc["runs"])
    from aegis.evaluation import reviewer_time as rt

    assert s["alert_ids"] == rt.select_alerts(sc["runs"] / TEST_ID, 10, s["selection"]["seed"], True)
    a_list = c.get(f"/api/reviewer-time/sessions/{sid}/alerts?format=A").json()
    b_list = c.get(f"/api/reviewer-time/sessions/{sid}/alerts?format=B").json()
    assert isinstance(a_list, list) and len(a_list) == 10 and all(set(x) == {"alert_id", "series_id", "period", "score"}
                                                                for x in a_list)
    assert {x["alert_id"] for x in a_list} == {x["alert_id"] for x in b_list} == set(s["alert_ids"])
    assert all("summary" in x and "reason_code" in x for x in b_list)
    assert [x.get("rank") or 10**9 for x in b_list] == sorted(x.get("rank") or 10**9 for x in b_list)
    bad = c.get(f"/api/reviewer-time/sessions/{sid}/alerts?format=C")
    assert bad.status_code == 422 and bad.json()["fields"][0]["field"] == "format"
    # decision field errors
    aid0 = s["alert_ids"][0]
    for body, field in (({"format": "C", "alert_id": aid0, "status": "Deferred", "seconds": 3}, "format"),
                        ({"format": "A", "alert_id": "X", "status": "Deferred", "seconds": 3}, "alert_id"),
                        ({"format": "A", "alert_id": aid0, "status": "New", "seconds": 3}, "status"),
                        ({"format": "A", "alert_id": aid0, "status": "Deferred", "seconds": -1}, "seconds"),
                        ({"format": "A", "alert_id": aid0, "status": "Deferred", "seconds": 99999}, "seconds")):
        rr = c.post(f"/api/reviewer-time/sessions/{sid}/decisions", json=body)
        assert rr.status_code == 422 and rr.json()["fields"][0]["field"] == field, (body, rr.text)
    # full session: B first (order BA), then A
    statuses = ["Confirmed anomaly", "Expected movement", "False positive", "Deferred"]
    secs = {"A": [], "B": []}
    chosen = {"A": {}, "B": {}}
    for fmt, lst in (("B", b_list), ("A", a_list)):
        for i, x in enumerate(lst):
            st = statuses[i % 4] if fmt == "B" or i < 7 else statuses[(i + 1) % 4]
            sec = round(2.0 + i * (1.5 if fmt == "A" else 1.0), 1)
            rr = c.post(f"/api/reviewer-time/sessions/{sid}/decisions",
                        json={"format": fmt, "alert_id": x["alert_id"], "status": st, "seconds": sec})
            assert rr.status_code == 201, rr.text
            rec = rr.json()
            assert rec["version"] == 1 and rec["label"] == "rehearsal"
            assert rec["position"] == ("first" if fmt == "B" else "second")
            secs[fmt].append(sec)
            chosen[fmt][x["alert_id"]] = st
    # a repeated decision = version 2, file only appended
    dec_file = sc["rt"] / "decisions" / f"{sid}.jsonl"
    raw = dec_file.read_bytes()
    last = a_list[-1]["alert_id"]
    rr = c.post(f"/api/reviewer-time/sessions/{sid}/decisions",
                json={"format": "A", "alert_id": last, "status": chosen["B"][last], "seconds": 30.0})
    assert rr.status_code == 201 and rr.json()["version"] == 2
    assert dec_file.read_bytes().startswith(raw), "decisions file rewritten (not append-only)"
    secs["A"][-1] = 30.0
    chosen["A"][last] = chosen["B"][last]
    g = c.get(f"/api/reviewer-time/sessions/{sid}").json()
    assert g["progress"] == {"A": 10, "B": 10} and len(g["decisions"]) == 21 and len(g["latest"]) == 20
    res = c.get(f"/api/reviewer-time/sessions/{sid}/results").json()
    assert res["label"] == "rehearsal" and res["label_note"].startswith("REHEARSAL")
    assert res["sessions"] == 1 and res["decisions"] == 20 and res["pairs_compared"] == 10
    assert res["median_seconds_A"] == round(statistics.median(secs["A"]), 2)
    assert res["median_seconds_B"] == round(statistics.median(secs["B"]), 2)
    same = sum(chosen["A"][a] == chosen["B"][a] for a in s["alert_ids"])
    assert res["agreement_pct"] == round(100.0 * same / 10, 1) and same < 10
    assert len(res["disagreements"]) == 10 - same
    n_def = sum(v == "Deferred" for f in "AB" for v in chosen[f].values())
    assert res["unresolved"] == n_def and res["unresolved_no_decision"] == 0
    lst = {x["session_id"]: x for x in c.get("/api/reviewer-time/sessions").json()}
    assert lst[sid]["complete"] is True and lst[sid]["decided_A"] == lst[sid]["decided_B"] == 10
    summ = c.get("/api/reviewer-time/summary?label=rehearsal").json()
    assert summ["sessions"] == 3 and summ["label"] == "rehearsal"
    assert c.get("/api/reviewer-time/summary?label=real").json()["sessions"] == 0
    assert c.get("/api/reviewer-time/summary?label=other").status_code == 422
    # markdown exports
    md = c.get(f"/api/reviewer-time/sessions/{sid}/results.md")
    assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown")
    assert f'filename="{sid}_results.md"' in md.headers["content-disposition"]
    assert md.text == rt.results_markdown(rt.summarize(sid))
    smd = c.get("/api/reviewer-time/summary.md?label=rehearsal")
    assert smd.status_code == 200 and 'filename="reviewer_time_results_rehearsal.md"' in smd.headers["content-disposition"]
    assert smd.text == rt.results_markdown(rt.summarize(None, label="rehearsal"))
    assert "REHEARSAL" in smd.text
    assert c.get("/api/reviewer-time/summary.md").headers["content-disposition"].endswith('reviewer_time_results.md"')
    assert c.get("/api/reviewer-time/summary.md?label=x").status_code == 422


# =========================================================================== Trends
def test_FR_UI_09_monitoring_numbers_equal_run_summaries(client) -> None:
    m = client.get("/api/monitoring").json()
    assert set(m) == {"source", "runs", "evaluations", "thresholds"}
    keys = {"run_id", "started_at", "dataset", "status", "replay_of", "profile_version", "alerts_total",
            "alerts_by_severity", "alerts_by_method", "groups_total", "rows_excluded", "evidence_version",
            "evidence_status", "completion_pct", "review_status", "alerts_decided", "alerts_open"}
    rows = m["runs"]
    expected_ids = [r["run_id"] for r in reversed(client.get("/api/runs?replays=exclude").json())]
    assert [r["run_id"] for r in rows] == expected_ids, "not oldest first / replays not excluded"
    assert REPLAY_ID not in expected_ids
    for row in rows:
        assert set(row) == keys
        d = client.get(f"/api/runs/{row['run_id']}").json()
        c, e = d["counts"], d["evidence"]
        assert (row["alerts_total"], row["alerts_by_severity"], row["alerts_by_method"], row["groups_total"],
                row["rows_excluded"], row["review_status"], row["alerts_decided"], row["alerts_open"]) == \
               (c["alerts_total"], c["alerts_by_severity"], c["alerts_by_method"], c["groups_total"],
                c["rows_excluded"], c["review_status"], c["alerts_decided"], c["alerts_open"])
        assert (row["evidence_version"], row["evidence_status"], row["completion_pct"]) == \
               (e["version"], e["status"], e["completion_pct"])
        n = len(_json(RUNS / row["run_id"] / "stage4_alerts.json")["alerts"])
        assert row["alerts_total"] == n
    assert m["evaluations"] == [{"run_id": TEST_ID, "started_at": "2026-12-14T15:29:22+01:00", "errors_total": 11,
                                 "errors_found": 11, "errors_missed": 0, "recall": 1.0, "precision": 0.2805,
                                 "evaluated_at": _json(RUNS / TEST_ID / "evaluation.json")["evaluated_at"]}]
    prof = _yaml(PROJECT_ROOT / "config" / "profile_bis_credit_v1.0.yaml")
    th = {t["param"]: t["value"] for t in m["thresholds"]}
    assert len(m["thresholds"]) == 13
    for p, v in th.items():
        cur = prof
        for part in p.split("."):
            cur = cur[part]
        assert cur == v, (p, cur, v)
    only = client.get("/api/monitoring?replays=only").json()["runs"]
    assert [r["run_id"] for r in only] == [REPLAY_ID]
    assert [r["run_id"] for r in client.get("/api/monitoring?dataset=test").json()["runs"]] == [TEST_ID]


# =========================================================================== Settings, catalogue
def test_FR_UI_10_settings_and_catalogue(client) -> None:
    from aegis.config import load_catalogue, load_profile

    s = client.get("/api/settings").json()
    prof = load_profile(PROJECT_ROOT / "config" / "profile_bis_credit_v1.0.yaml")
    assert s["version"] == "1.0" and s["profile_id"] == prof.id
    assert s["content"] == json.loads(json.dumps(prof.model_dump(mode="json")))
    assert s["active"]["version"] == "1.0" and s["active"]["path"].endswith("profile_bis_credit_v1.0.yaml")
    assert len(s["thresholds"]) == 13
    cat = client.get("/api/catalogue").json()
    real = load_catalogue(PROJECT_ROOT / "config" / "control_catalogue_v1.1.yaml")
    assert cat["file"] == "control_catalogue_v1.1.yaml" and len(cat["controls"]) == 22
    assert [x["id"] for x in cat["controls"]] == [x.id for x in real.controls]
    for x in cat["controls"]:
        for k in ("id", "name", "objective", "stage", "owner", "severity_on_fail", "on_failure"):
            assert x.get(k) not in (None, ""), (x["id"], k)
    prof_list = client.get("/api/profiles").json()
    assert [v["version"] for v in prof_list["versions"] if v["active"]] == ["1.0"]
    assert client.get("/api/changes").json() == []


# =========================================================================== Changes: role, refusals
# V2 (D-076): who may request (settings.request: analyst) or roll back (settings.approve: approver) comes
# from the account roles; the body "role" is ignored.
@pytest.mark.parametrize("roles", [["viewer"], ["reviewer"], ["approver"], ["reviewer", "approver"]])
def test_FR_GOV_03_change_403_without_settings_request(own, roles) -> None:
    sc, c = own
    from api.main import app

    who = sign_in(TestClient(app, raise_server_exceptions=False), "qa.norequest@example.com", roles=roles)
    body = {"param": "detection.robust_z.threshold", "value": 4.0, "requested_by": "qa", "reason": "QA",
            "role": "Control owner"}
    r = who.post("/api/changes", json=body)
    assert r.status_code == 403 and r.json() == {"detail": CHANGE_ROLE_MSG}
    assert _snapshot(sc["gov"]) == {}


@pytest.mark.parametrize("roles", [["viewer"], ["reviewer"], ["analyst"], ["reviewer", "analyst"]])
def test_FR_GOV_03_activate_403_without_settings_approve(own, roles) -> None:
    sc, c = own
    from api.main import app

    who = sign_in(TestClient(app, raise_server_exceptions=False), "qa.noapprove@example.com", roles=roles)
    r = who.post("/api/profiles/activate", json={"version": "1.0", "by": "qa", "reason": "QA", "role": "Control owner"})
    assert r.status_code == 403 and r.json() == {"detail": ACTIVATE_ROLE_MSG}
    assert _snapshot(sc["gov"]) == {}


def test_FR_GOV_03_change_422_empty_param_or_value(own) -> None:
    sc, c = own
    r = c.post("/api/changes", json={"param": "", "value": "", "requested_by": "qa", "reason": "QA", "role": "control_owner"})
    assert r.status_code == 422
    assert {f["field"] for f in r.json()["fields"]} == {"param", "value"}


REFUSALS = [
    # (param, value, requested_by, reason, expected verbatim message, field)
    # D-065: requested_by is always the signed-in email, so the "'requested by' is required." refusal cannot occur
    ("detection.robust_z.threshold", "4.0", "qa", "  ", "A reason is required.", "reason"),
    ("profile.version", "9.9", "qa", "QA", "'profile.version' is managed by the workflow and cannot be changed directly.",
     "param"),
    ("detection.nope.x", "1", "qa", "QA",
     "Setting 'detection.nope.x' does not exist in the profile (stopped at 'detection.nope').", "param"),
    ("detection.robust_z.threshold", "3.5", "qa", "QA",
     "'detection.robust_z.threshold' already has the value 3.5: nothing to change.", "value"),
    ("detection.robust_z.threshold", "abc", "qa", "QA",
     "New value 'abc' does not have the same type as the current value 3.5.", "value"),
]


@pytest.mark.parametrize("param,value,by,reason,msg,field", REFUSALS)
def test_FR_GOV_03_change_refusals_verbatim_job_REFUSED(own, param, value, by, reason, msg, field) -> None:
    sc, c = own
    cfg_before = _snapshot(PROJECT_ROOT / "config")
    _wait_idle(c)
    r = c.post("/api/changes", json={"param": param, "value": value, "requested_by": by, "reason": reason,
                                     "role": "Control owner"})
    assert r.status_code == 202, r.text
    a = r.json()
    assert a["kind"] == "change" and a["status"] == "RUNNING"
    j = _poll(c, a["job_id"])
    assert j["status"] == "REFUSED", j
    assert j["message"] == msg
    assert j["result"] == {"fields": [{"field": field, "message": msg}]}
    assert j["stages"] is None
    # verbatim = the aegis ChangeRefused text (aegis refuses before writing anything)
    from aegis.governance.change import ChangeRefused, request_change

    with pytest.raises(ChangeRefused) as exc:
        request_change(param=param, value=value, requested_by=by, reason=reason, settings_path=str(sc["gov_file"]))
    assert str(exc.value) == msg
    assert _snapshot(PROJECT_ROOT / "config") == cfg_before
    assert _snapshot(sc["gov"]) == {}, "a refused change wrote into governance storage"
    assert c.get("/api/changes").json() == []


# =========================================================================== Activate (roll back)
def test_D053_activate_profile_422_and_200(own) -> None:
    sc, c = own
    role = {"role": "control owner"}
    r = c.post("/api/profiles/activate", json={**role})
    assert r.status_code == 422
    assert {f["field"]: f["message"] for f in r.json()["fields"]} == {
        "version": "Please choose the settings version to make active.",
        "reason": "A reason is required."}  # D-065: "by" is the signed-in email, never asked
    r = c.post("/api/profiles/activate", json={"version": "9.9", "by": "qa", "reason": "QA", **role})
    assert r.status_code == 422 and r.json()["fields"] == [{"field": "version",
                                                            "message": "There is no valid settings version 9.9."}]
    r = c.post("/api/profiles/activate", json={"path": "config/../data/x.yaml", "by": "qa", "reason": "QA", **role})
    assert r.status_code == 422 and r.json()["fields"][0]["field"] == "path"
    assert _snapshot(sc["gov"]) == {}
    r = c.post("/api/profiles/activate", json={"version": "1.0", "by": "qa-b6", "reason": "QA roll back", **role})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["message"] == "Version 1.0 is now active." and b["version"] == "1.0" and b["set_by"] == QA_EMAIL
    assert b["reason"] == "QA roll back" and b["change_id"] is None
    lines = (sc["gov"] / "active_profile.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["set_by"] == QA_EMAIL
    sign_in(c, "qa.second@example.com")  # D-065: the person is the signed-in email
    r = c.post("/api/profiles/activate", json={"path": "config/profile_bis_credit_v1.0.yaml", "by": "qa-b6b",
                                               "reason": "QA again", "role": "control_owner"})
    assert r.status_code == 200
    lines2 = (sc["gov"] / "active_profile.jsonl").read_text(encoding="utf-8").splitlines()
    assert lines2[0] == lines[0] and len(lines2) == 2, "active_profile.jsonl not append-only"
    p = c.get("/api/profiles").json()
    assert p["active"]["set_by"] == "qa.second@example.com" and p["active"]["version"] == "1.0"


def test_D055_D11_settings_page_reads_same_governance_file_as_profiles(own) -> None:
    """GET /api/settings must show the same active record as GET /api/profiles (D-055: the API uses the
    governance file named in the app settings)."""
    sc, c = own
    r = c.post("/api/profiles/activate", json={"version": "1.0", "by": "qa-b6", "reason": "QA", "role": "control_owner"})
    assert r.status_code == 200
    prof_active = c.get("/api/profiles").json()["active"]
    set_active = c.get("/api/settings").json()["active"]
    assert set_active == prof_active, (
        f"/api/settings active={set_active} but /api/profiles active={prof_active}")


# =========================================================================== Change success (archive copy)
ARCHIVE_SCRIPT = r'''
import json, os, sys, time, hashlib
root, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, root)
os.chdir(root)
from pathlib import Path
import aegis.config as cfg
assert Path(cfg.PROJECT_ROOT).resolve() == Path(root).resolve(), cfg.PROJECT_ROOT
from fastapi.testclient import TestClient
from api.main import app

def poll(c, jid):
    t = time.monotonic()
    while True:
        j = c.get(f"/api/jobs/{jid}").json()
        if j["status"] not in ("RUNNING", "QUEUED"):
            return j
        if time.monotonic() - t > 300:
            return {"status": "TIMEOUT"}
        time.sleep(0.5)

def text(p):
    p = Path(root) / p
    return p.read_text(encoding="utf-8") if p.is_file() else None

res = {"api_file": str(Path(sys.modules["api.main"].__file__).resolve())}
with TestClient(app) as c:
    from api import accounts as _acc  # V2: an account (scratch users folder of the test session) with settings.request
    if _acc.get_user("qa.tester@example.com") is None:
        _acc.create_user("qa.tester@example.com", ["analyst", "approver"], None)
    c.post("/api/auth/login", json={"email": "qa.tester@example.com"})
    res["profiles_before"] = c.get("/api/profiles").json()
    r = c.post("/api/changes", json={"param": "detection.robust_z.threshold", "value": "4.0", "requested_by": "qa-b6",
                                    "reason": "QA B6 change test", "approved_by": "qa-owner", "role": "Control owner"})
    res["post1"] = [r.status_code, r.json()]
    res["job1"] = poll(c, r.json()["job_id"])
    res["active_after_request"] = text("governance/active_profile.jsonl")
    # V2 four-eyes (D-076): the requester cannot approve; another person with settings.approve does
    cid = (res["job1"].get("result") or {}).get("change_id")
    res["self_approve"] = c.post(f"/api/changes/{cid}/approve", json={"reason": "own"}).status_code
    from api import accounts
    if accounts.get_user("qa.b6.approver@example.com") is None:
        accounts.create_user("qa.b6.approver@example.com", ["approver"], None)
    with TestClient(app) as a:
        a.post("/api/auth/login", json={"email": "qa.b6.approver@example.com"})
        r = a.post(f"/api/changes/{cid}/approve", json={"reason": "QA B6 four-eyes approval"})
        res["approve1"] = [r.status_code, r.json()]
    res["log_after_1"] = text("governance/change_log.jsonl")
    res["active_after_1"] = text("governance/active_profile.jsonl")
    r = c.post("/api/changes", json={"param": "detection.peers.threshold", "value": 3.0, "requested_by": "qa-b6",
                                    "reason": "QA B6 second change, not activated", "activate": False,
                                    "role": "control_owner"})
    res["post2"] = [r.status_code, r.json()]
    res["job2"] = poll(c, r.json()["job_id"])
    res["log_after_2"] = text("governance/change_log.jsonl")
    res["active_after_2"] = text("governance/active_profile.jsonl")
    res["changes"] = c.get("/api/changes").json()
    res["profiles_after"] = c.get("/api/profiles").json()
    r = c.post("/api/profiles/activate", json={"version": "1.0", "by": "qa-b6", "reason": "QA roll back",
                                               "role": "Control owner"})
    res["rollback"] = [r.status_code, r.json()]
    res["active_after_rb"] = text("governance/active_profile.jsonl")
    res["profiles_rb"] = c.get("/api/profiles").json()
json.dump(res, open(out, "w", encoding="utf-8"))
'''


@pytest.fixture(scope="module")
def archive_copy(tmp_path_factory):
    """Full scratch project from ``git archive HEAD`` (data/sealed excluded: never extracted, never read)."""
    if shutil.which("git") is None:
        pytest.skip("git not available")
    base = tmp_path_factory.mktemp("qa_b6_archive")
    tar = base / "head.tar"
    r = subprocess.run(["git", "-C", str(PROJECT_ROOT), "archive", "--format=tar", "-o", str(tar), "HEAD",
                        "--", ".", ":(exclude)data/sealed"], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"git archive failed: {r.stderr[:200]}")
    root = base / "project"
    root.mkdir()
    with tarfile.open(tar) as tf:
        members = [m for m in tf.getmembers() if not m.name.replace("\\", "/").startswith("data/sealed")]
        tf.extractall(root, members=members, filter="data")
    tar.unlink()
    sealed = root / "data" / "sealed"
    if sealed.exists():  # defensive: delete without reading
        shutil.rmtree(sealed)
    # The committed governance/ (which profile the team made active, their change log) is project state,
    # not part of the software: the scratch copy starts as a fresh install (app settings default v1.0
    # active, empty change log) so this test never depends on the team's active profile.
    gov = root / "governance"
    if gov.exists():
        shutil.rmtree(gov)
    # profile v1.0 pinned as the copy's default (the real default is v1.1 since D-073): this test changes v1.0
    app = root / "config" / "app_settings_v1.0.yaml"
    app.write_text(re.sub(r"(?m)^default_profile:.*$", "default_profile: config/profile_bis_credit_v1.0.yaml",
                          app.read_text(encoding="utf-8"), count=1), encoding="utf-8")
    # The suite's scratch accounts settings (conftest, AEGIS_ACCOUNTS_SETTINGS) come from the WORKING TREE
    # and name its roles file (roles_v1.1.yaml since D-088). Before that file is committed, HEAD lacks it:
    # copy the missing accounts/roles settings files so the archived server can read the roles (QA gate 16 Dec).
    for pattern in ("roles_v*.yaml", "accounts_settings_v*.yaml"):
        for f in (PROJECT_ROOT / "config").glob(pattern):
            if not (root / "config" / f.name).exists():
                shutil.copy2(f, root / "config" / f.name)
    return root


def test_FR_GOV_03_change_success_on_archive_copy(archive_copy, tmp_path) -> None:
    root = archive_copy
    v10 = root / "config" / "profile_bis_credit_v1.0.yaml"
    v10_bytes = v10.read_bytes()
    assert v10_bytes == (PROJECT_ROOT / "config" / "profile_bis_credit_v1.0.yaml").read_bytes()
    runs_before = {p.name for p in (root / "runs").iterdir()}
    cfg_before = _snapshot(root / "config")
    # versions already in the copy (v1.1 = M5 profile, D-067): each change takes the next free version
    have = sorted(tuple(int(x) for x in f.stem.rsplit("_v", 1)[1].split("."))
                  for f in (root / "config").glob("profile_bis_credit_v*.yaml"))
    nxt = (have[-1][0], have[-1][1] + 1)
    new1, new2 = f"{nxt[0]}.{nxt[1]}", f"{nxt[0]}.{nxt[1] + 1}"
    script = tmp_path / "qa_scripts" / "b6_change.py"
    script.parent.mkdir()
    script.write_text(ARCHIVE_SCRIPT, encoding="utf-8")
    out = tmp_path / "result.json"
    env = {k: v for k, v in os.environ.items() if k not in ("AEGIS_APP_SETTINGS", "AEGIS_RUNS_DIR", "PYTHONPATH")}
    p = subprocess.run([sys.executable, str(script), str(root), str(out)], cwd=root, env=env,
                       capture_output=True, text=True, timeout=900)
    assert p.returncode == 0, p.stderr[-3000:]
    res = _json(out)
    assert Path(res["api_file"]).is_relative_to(root.resolve()), "the archive copy's api was not used"
    # change 1: activated after non-regression PASS
    assert res["post1"][0] == 202
    j1 = res["job1"]
    assert j1["status"] == "COMPLETED", j1
    rec1 = j1["result"]
    assert rec1["param"] == "detection.robust_z.threshold" and rec1["old_value"] == 3.5 and rec1["new_value"] == 4.0
    # V2 (D-076): the request never activates and has no approver; the requester's own approval is refused
    assert rec1["old_version"] == "1.0" and rec1["new_version"] == new1 and rec1["approved_by"] is None
    assert rec1["requested_by"] == "qa.tester@example.com"
    assert rec1["new_file"] == f"config/profile_bis_credit_v{new1}.yaml"
    assert rec1["non_regression"]["result"] == "PASS", rec1["non_regression"]
    assert rec1["activated"] is False and rec1["ok"] is True
    assert res["active_after_request"] is None or new1 not in res["active_after_request"]
    assert res["self_approve"] == 403
    assert res["approve1"][0] == 200 and f"version {new1} is now active" in res["approve1"][1]["message"], res["approve1"]
    assert j1["message"] == rec1["message"]
    v11 = root / "config" / f"profile_bis_credit_v{new1}.yaml"
    assert v11.is_file() and hashlib.sha256(v11.read_bytes()).hexdigest() == rec1["new_file_sha256"]
    y11 = _yaml(v11)
    assert y11["detection"]["robust_z"]["threshold"] == 4.0 and y11["profile"]["version"] == new1
    assert y11["profile"]["previous_version"] == "1.0"
    assert (root / rec1["archived_copy"]).read_bytes() == v10_bytes
    log1 = res["log_after_1"].splitlines()
    assert len(log1) == 1 and json.loads(log1[0])["change_id"] == rec1["change_id"]
    appr = (root / "governance" / "change_approvals.jsonl").read_text(encoding="utf-8").splitlines()
    assert [(json.loads(x)["decision"], json.loads(x)["by"]) for x in appr] == [("approved", "qa.b6.approver@example.com")]
    assert json.loads(res["active_after_1"].splitlines()[-1])["version"] == new1
    # change 2: not activated (activate=false) -> v1.2 exists, active stays 1.1
    j2 = res["job2"]
    assert res["post2"][0] == 202 and j2["status"] == "COMPLETED", j2
    rec2 = j2["result"]
    assert rec2["old_version"] == new1 and rec2["new_version"] == new2 and rec2["activated"] is False
    assert res["log_after_2"].startswith(res["log_after_1"]), "change_log.jsonl rewritten (not append-only)"
    assert len(res["log_after_2"].splitlines()) == 2
    assert res["active_after_2"] == res["active_after_1"], "activate=false still activated"
    assert [x["change_id"] for x in res["changes"]] == [rec2["change_id"], rec1["change_id"]], "not newest first"
    act = [v["version"] for v in res["profiles_after"]["versions"] if v["active"]]
    assert act == [new1]
    assert sorted(v["version"] for v in res["profiles_after"]["versions"]) == \
        sorted([f"{a}.{b}" for a, b in have] + [new1, new2])
    # roll back to 1.0 -> appended, nothing edited
    assert res["rollback"][0] == 200 and res["rollback"][1]["message"] == "Version 1.0 is now active."
    assert res["active_after_rb"].startswith(res["active_after_2"])
    assert len(res["active_after_rb"].splitlines()) == len(res["active_after_2"].splitlines()) + 1
    assert [v["version"] for v in res["profiles_rb"]["versions"] if v["active"]] == ["1.0"]
    # nothing overwritten in config/: only two new files
    cfg_after = _snapshot(root / "config")
    assert {k: v for k, v in cfg_after.items() if k in cfg_before} == cfg_before
    assert sorted(set(cfg_after) - set(cfg_before)) == [f"profile_bis_credit_v{new1}.yaml", f"profile_bis_credit_v{new2}.yaml"]
    assert v10.read_bytes() == v10_bytes
    new_runs = {p.name for p in (root / "runs").iterdir()} - runs_before
    assert len(new_runs) == 4, f"expected 2 non-regression runs per change, got {sorted(new_runs)}"


# =========================================================================== Filtered CSV
FILTERS = [
    {"severity": "High"}, {"method": "M2"}, {"status": "New"}, {"country": "FR,DE"}, {"q": "spike"},
    {"period_from": "2015-Q1", "period_to": "2019-Q4"}, {"severity": "Medium", "method": "M4"},
    {"series": "CREDIT"}, {"reason": "POINT_SPIKE"},
]


@pytest.mark.parametrize("run_id", OFFICIAL)
@pytest.mark.parametrize("flt", FILTERS, ids=lambda f: "&".join(f"{k}={v}" for k, v in f.items()))
def test_D055_filtered_csv_rows_equal_filtered_list(client, run_id, flt) -> None:
    lst = client.get(f"/api/runs/{run_id}/alerts", params=flt)
    assert lst.status_code == 200, lst.text
    ids = [a["alert_id"] for a in lst.json()["alerts"]]
    assert lst.json()["filtered"] == len(ids)
    r = client.get(f"/api/runs/{run_id}/alerts.csv", params=flt)
    assert r.status_code == 200, r.text
    assert f'filename="{run_id}_alerts_filtered.csv"' in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert "current_decision" in rows[0] if rows else True
    assert len(rows) == len(ids), f"{flt}: csv {len(rows)} rows, list {len(ids)}"
    assert sorted(x["alert_id"] for x in rows) == sorted(ids)


def test_D055_unfiltered_csv_and_bad_filter(client) -> None:
    r = client.get(f"/api/runs/{TEST_ID}/alerts.csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == 82 and f'filename="{TEST_ID}_alerts.csv"' in r.headers["content-disposition"]
    bad = client.get(f"/api/runs/{TEST_ID}/alerts.csv?severity=Huge")
    assert bad.status_code == 422 and bad.json()["fields"][0]["field"] == "severity"
