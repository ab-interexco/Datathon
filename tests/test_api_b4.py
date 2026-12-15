"""Web API tests – batch B4 "You decide" (docs/API.md §5; owner: qa-tester).

FR-REV-01 (statuses), FR-REV-02 / RV-01 (incomplete decision refused for every status, messages
verbatim, mapped to fields), FR-REV-03 (append-only versions), FR-REV-04 (close review -> new evidence
version, earlier version byte-identical, verify intact on both), FR-REV-06 (feedback export),
FR-UI-11 (only a reviewer saves / closes: 403), decisions D-043, D-049, D-050 (client decided_at
ignored), D-051.

SAFETY: every write goes to a private tmp copy of the official runs (AEGIS_RUNS_DIR). The real runs/
folder is checked unchanged. data/sealed is never read; freeze/evaluate are never called.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import pytest

from conftest import PROJECT_ROOT, QA_EMAIL, sign_in

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261214-152919-reference-539c"
TEST_ID = "RUN-20261214-152922-test-592b"
OFFICIAL = {REF_ID: 61, TEST_ID: 82}
CHOOSABLE = ["Confirmed anomaly", "Expected movement", "False positive", "Deferred"]
EXTRA = {"Confirmed anomaly": ["proposed_action"], "Expected movement": ["why_valid"],
         "False positive": ["feedback_label"],
         "Deferred": ["information_needed", "follow_up_owner", "target_review_date"]}
FEEDBACK = ["threshold_too_low", "genuine_economic_event", "data_revision", "method_limitation", "other"]

pytestmark = pytest.mark.skipif(not all((RUNS / r).is_dir() for r in OFFICIAL),
                                reason="official runs not present")


# --------------------------------------------------------------------------- fixtures / helpers
def _snapshot(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


@pytest.fixture(scope="module")
def real_runs_before():
    return {rid: _snapshot(RUNS / rid) for rid in OFFICIAL}


@pytest.fixture
def env(tmp_path, monkeypatch, real_runs_before):
    """(runs copy, client) – a private copy per test, so decisions never leak between tests."""
    runs = tmp_path / "qa_b4_runs"
    runs.mkdir()
    for rid in OFFICIAL:
        shutil.copytree(RUNS / rid, runs / rid)
    monkeypatch.delenv("AEGIS_APP_SETTINGS", raising=False)
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        yield runs, sign_in(c)
    for rid in OFFICIAL:
        assert _snapshot(RUNS / rid) == real_runs_before[rid], f"real runs/{rid} was changed"


def _json(path: Path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def alert_ids(run_id: str) -> list[str]:
    return [a["alert_id"] for a in _json(RUNS / run_id / "stage4_alerts.json")["alerts"]]


def complete(alert_id: str, status: str, **over) -> dict:
    tomorrow = (datetime.now() + timedelta(days=3)).date().isoformat()
    d = {"alert_id": alert_id, "status": status, "reviewer_id": "qa-b4", "reason": "QA reason",
         "role": "reviewer"}
    d.update({"Confirmed anomaly": {"proposed_action": "Ask the data owner"},
              "Expected movement": {"why_valid": "Known event"},
              "False positive": {"feedback_label": "method_limitation"},
              "Deferred": {"information_needed": "Source note", "follow_up_owner": "qa-owner",
                           "target_review_date": tomorrow}}[status])
    d.update(over)
    return d


def post(c, run_id: str, body: dict):
    return c.post(f"/api/runs/{run_id}/reviews", json=body)


def reviews_bytes(runs: Path, run_id: str) -> bytes:
    p = runs / run_id / "reviews.jsonl"
    return p.read_bytes() if p.is_file() else b""


def expected_messages(decision: dict, run_dir: Path) -> list[str]:
    """What aegis itself says about this decision (the API must return exactly these)."""
    from aegis.pipeline.review import validate_decision, run_profile

    d = {k: v for k, v in decision.items() if k not in ("role", "decided_at") and v not in (None, "")}
    d["reviewer_id"] = QA_EMAIL  # D-065: the API always fills the signed-in email
    return validate_decision(d, run_profile(run_dir))


# --------------------------------------------------------------------------- rules
@pytest.mark.parametrize("with_run", [False, True])
def test_FR_REV_01_review_rules_as_stored(env, with_run) -> None:
    from aegis.pipeline import review as rv

    _, c = env
    r = c.get("/api/review-rules", params={"run_id": REF_ID} if with_run else None)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["statuses"] == ["New", *CHOOSABLE] and b["automatic_status"] == "New"
    assert b["choosable_statuses"] == CHOOSABLE
    assert b["common_required"] == list(rv.COMMON_REQUIRED) == ["reviewer_id", "reason"]
    for s in CHOOSABLE:
        assert b["extra_by_status"][s] == list(rv.STATUS_REQUIRED[s]) == EXTRA[s]
        assert b["required_by_status"][s] == ["reviewer_id", "reason", *EXTRA[s]]
    assert b["field_labels"] == rv.FIELD_LABELS
    assert b["feedback_labels"] == FEEDBACK
    assert b["deciding_role"] == "Reviewer"
    assert {x["id"] for x in b["controls"]} == {"RV-01", "RV-02"}
    assert all(x["name"] and x["on_failure"] for x in b["controls"])


def test_FR_REV_01_review_rules_unknown_run_404(env) -> None:
    _, c = env
    r = c.get("/api/review-rules", params={"run_id": "RUN-19990101-000000-test-0000"})
    assert r.status_code == 404 and isinstance(r.json()["detail"], str)


# --------------------------------------------------------------------------- refusals (RV-01)
@pytest.mark.parametrize("status", CHOOSABLE)
def test_FR_REV_02_incomplete_decision_refused_for_every_status(env, status) -> None:
    runs, c = env
    aid = alert_ids(REF_ID)[0]
    run_dir = runs / REF_ID
    full = complete(aid, status)
    required = ["reason", *EXTRA[status]]  # D-065: reviewer_id comes from the sign-in, never from the body
    # each required field missing alone (absent, empty, blank) -> 422, that field named, nothing written
    for f in required:
        for missing_as in ("absent", "", "   "):
            body = dict(full)
            if missing_as == "absent":
                body.pop(f)
            else:
                body[f] = missing_as
            r = post(c, REF_ID, body)
            assert r.status_code == 422, (status, f, missing_as, r.text)
            b = r.json()
            assert b["detail"] == "The decision was not saved. Please complete or correct the fields shown."
            assert b["errors"] == expected_messages(body, run_dir), (status, f)
            assert [x["field"] for x in b["fields"]] == [f], (status, f, b["fields"])
            assert [x["message"] for x in b["fields"]] == b["errors"]
    # only alert + status -> every required field listed, each mapped to its own field
    r = post(c, REF_ID, {"alert_id": aid, "status": status, "role": "reviewer"})
    assert r.status_code == 422
    b = r.json()
    assert b["errors"] == expected_messages({"alert_id": aid, "status": status}, run_dir)
    assert sorted(x["field"] for x in b["fields"]) == sorted(required)
    assert reviews_bytes(runs, REF_ID) == b"", "a refused decision was written"
    assert c.get(f"/api/runs/{REF_ID}/alerts/{aid}").json()["review"]["current_status"] == "New"


@pytest.mark.parametrize("change,field", [
    ({"status": None}, "status"),
    ({"status": "New"}, "status"),
    ({"status": "Approved"}, "status"),
    ({"alert_id": "AN03-XX-CREDIT-2016Q1-M2"}, "alert_id"),
    ({"alert_id": None}, "alert_id"),
    ({"feedback_label": "Method limit"}, "feedback_label"),
    ({"target_review_date": "15/01/2027"}, "target_review_date"),
    ({"target_review_date": "2020-01-01"}, "target_review_date"),
    ({"run_id": TEST_ID}, "run_id"),
    ({"colour": "red"}, None),
])
def test_FR_REV_02_wrong_values_mapped_to_their_field(env, change, field) -> None:
    runs, c = env
    aid = alert_ids(REF_ID)[1]
    base_status = "Deferred" if "target_review_date" in change else "False positive"
    body = complete(aid, base_status)
    body.update(change)
    if body.get("status") in (None, "New", "Approved"):
        pass
    r = post(c, REF_ID, body)
    assert r.status_code == 422, r.text
    b = r.json()
    assert field in [x["field"] for x in b["fields"]], b["fields"]
    if change != {"alert_id": "AN03-XX-CREDIT-2016Q1-M2"} and "run_id" not in change:
        assert b["errors"] == expected_messages(body, runs / REF_ID)
    assert all(isinstance(m, str) and m for m in b["errors"])
    assert "Traceback" not in r.text
    assert reviews_bytes(runs, REF_ID) == b""


def test_FR_REV_02_non_text_value_is_plain_422(env) -> None:
    runs, c = env
    body = complete(alert_ids(REF_ID)[0], "Confirmed anomaly", reason=123)
    r = post(c, REF_ID, body)
    assert r.status_code == 422 and "Traceback" not in r.text
    assert isinstance(r.json()["detail"], str)
    assert reviews_bytes(runs, REF_ID) == b""
    r = c.post(f"/api/runs/{REF_ID}/reviews", content=b"not json", headers={"content-type": "application/json"})
    assert r.status_code == 422 and "Traceback" not in r.text


# --------------------------------------------------------------------------- role (FR-UI-11 -> V2 D-076)
# Only an account holding the reviewer role (permissions reviews.decide / reviews.close) saves decisions
# or closes the review; the body "role" is ignored.
DECIDE_REFUSED = "Your role does not allow you to save a decision on an alert. Ask an administrator if you need it."
CLOSE_REFUSED = "Your role does not allow you to close the review of a check. Ask an administrator if you need it."


@pytest.mark.parametrize("roles", [["viewer"], ["analyst"], ["approver"], ["analyst", "approver"]])
def test_FR_UI_11_only_a_reviewer_saves(env, roles) -> None:
    runs, _c = env
    from api.main import app

    c = sign_in(TestClient(app, raise_server_exceptions=False), "qa.notreviewer@example.com", roles=roles)
    body = complete(alert_ids(REF_ID)[0], "Expected movement", role="reviewer")
    r = post(c, REF_ID, body)
    assert r.status_code == 403, (roles, r.status_code)
    assert r.json() == {"detail": DECIDE_REFUSED}
    assert reviews_bytes(runs, REF_ID) == b""
    r = c.post(f"/api/runs/{REF_ID}/close-review", json={"closed_by": "qa", "role": "reviewer"})
    assert r.status_code == 403 and r.json()["detail"] == CLOSE_REFUSED
    assert not (runs / REF_ID / "evidence_v2").exists()


@pytest.mark.parametrize("role", ["reviewer", "Reviewer", "Business reviewer", " REVIEWER "])
def test_FR_UI_11_reviewer_role_names_accepted(env, role) -> None:
    _, c = env
    r = post(c, REF_ID, complete(alert_ids(REF_ID)[0], "Expected movement", role=role))
    assert r.status_code == 201, r.text


# --------------------------------------------------------------------------- saving (FR-REV-03)
def test_FR_REV_03_versions_are_appended_never_rewritten(env) -> None:
    runs, c = env
    aid = alert_ids(TEST_ID)[2]
    r1 = post(c, TEST_ID, complete(aid, "Deferred"))
    assert r1.status_code == 201, r1.text
    d1 = r1.json()["decision"]
    assert d1["version"] == 1 and d1["status"] == "Deferred" and d1["alert_id"] == aid
    assert d1["run_id"] == TEST_ID and d1["reviewer_id"] == QA_EMAIL  # D-065: client reviewer_id ignored
    assert r1.json()["progress"] == {"total": 82, "decided": 1, "open": 81, "all_decided": False}
    first = reviews_bytes(runs, TEST_ID)
    r2 = post(c, TEST_ID, complete(aid, "Confirmed anomaly", reviewer_id="qa-b4-second"))
    assert r2.status_code == 201
    assert r2.json()["decision"]["version"] == 2
    after = reviews_bytes(runs, TEST_ID)
    assert after.startswith(first) and len(after) > len(first), "reviews.jsonl was rewritten"
    lines = [json.loads(x) for x in after.decode("utf-8").splitlines() if x.strip()]
    assert [(x["alert_id"], x["version"], x["status"]) for x in lines] == \
        [(aid, 1, "Deferred"), (aid, 2, "Confirmed anomaly")]
    # GET views
    h = c.get(f"/api/runs/{TEST_ID}/alerts/{quote(aid, safe='')}/reviews").json()
    assert h["current_status"] == "Confirmed anomaly" and [x["version"] for x in h["history"]] == [1, 2]
    assert h["latest"]["version"] == 2 and h["history"][0]["status"] == "Deferred"
    rv = c.get(f"/api/runs/{TEST_ID}/reviews").json()
    assert len(rv["decisions"]) == 2 and rv["latest"][aid]["version"] == 2
    assert rv["current_status"][aid] == "Confirmed anomaly"
    assert len(rv["current_status"]) == 82
    assert rv["counts"]["decided"] == 1 and rv["counts"]["decisions_recorded"] == 2
    assert rv["counts"]["total"] == 82 and rv["evidence_versions"] == [1]
    lst = c.get(f"/api/runs/{TEST_ID}/alerts", params={"status": "Confirmed anomaly"}).json()
    assert [x["alert_id"] for x in lst["alerts"]] == [aid]
    assert c.get(f"/api/runs/{TEST_ID}/alerts/{aid}/reviews".replace(aid, "nope")).status_code == 404


def test_D_050_client_decided_at_is_ignored_and_alias_target_date(env) -> None:
    runs, c = env
    aid = alert_ids(REF_ID)[4]
    body = complete(aid, "Deferred", decided_at="2020-01-01T00:00:00+01:00")
    body["target_date"] = body.pop("target_review_date")
    t0 = datetime.now(timezone.utc)
    r = post(c, REF_ID, body)
    assert r.status_code == 201, r.text
    d = r.json()["decision"]
    assert d["decided_at"] != "2020-01-01T00:00:00+01:00"
    ts = datetime.fromisoformat(d["decided_at"])
    assert ts.tzinfo is not None and abs((ts - t0).total_seconds()) < 120
    assert d["target_review_date"] == body["target_date"]
    stored = json.loads(reviews_bytes(runs, REF_ID).decode("utf-8").splitlines()[0])
    assert stored["decided_at"] == d["decided_at"]
    # a client 'version' cannot choose the version number either
    r = post(c, REF_ID, complete(aid, "Expected movement", version=7))
    assert r.status_code == 201 and r.json()["decision"]["version"] == 2


def test_FR_REV_03_parallel_saves_get_distinct_versions(env) -> None:
    runs, c = env
    aid = alert_ids(REF_ID)[5]
    out: list = []

    def go(i):
        out.append(post(c, REF_ID, complete(aid, "Expected movement", reason=f"parallel {i}")))

    ts = [threading.Thread(target=go, args=(i,)) for i in range(6)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert all(r.status_code == 201 for r in out), [r.text for r in out if r.status_code != 201]
    assert sorted(r.json()["decision"]["version"] for r in out) == [1, 2, 3, 4, 5, 6]
    lines = [json.loads(x) for x in reviews_bytes(runs, REF_ID).decode("utf-8").splitlines() if x.strip()]
    assert sorted(x["version"] for x in lines) == [1, 2, 3, 4, 5, 6]


# --------------------------------------------------------------------------- close review (FR-REV-04)
def test_FR_REV_04_close_review_makes_v2_and_keeps_v1(env) -> None:
    from aegis.evidence.verify import verify

    runs, c = env
    run_dir = runs / REF_ID
    v1_before = _snapshot(run_dir / "evidence_v1")
    ids = alert_ids(REF_ID)
    statuses = CHOOSABLE * (len(ids) // 4 + 1)
    for i, aid in enumerate(ids):
        r = post(c, REF_ID, complete(aid, statuses[i]))
        assert r.status_code == 201, (aid, r.text)
    prog = r.json()["progress"]
    assert prog == {"total": 61, "decided": 61, "open": 0, "all_decided": True}
    # refusals first: no reviewer role -> nothing built (V2 D-076: roles of the account; closed_by is the
    # signed-in email, never asked)
    from api.main import app

    viewer = sign_in(TestClient(app, raise_server_exceptions=False), "qa.viewer@example.com", roles=["viewer"])
    r = viewer.post(f"/api/runs/{REF_ID}/close-review", json={"closed_by": "  ", "role": "reviewer"})
    assert r.status_code == 403
    assert not (run_dir / "evidence_v2").exists()
    r = c.post(f"/api/runs/{REF_ID}/close-review", json={"closed_by": "qa-closer", "role": "reviewer"})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["previous_version"] == 1 and b["evidence_version"] == 2
    assert b["status"] == "COMPLETE" and b["completion_pct"] >= 95 and b["blockers"] == []
    assert b["closed_by"] == QA_EMAIL and b["progress"]["all_decided"] is True
    assert b["run_id"] == REF_ID and b["an08_alert_id"] is None
    assert (run_dir / "evidence_v2" / "manifest.json").is_file()
    assert _snapshot(run_dir / "evidence_v1") == v1_before, "evidence v1 changed when v2 was built"
    comp2 = _json(run_dir / "evidence_v2" / "completeness.json")
    assert comp2["status"] == "COMPLETE" and comp2["sections"]["review"]["denominator"] > 0
    assert comp2["sections"]["review"]["missing"] == 0
    for k in (1, 2):
        v = verify(run_dir, k)
        assert v["intact"] is True, (k, v["message"])
        api = c.post(f"/api/runs/{REF_ID}/verify", json={"version": k}).json()
        assert api["intact"] is True and api["version"] == k
    rv = c.get(f"/api/runs/{REF_ID}/reviews").json()
    assert rv["evidence_versions"] == [1, 2]
    detail = c.get(f"/api/runs/{REF_ID}").json()
    assert detail["evidence"]["version"] == 2
    # closing again: a new version 3, v1 and v2 kept (nothing overwritten)
    v2_before = _snapshot(run_dir / "evidence_v2")
    r = c.post(f"/api/runs/{REF_ID}/close-review", json={"closed_by": "qa-closer", "role": "Reviewer"})
    assert r.status_code == 200 and r.json()["evidence_version"] == 3 and r.json()["previous_version"] == 2
    assert _snapshot(run_dir / "evidence_v2") == v2_before and _snapshot(run_dir / "evidence_v1") == v1_before
    # closed_by is not stored in the evidence (D-049)
    assert "qa-closer" not in (run_dir / "evidence_v2" / "manifest.json").read_text(encoding="utf-8")


def test_FR_REV_06_feedback_csv(env) -> None:
    _, c = env
    ids = alert_ids(REF_ID)
    assert post(c, REF_ID, complete(ids[0], "False positive")).status_code == 201
    assert post(c, REF_ID, complete(ids[1], "Expected movement")).status_code == 201
    r = c.get(f"/api/runs/{REF_ID}/feedback.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert f'{REF_ID}_feedback.csv' in r.headers["content-disposition"]
    lines = r.text.strip().splitlines()
    assert lines[0].split(",")[:4] == ["alert_id", "method", "status", "feedback_label"]
    assert any(ids[0] in x and "method_limitation" in x for x in lines[1:])


def test_FR_REV_unknown_run_404_for_every_review_endpoint(env) -> None:
    _, c = env
    bad = "RUN-19990101-000000-test-0000"
    assert c.get(f"/api/runs/{bad}/reviews").status_code == 404
    assert post(c, bad, complete("x", "Expected movement")).status_code == 404
    assert c.post(f"/api/runs/{bad}/close-review", json={"closed_by": "qa", "role": "reviewer"}).status_code == 404
    assert c.get(f"/api/runs/{bad}/feedback.csv").status_code == 404
