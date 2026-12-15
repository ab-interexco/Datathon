"""QA re-check of the AI reviewer assistant (D-070, D-071; docs/API.md section 13). Owner: qa-tester.

Complements tests/test_ai_assist.py (pipeline-engineer). Same safety rules:
- the Anthropic client is ALWAYS mocked (api.assist.make_client replaced): the real API is never called;
- the settings are a temporary copy whose secrets_file is a temporary FAKE file, and ANTHROPIC_API_KEY is
  removed from the environment, so the real secrets.local.env is never opened;
- every write goes to a private copy of ONE official run (AEGIS_RUNS_DIR -> tmp); the real run is
  fingerprinted before and after.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import shutil
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import PROJECT_ROOT, QA_EMAIL, sign_in
from test_ai_assist import GOOD, FakeClient, _decision, _settings_file

fastapi_testclient = pytest.importorskip("fastapi.testclient")
anthropic = pytest.importorskip("anthropic")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261214-152919-reference-539c"
FAKE_KEY = "sk-ant-QAFAKE-not-a-real-key-000000"
KEY_RE = re.compile(rb"sk-ant", re.IGNORECASE)
INVALID = "The AI answer could not be used (it did not follow the expected form). Please try again or decide yourself."

pytestmark = pytest.mark.skipif(not (RUNS / REF_ID).is_dir(), reason="official reference run not present")


def _snapshot(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


@pytest.fixture(scope="module")
def real_before():
    return _snapshot(RUNS / REF_ID)


@pytest.fixture
def ai(tmp_path, monkeypatch, real_before):
    runs = tmp_path / "qa_ai_runs"
    runs.mkdir()
    shutil.copytree(RUNS / REF_ID, runs / REF_ID)
    for k in ("AEGIS_APP_SETTINGS", "AEGIS_PUBLIC_MODE", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "fake_secrets.env").write_text(f"ANTHROPIC_API_KEY={FAKE_KEY}\n", encoding="utf-8")
    monkeypatch.setenv("AEGIS_AI_ASSIST_SETTINGS", str(_settings_file(tmp_path)))
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    from api import assist
    from api.main import app

    fake = FakeClient(GOOD)
    monkeypatch.setattr(assist, "make_client", lambda api_key, s: fake)
    with TestClient(app, raise_server_exceptions=False) as c:
        sign_in(c)
        yield SimpleNamespace(c=c, run=runs / REF_ID, fake=fake, tmp=tmp_path, assist=assist, mp=monkeypatch)
    assert _snapshot(RUNS / REF_ID) == real_before, "the real official run was changed"


def _alerts(ai) -> list[str]:
    return [a["alert_id"] for a in json.loads((ai.run / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"]]


def _suggest(ai, aid):
    return ai.c.post(f"/api/runs/{REF_ID}/alerts/{aid}/suggest")


def _save(ai, body):
    return ai.c.post(f"/api/runs/{REF_ID}/reviews", json=body)


def _log(ai) -> list[dict]:
    p = ai.run / "ai_suggestions.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.is_file() else []


# --------------------------------------------------------------------------- status reasons
def test_D070_status_sdk_missing_and_settings_unreadable(ai) -> None:
    ai.mp.setattr(ai.assist, "_sdk", lambda: None)
    st = ai.c.get("/api/assist/status").json()
    assert st["available"] is False and st["reason_if_not"] == "The AI assistant is not installed on this computer."
    r = _suggest(ai, _alerts(ai)[0])
    assert (r.status_code, r.json()["detail"]) == (503, "The AI assistant is not installed on this computer.")
    ai.mp.undo()  # back to the plain environment, then break the settings file
    ai.mp.setenv("AEGIS_RUNS_DIR", str(ai.run.parent))
    ai.mp.setattr(ai.assist, "make_client", lambda api_key, s: ai.fake)
    bad = ai.tmp / "broken_ai.yaml"
    bad.write_text("ai_assist_settings: [not, a, mapping]\n", encoding="utf-8")
    ai.mp.setenv("AEGIS_AI_ASSIST_SETTINGS", str(bad))
    st = ai.c.get("/api/assist/status").json()
    assert st == {"available": False, "provider": None, "model": None,
                  "reason_if_not": "The AI assistant settings could not be read."}
    assert ai.c.get(f"/api/runs/{REF_ID}/assist/summary").status_code == 503
    rv = ai.c.get(f"/api/runs/{REF_ID}/reviews")
    assert rv.status_code == 200 and rv.json()["ai_assist"] is None  # the review screen still works
    assert ai.fake.calls == []


def test_D070_status_never_shows_key(ai) -> None:
    body = ai.c.get("/api/assist/status").content
    assert not KEY_RE.search(body)


def test_D070_public_mode_refused_even_with_editing_cookie(ai) -> None:
    from api import public_mode

    ai.mp.setenv("AEGIS_PUBLIC_MODE", "1")
    ai.mp.setattr(public_mode, "forbidden_folders_present", lambda s: False)
    ai.mp.setattr(public_mode, "host_allowed", lambda h, s: True)
    ai.mp.setattr(public_mode, "can_edit", lambda request, s: True)  # editing unlocked: still refused
    off = "The AI assistant is switched off on the online demo."
    aid = _alerts(ai)[0]
    for url in (f"/api/runs/{REF_ID}/alerts/{aid}/suggest",
                f"/api/runs/{REF_ID}/alerts/{aid}/suggest/AI-20261215-000000-00000000/outcome"):
        r = ai.c.post(url, json={"outcome": "rejected"})
        assert (r.status_code, r.json()) == (403, {"detail": off}), url
    assert ai.c.get("/api/assist/status").json()["reason_if_not"] == off
    assert ai.fake.calls == [] and _log(ai) == []


# --------------------------------------------------------------------------- strict answer check
@pytest.mark.parametrize("answer", [
    "", "[]", "null", json.dumps({**GOOD, "what_to_check": "Check the release notes"}),
    json.dumps({**GOOD, "reason_draft": 42}), json.dumps({**GOOD, "confidence": None}),
    json.dumps({**GOOD, "suggested_status": "Open"}),  # Open is not a decision a person can choose
])
def test_D070_strict_schema_more_bad_answers(ai, answer) -> None:
    ai.fake.answer = answer
    r = _suggest(ai, _alerts(ai)[0])
    assert (r.status_code, r.json()) == (502, {"detail": INVALID})
    (rec,) = _log(ai)
    assert rec["ok"] is False and rec["error"] == INVALID and rec["problems"]


def test_D070_failed_call_gets_no_outcome(ai) -> None:
    aid = _alerts(ai)[0]
    ai.fake.stop_reason = "refusal"
    assert _suggest(ai, aid).status_code == 502
    r = _save(ai, _decision(aid, "Expected movement", GOOD["reason_draft"]))
    assert r.status_code == 201 and r.json()["ai_outcome"] is None
    s = ai.c.get(f"/api/runs/{REF_ID}/assist/summary").json()
    assert (s["suggestions"], s["failed_calls"], s["decided_after_suggestion"]) == (0, 1, 0)


# --------------------------------------------------------------------------- outcomes
def test_D070_ai_suggestion_id_in_decision_body_refused(ai) -> None:
    aid = _alerts(ai)[0]
    sid = _suggest(ai, aid).json()["suggestion_id"]
    r = _save(ai, {**_decision(aid, "Expected movement", GOOD["reason_draft"]), "ai_suggestion_id": sid})
    assert r.status_code == 422 and "ai_suggestion_id" in r.text and "Unknown field" in r.text
    assert [x["type"] for x in _log(ai)] == ["suggestion"]  # nothing derived from a refused decision


def test_D070_ignore_then_save_counts_rejected_once(ai) -> None:
    aid = _alerts(ai)[0]
    sid = _suggest(ai, aid).json()["suggestion_id"]
    url = f"/api/runs/{REF_ID}/alerts/{aid}/suggest/{sid}/outcome"
    r = ai.c.post(url, json={"outcome": "rejected"})  # what "Ignore" sends
    assert r.status_code == 201 and r.json()["source"] == "set by the reviewer"
    r = _save(ai, _decision(aid, "Expected movement", GOOD["reason_draft"]))
    assert r.status_code == 201 and r.json()["ai_outcome"] is None
    s = ai.c.get(f"/api/runs/{REF_ID}/assist/summary").json()
    assert (s["decided_after_suggestion"], s["accepted_unchanged"], s["rejected"]) == (1, 0, 1)


def test_D070_derived_outcome_then_manual_outcome_409(ai) -> None:
    aid = _alerts(ai)[0]
    sid = _suggest(ai, aid).json()["suggestion_id"]
    r = _save(ai, _decision(aid, "Expected movement", GOOD["reason_draft"]))
    out = r.json()["ai_outcome"]
    assert out["outcome"] == "accepted_unchanged" and out["suggestion_id"] == sid
    assert out["decision_version"] == r.json()["decision"]["version"] and out["by"] == QA_EMAIL
    for value in ("rejected", "edited", "accepted_unchanged"):
        r = ai.c.post(f"/api/runs/{REF_ID}/alerts/{aid}/suggest/{sid}/outcome", json={"outcome": value})
        assert (r.status_code, r.json()) == (409, {"detail": "An outcome is already recorded for this AI suggestion."})
    assert [x["type"] for x in _log(ai)] == ["suggestion", "outcome"]


def test_D070_outcome_of_other_alert_404(ai) -> None:
    a0, a1 = _alerts(ai)[:2]
    sid = _suggest(ai, a0).json()["suggestion_id"]
    r = ai.c.post(f"/api/runs/{REF_ID}/alerts/{a1}/suggest/{sid}/outcome", json={"outcome": "rejected"})
    assert r.status_code == 404


def test_D070_false_positive_label_edit_and_latest_suggestion_wins(ai) -> None:
    aid = _alerts(ai)[0]
    ai.fake.answer = {**GOOD, "suggested_status": "False positive", "feedback_label": "method_limitation"}
    first = _suggest(ai, aid).json()["suggestion_id"]
    second = _suggest(ai, aid).json()["suggestion_id"]
    r = _save(ai, _decision(aid, "False positive", GOOD["reason_draft"], feedback_label="other"))
    assert r.json()["ai_outcome"]["outcome"] == "edited" and r.json()["ai_outcome"]["suggestion_id"] == second
    assert first != second


def test_D070_reason_spaces_ignored_but_words_matter(ai) -> None:
    a0, a1 = _alerts(ai)[:2]
    _suggest(ai, a0)
    _suggest(ai, a1)
    spaced = "  " + GOOD["reason_draft"].replace(" ", "   ") + "\n"
    assert _save(ai, _decision(a0, "Expected movement", spaced)).json()["ai_outcome"]["outcome"] == "accepted_unchanged"
    changed = GOOD["reason_draft"].rstrip(".")
    assert _save(ai, _decision(a1, "Expected movement", changed)).json()["ai_outcome"]["outcome"] == "edited"


# --------------------------------------------------------------------------- RV-03 maths
@pytest.mark.parametrize("accepted,total,pct,status", [(3, 4, 75.0, "OK"), (4, 5, 80.0, "ALERT"),
                                                       (5, 5, 100.0, "ALERT"), (0, 2, 0.0, "OK"),
                                                       (7, 9, 77.8, "OK")])
def test_RV03_share_and_threshold(ai, accepted, total, pct, status) -> None:
    ids = _alerts(ai)[:total]
    for i, a in enumerate(ids):
        assert _suggest(ai, a).status_code == 200
        reason = GOOD["reason_draft"] if i < accepted else "Different words from the reviewer."
        assert _save(ai, _decision(a, "Expected movement", reason)).status_code == 201
    s = ai.c.get(f"/api/runs/{REF_ID}/assist/summary").json()
    assert (s["control_id"], s["suggestions"], s["decided_after_suggestion"], s["accepted_unchanged"],
            s["edited"], s["accepted_unchanged_pct"], s["threshold_pct"], s["status"]) == \
        ("RV-03", total, total, accepted, total - accepted, pct, 80.0, status)


def test_RV03_threshold_comes_from_settings(ai) -> None:
    ai.mp.setenv("AEGIS_AI_ASSIST_SETTINGS", str(_settings_file(ai.tmp, rv03_accept_unchanged_threshold_pct=50)))
    a0, a1 = _alerts(ai)[:2]
    for a, reason in ((a0, GOOD["reason_draft"]), (a1, "Other words.")):
        _suggest(ai, a)
        _save(ai, _decision(a, "Expected movement", reason))
    s = ai.c.get(f"/api/runs/{REF_ID}/assist/summary").json()
    assert (s["accepted_unchanged_pct"], s["threshold_pct"], s["status"]) == (50.0, 50.0, "ALERT")


# --------------------------------------------------------------------------- D-071 evidence + secrets
def test_D071_verify_intact_after_more_ai_calls_after_close_review(ai) -> None:
    ids = _alerts(ai)[:3]
    _suggest(ai, ids[0])
    _save(ai, _decision(ids[0], "Expected movement", GOOD["reason_draft"]))
    r = ai.c.post(f"/api/runs/{REF_ID}/close-review", json={"role": "reviewer"})
    assert r.status_code == 200, r.text
    log_after_close = (ai.run / "ai_suggestions.jsonl").read_bytes()
    latest = max(int(p.name.split("_v")[1]) for p in ai.run.glob("evidence_v*"))
    assert ai.c.get(f"/api/runs/{REF_ID}/assist/summary").json()["in_latest_evidence"] is True
    # more AI activity after the close: suggestion, failed call, manual outcome, derived outcome
    sid = _suggest(ai, ids[1]).json()["suggestion_id"]
    ai.c.post(f"/api/runs/{REF_ID}/alerts/{ids[1]}/suggest/{sid}/outcome", json={"outcome": "rejected"})
    ai.fake.stop_reason = "max_tokens"
    assert _suggest(ai, ids[2]).status_code == 502
    ai.fake.stop_reason = "end_turn"
    _suggest(ai, ids[2])
    _save(ai, _decision(ids[2], "Deferred", "Need the source note."))
    grown = (ai.run / "ai_suggestions.jsonl").read_bytes()
    assert grown.startswith(log_after_close) and len(grown) > len(log_after_close)  # append-only
    for v in range(1, latest + 1):
        res = ai.c.post(f"/api/runs/{REF_ID}/verify", json={"version": v}).json()
        assert res.get("intact") is True or res.get("status") in ("INTACT", "OK"), (v, res)
    assert ai.c.get(f"/api/runs/{REF_ID}/assist/summary").json()["in_latest_evidence"] is False
    # a second close lists the grown log with its new fingerprint and still verifies
    assert ai.c.post(f"/api/runs/{REF_ID}/close-review", json={"role": "reviewer"}).status_code == 200
    assert ai.c.get(f"/api/runs/{REF_ID}/assist/summary").json()["in_latest_evidence"] is True
    res = ai.c.post(f"/api/runs/{REF_ID}/verify", json={}).json()
    assert res.get("intact") is True or res.get("status") in ("INTACT", "OK"), res


def test_D071_rewritten_ai_log_breaks_verify(ai) -> None:
    aid = _alerts(ai)[0]
    _suggest(ai, aid)
    assert ai.c.post(f"/api/runs/{REF_ID}/close-review", json={"role": "reviewer"}).status_code == 200
    p = ai.run / "ai_suggestions.jsonl"
    p.write_bytes(p.read_bytes().replace(b"Expected movement", b"Confirmed anomaly"))  # history rewritten
    res = ai.c.post(f"/api/runs/{REF_ID}/verify", json={}).json()
    assert not (res.get("intact") is True or res.get("status") in ("INTACT", "OK")), res


def test_D070_no_key_in_answers_logs_run_files_or_zip(ai, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    import httpx2

    ids = _alerts(ai)[:2]
    bodies = [ai.c.get("/api/assist/status").content, _suggest(ai, ids[0]).content]
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    for exc in (anthropic.AuthenticationError(f"bad key {FAKE_KEY}", response=httpx2.Response(401, request=req), body=None),
                anthropic.APIConnectionError(message=f"cannot connect with {FAKE_KEY}", request=req)):
        ai.fake.raise_exc = exc
        bodies.append(_suggest(ai, ids[1]).content)
    ai.fake.raise_exc = None
    bodies.append(_save(ai, _decision(ids[0], "Expected movement", GOOD["reason_draft"])).content)
    bodies.append(ai.c.post(f"/api/runs/{REF_ID}/close-review", json={"role": "reviewer"}).content)
    for path in ("assist/summary", "reviews", "evidence", "files/ai_suggestions.jsonl"):
        bodies.append(ai.c.get(f"/api/runs/{REF_ID}/{path}").content)
    latest = max(int(p.name.split("_v")[1]) for p in ai.run.glob("evidence_v*"))
    z = ai.c.get(f"/api/runs/{REF_ID}/evidence/{latest}/download?include=manifest")
    assert z.status_code == 200
    with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
        names = zf.namelist()
        assert "ai_suggestions.jsonl" in [n.rsplit("/", 1)[-1] for n in names], names
        for n in names:
            assert not KEY_RE.search(zf.read(n)), n
    for b in bodies:
        assert not KEY_RE.search(b), b[:300]
    assert "sk-ant" not in caplog.text.lower()
    for p in ai.run.rglob("*"):
        if p.is_file():
            assert not KEY_RE.search(p.read_bytes()), p


def test_D070_prompt_has_no_person_data_even_after_decisions(ai) -> None:
    aid = _alerts(ai)[0]
    body = _decision(aid, "Deferred", "Waiting for the source note.")
    body["follow_up_owner"] = "qa.owner@example.com"
    assert _save(ai, body).status_code == 201
    assert _suggest(ai, aid).status_code == 200
    sent = json.dumps(ai.fake.calls[-1], ensure_ascii=False)
    assert "Waiting for the source note." in sent  # the earlier decision is given as context
    assert QA_EMAIL not in sent and "qa.owner@example.com" not in sent
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}", sent), "an email address was sent to the AI"


def test_D23_unexpected_client_error_plain_logged_and_no_key(ai, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    aid = _alerts(ai)[0]
    ai.fake.raise_exc = TypeError(f"create() got an unexpected keyword argument; key {FAKE_KEY}")
    r = _suggest(ai, aid)
    assert (r.status_code, r.json()) == (502, {"detail": "The AI service had a problem. Please try again later."})
    (rec,) = _log(ai)  # "Failed calls are logged too" (docs/API.md section 13)
    assert rec["ok"] is False and rec["error"]
    assert "sk-ant" not in caplog.text.lower()


@pytest.mark.parametrize("where", ["make_client", "unreadable_answer"])
def test_D23_other_unexpected_failures_plain_and_logged(ai, caplog, where) -> None:
    caplog.set_level(logging.DEBUG)
    aid = _alerts(ai)[0]
    if where == "make_client":
        def boom(api_key, s):
            raise RuntimeError(f"client could not start with {FAKE_KEY}")
        ai.mp.setattr(ai.assist, "make_client", boom)
    else:
        class Bad:
            def __getattr__(self, name):
                raise ValueError(f"cannot read {name} {FAKE_KEY}")
        ai.mp.setattr(ai.fake, "_create", lambda **kw: Bad())
        ai.fake.beta.messages.create = ai.fake._create
    r = _suggest(ai, aid)
    assert (r.status_code, r.json()) == (502, {"detail": "The AI service had a problem. Please try again later."})
    (rec,) = _log(ai)
    assert rec["ok"] is False and rec["error"] == "The AI service had a problem. Please try again later."
    assert "sk-ant" not in caplog.text.lower()
    assert not KEY_RE.search((ai.run / "ai_suggestions.jsonl").read_bytes())
    # the decision screen still works after the failure
    assert _save(ai, _decision(aid, "Expected movement", "Own words.")).json()["ai_outcome"] is None
