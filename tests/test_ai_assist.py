"""AI suggestion for reviewers (D-070; docs/API.md §13; owner: pipeline-engineer).

The Anthropic client is ALWAYS mocked (api.assist.make_client is replaced): the real API is never called.
The settings file used here is a temporary copy whose secrets_file points to a temporary FAKE file, and
ANTHROPIC_API_KEY is removed from the environment, so the real secrets.local.env is never read.
Every write goes to a private copy of the reference run (AEGIS_RUNS_DIR); the real runs/ is checked unchanged.
"""
from __future__ import annotations

import hashlib
import json
import logging
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from conftest import PROJECT_ROOT, QA_EMAIL, sign_in

fastapi_testclient = pytest.importorskip("fastapi.testclient")
anthropic = pytest.importorskip("anthropic")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261214-152919-reference-539c"
FAKE_KEY = "sk-ant-FAKE-test-key-0123456789abcdef"
SETTINGS = PROJECT_ROOT / "config" / "ai_assist_settings_v1.0.yaml"

pytestmark = pytest.mark.skipif(not (RUNS / REF_ID).is_dir(), reason="reference run not present")


def _snapshot(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


@pytest.fixture(scope="module")
def real_before():
    return _snapshot(RUNS / REF_ID)


def _settings_file(tmp: Path, **over) -> Path:
    doc = yaml.safe_load(SETTINGS.read_text(encoding="utf-8"))
    doc["ai_assist_settings"]["secrets_file"] = str(tmp / "fake_secrets.env")
    doc["ai_assist_settings"].update(over)
    p = tmp / "ai_settings.yaml"
    p.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return p


class FakeClient:
    """Stands in for anthropic.Anthropic: records the call, returns or raises what the test sets."""

    def __init__(self, answer=None, stop_reason="end_turn", raise_exc=None):
        self.calls: list[dict] = []
        self.answer, self.stop_reason, self.raise_exc = answer, stop_reason, raise_exc
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        if self.raise_exc is not None:
            raise self.raise_exc
        text = self.answer if isinstance(self.answer, str) else json.dumps(self.answer)
        d = {"id": "msg_fake", "type": "message", "role": "assistant", "model": kw["model"],
             "stop_reason": self.stop_reason, "content": [{"type": "text", "text": text}],
             "usage": {"input_tokens": 1234, "output_tokens": 210}}
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason=self.stop_reason,
                               usage=SimpleNamespace(to_dict=lambda: dict(d["usage"])), model=kw["model"],
                               _request_id="req_fake_001", to_dict=lambda: d)


GOOD = {"suggested_status": "Expected movement",
        "reason_draft": "The jump in 2020-Q2 matches the start of the pandemic, when GDP fell sharply.",
        "feedback_label": None, "confidence": "medium",
        "what_to_check": ["Check the BIS release notes for 2020-Q2", "Compare with other countries"]}


@pytest.fixture
def env(tmp_path, monkeypatch, real_before):
    runs = tmp_path / "pe_ai_runs"
    runs.mkdir()
    shutil.copytree(RUNS / REF_ID, runs / REF_ID)
    for k in ("AEGIS_APP_SETTINGS", "AEGIS_PUBLIC_MODE", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "fake_secrets.env").write_text(f"# fake\nANTHROPIC_API_KEY={FAKE_KEY}\n", encoding="utf-8")
    monkeypatch.setenv("AEGIS_AI_ASSIST_SETTINGS", str(_settings_file(tmp_path)))
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    from api import assist
    from api.main import app

    fake = FakeClient(GOOD)
    seen_keys: list[str] = []

    def make_client(api_key, s):
        seen_keys.append(api_key)
        return fake

    monkeypatch.setattr(assist, "make_client", make_client)
    with TestClient(app, raise_server_exceptions=False) as c:
        sign_in(c)
        yield SimpleNamespace(c=c, runs=runs, run=runs / REF_ID, fake=fake, keys=seen_keys, tmp=tmp_path,
                              assist=assist, monkeypatch=monkeypatch)
    assert _snapshot(RUNS / REF_ID) == real_before, "real runs/ was changed"


def _alert(env, i=0) -> str:
    return json.loads((env.run / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"][i]["alert_id"]


def _suggest(env, aid):
    return env.c.post(f"/api/runs/{REF_ID}/alerts/{aid}/suggest")


def _log(env) -> list[dict]:
    p = env.run / "ai_suggestions.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.is_file() else []


def _decision(aid, status, reason, **over):
    d = {"alert_id": aid, "status": status, "reason": reason, "role": "reviewer"}
    d.update({"Confirmed anomaly": {"proposed_action": "Ask the data owner"},
              "Expected movement": {"why_valid": "Known event"},
              "False positive": {"feedback_label": "method_limitation"},
              "Deferred": {"information_needed": "Source note", "follow_up_owner": "qa-owner",
                           "target_review_date": (datetime.now() + timedelta(days=3)).date().isoformat()}}[status])
    d.update(over)
    return d


# --------------------------------------------------------------------------- status
def test_status_available_with_key_from_secrets_file(env) -> None:
    r = env.c.get("/api/assist/status")
    assert r.status_code == 200
    assert r.json() == {"available": True, "provider": "anthropic", "model": "claude-opus-5-5", "reason_if_not": None}


def test_status_missing_key(env) -> None:
    (env.tmp / "fake_secrets.env").unlink()
    assert env.c.get("/api/assist/status").json()["reason_if_not"] == "The AI assistant is not set up on this computer."
    r = _suggest(env, _alert(env))
    assert (r.status_code, r.json()) == (503, {"detail": "The AI assistant is not set up on this computer."})
    assert env.fake.calls == []


def test_env_variable_wins_over_secrets_file(env) -> None:
    env.monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-FAKE-from-env")
    assert _suggest(env, _alert(env)).status_code == 200
    assert env.keys == ["sk-ant-FAKE-from-env"]


@pytest.mark.parametrize("provider,msg", [("off", "The AI assistant is switched off in the settings."),
                                          ("local", "A local AI model is not available in this version.")])
def test_status_provider_off_or_local(env, provider, msg) -> None:
    env.monkeypatch.setenv("AEGIS_AI_ASSIST_SETTINGS", str(_settings_file(env.tmp, provider=provider)))
    body = env.c.get("/api/assist/status").json()
    assert body["available"] is False and body["reason_if_not"] == msg
    assert _suggest(env, _alert(env)).json() == {"detail": msg}


def test_public_mode_off(env) -> None:
    from api import public_mode

    env.monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    env.monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: False)
    env.monkeypatch.setattr(public_mode, "host_allowed", lambda h, s: True)
    off = "The AI assistant is switched off on the online demo."
    body = env.c.get("/api/assist/status").json()
    assert body["available"] is False and body["reason_if_not"] == off
    aid = _alert(env)
    r = _suggest(env, aid)  # refused before the editing lock and before sign-in
    assert (r.status_code, r.json()) == (403, {"detail": off})
    r = env.c.post(f"/api/runs/{REF_ID}/alerts/{aid}/suggest/AI-x/outcome", json={"outcome": "rejected"})
    assert (r.status_code, r.json()) == (403, {"detail": off})
    with pytest.raises(env.assist.AssistError) as ei:
        env.assist.suggest(env.run, aid, QA_EMAIL, public=True)
    assert ei.value.status == 403
    assert env.fake.calls == [] and _log(env) == []


def test_sign_in_required(env) -> None:
    from api.main import app

    aid = _alert(env)
    with TestClient(app, raise_server_exceptions=False) as anon:
        r = anon.post(f"/api/runs/{REF_ID}/alerts/{aid}/suggest")
        assert (r.status_code, r.json()) == (401, {"detail": "Please sign in with your email first."})
        r = anon.post(f"/api/runs/{REF_ID}/alerts/{aid}/suggest/AI-x/outcome", json={"outcome": "rejected"})
        assert r.status_code == 401
    assert env.fake.calls == []


# --------------------------------------------------------------------------- the call and the log
def test_suggest_ok_request_shape_and_log(env) -> None:
    aid = _alert(env)
    r = _suggest(env, aid)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["suggestion_id"].startswith("AI-") and b["alert_id"] == aid
    assert {k: b[k] for k in GOOD} == GOOD
    assert b["label"] == "AI suggestion – you decide"
    kw = env.fake.calls[0]
    assert kw["model"] == "claude-opus-5-5" and kw["max_tokens"] == 16000
    assert kw["output_config"]["effort"] == "low"
    assert kw["output_config"]["format"]["type"] == "json_schema"
    sch = kw["output_config"]["format"]["schema"]
    assert sch["properties"]["suggested_status"]["enum"] == ["Confirmed anomaly", "Expected movement",
                                                             "False positive", "Deferred"]
    assert "thinking" not in kw and kw["betas"] == ["server-side-fallback-2026-07-01"] and kw["fallbacks"] == "default"
    assert kw["messages"][-1]["role"] == "user" and len(kw["messages"]) == 1  # no prefill
    assert "possible issue, never a confirmed error" in kw["system"]
    assert aid in kw["messages"][0]["content"] and QA_EMAIL not in json.dumps(kw)  # no person data sent
    (rec,) = _log(env)
    assert rec["suggestion_id"] == b["suggestion_id"] and rec["by"] == QA_EMAIL and rec["ok"] is True
    assert rec["request"]["messages"] == kw["messages"] and rec["request"]["system"] == kw["system"]
    assert rec["prompt_version"] == "ai-assist-prompt v1.0" and rec["provider"] == "anthropic"
    assert rec["request_id"] == "req_fake_001" and rec["usage"] == {"input_tokens": 1234, "output_tokens": 210}
    assert rec["raw_answer"]["content"][0]["text"] == json.dumps(GOOD) and rec["suggestion"] == GOOD


def test_unknown_alert_404(env) -> None:
    r = _suggest(env, "NO-SUCH-ALERT")
    assert (r.status_code, r.json()) == (404, {"detail": "No alert with the ID NO-SUCH-ALERT in this check."})


def test_log_is_append_only(env) -> None:
    aid = _alert(env)
    _suggest(env, aid)
    first = (env.run / "ai_suggestions.jsonl").read_bytes()
    _suggest(env, _alert(env, 1))
    second = (env.run / "ai_suggestions.jsonl").read_bytes()
    assert second.startswith(first) and len(second.splitlines()) == 2


@pytest.mark.parametrize("stop,msg", [
    ("refusal", "The AI did not make a suggestion for this alert. Please decide yourself."),
    ("max_tokens", "The AI answer was cut off before it was complete. Please try again or decide yourself.")])
def test_refusal_and_cut_off(env, stop, msg) -> None:
    env.fake.stop_reason = stop
    r = _suggest(env, _alert(env))
    assert (r.status_code, r.json()) == (502, {"detail": msg})
    (rec,) = _log(env)
    assert rec["ok"] is False and rec["stop_reason"] == stop and rec["error"] == msg


INVALID = "The AI answer could not be used (it did not follow the expected form). Please try again or decide yourself."


@pytest.mark.parametrize("answer", [
    "not json at all",
    {**GOOD, "suggested_status": "New"},
    {**GOOD, "suggested_status": "Definitely an error"},
    {**GOOD, "reason_draft": "word " * 61},
    {**GOOD, "reason_draft": "  "},
    {**GOOD, "suggested_status": "False positive", "feedback_label": "not_a_label"},
    {**GOOD, "confidence": "certain"},
    {**GOOD, "what_to_check": ["a", "b", "c", "d"]},
    {**GOOD, "what_to_check": ["x " * 21]},
    {**GOOD, "extra": 1},
    {k: v for k, v in GOOD.items() if k != "confidence"},
])
def test_invalid_answers_refused_cleanly(env, answer) -> None:
    env.fake.answer = answer
    r = _suggest(env, _alert(env))
    assert (r.status_code, r.json()) == (502, {"detail": INVALID})
    (rec,) = _log(env)
    assert rec["ok"] is False and rec["problems"] and rec["suggestion"] is None


def test_feedback_label_dropped_when_not_false_positive(env) -> None:
    env.fake.answer = {**GOOD, "feedback_label": "other"}
    assert _suggest(env, _alert(env)).json()["feedback_label"] is None


def _http_error(cls, code):
    import httpx2

    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls(f"error mentioning {FAKE_KEY}", response=httpx2.Response(code, request=req), body=None)


def test_sdk_errors_give_plain_messages(env) -> None:
    import httpx2

    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    cases = [(_http_error(anthropic.AuthenticationError, 401), 503, "The AI assistant key was not accepted. Ask the team to check it."),
             (_http_error(anthropic.NotFoundError, 404), 503, "The AI model named in the settings is not available."),
             (_http_error(anthropic.RateLimitError, 429), 503, "The AI assistant is busy. Please try again in a minute."),
             (_http_error(anthropic.InternalServerError, 500), 502, "The AI service had a problem. Please try again later."),
             (anthropic.APITimeoutError(req), 504, "The AI assistant took too long to answer. Please try again."),
             (anthropic.APIConnectionError(request=req), 503,
              "The AI assistant could not be reached. Please check the internet connection.")]
    for exc, code, msg in cases:
        env.fake.raise_exc = exc
        r = _suggest(env, _alert(env))
        assert (r.status_code, r.json()) == (code, {"detail": msg})
    assert len(_log(env)) == len(cases) and all(not x["ok"] for x in _log(env))


# --------------------------------------------------------------------------- outcomes and RV-03
def test_outcome_derived_when_decision_saved(env) -> None:
    a0, a1, a2 = _alert(env, 0), _alert(env, 1), _alert(env, 2)
    for a in (a0, a1, a2):
        assert _suggest(env, a).status_code == 200
    r = env.c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(a0, "Expected movement", "  " + GOOD["reason_draft"]))
    assert r.status_code == 201 and r.json()["ai_outcome"]["outcome"] == "accepted_unchanged"
    r = env.c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(a1, "Expected movement", "My own words."))
    assert r.json()["ai_outcome"]["outcome"] == "edited"
    r = env.c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(a2, "Confirmed anomaly", "Looks wrong."))
    assert r.json()["ai_outcome"]["outcome"] == "rejected"
    # a later decision on the same alert does not add a second outcome
    r = env.c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(a0, "Deferred", "Need the source note."))
    assert r.status_code == 201 and r.json()["ai_outcome"] is None
    s = env.c.get(f"/api/runs/{REF_ID}/assist/summary").json()
    assert (s["suggestions"], s["decided_after_suggestion"], s["accepted_unchanged"], s["edited"], s["rejected"]) \
        == (3, 3, 1, 1, 1)
    assert s["accepted_unchanged_pct"] == 33.3 and s["threshold_pct"] == 80.0 and s["status"] == "OK"


def test_derive_outcome_rules(env) -> None:
    d = env.assist.derive_outcome
    fp = {**GOOD, "suggested_status": "False positive", "feedback_label": "other"}
    assert d(fp, {"status": "False positive", "reason": GOOD["reason_draft"], "feedback_label": "other"}) == "accepted_unchanged"
    assert d(fp, {"status": "False positive", "reason": GOOD["reason_draft"], "feedback_label": "data_revision"}) == "edited"
    assert d(GOOD, {"status": "Deferred", "reason": GOOD["reason_draft"]}) == "rejected"


def test_manual_outcome_endpoint(env) -> None:
    aid = _alert(env)
    sid = _suggest(env, aid).json()["suggestion_id"]
    url = f"/api/runs/{REF_ID}/alerts/{aid}/suggest/{sid}/outcome"
    assert env.c.post(url, json={"outcome": "maybe"}).json() == {
        "detail": "Please choose one of: accepted_unchanged, edited, rejected."}
    r = env.c.post(url, json={"outcome": "rejected"})
    assert r.status_code == 201 and r.json()["outcome"] == "rejected" and r.json()["by"] == QA_EMAIL
    r = env.c.post(url, json={"outcome": "rejected"})
    assert (r.status_code, r.json()) == (409, {"detail": "An outcome is already recorded for this AI suggestion."})
    r = env.c.post(f"/api/runs/{REF_ID}/alerts/{aid}/suggest/AI-nope/outcome", json={"outcome": "rejected"})
    assert r.status_code == 404
    # the decision saved afterwards does not overwrite the manual outcome
    r = env.c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(aid, "Expected movement", GOOD["reason_draft"]))
    assert r.json()["ai_outcome"] is None


def test_rv03_maths_and_alert_threshold(env) -> None:
    ids = [_alert(env, i) for i in range(5)]
    for a in ids:
        _suggest(env, a)
    for a in ids[:4]:  # 4 of 5 accepted unchanged = 80% -> ALERT (threshold 80, inclusive)
        env.c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(a, "Expected movement", GOOD["reason_draft"]))
    env.c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(ids[4], "Deferred", "x"))
    s = env.c.get(f"/api/runs/{REF_ID}/assist/summary").json()
    assert (s["decided_after_suggestion"], s["accepted_unchanged"], s["accepted_unchanged_pct"], s["status"]) \
        == (5, 4, 80.0, "ALERT")
    assert env.c.get(f"/api/runs/{REF_ID}/reviews").json()["ai_assist"]["status"] == "ALERT"
    assert env.c.get(f"/api/runs/{REF_ID}/evidence").json()["ai_assist"]["status"] == "ALERT"


def test_summary_without_ai_use(env) -> None:
    s = env.c.get(f"/api/runs/{REF_ID}/assist/summary").json()
    assert s["suggestions"] == 0 and s["accepted_unchanged_pct"] is None and s["status"] == "OK"
    assert s["log_file"] is None and s["in_latest_evidence"] is None


# --------------------------------------------------------------------------- evidence, replay, secrets
def test_new_evidence_version_lists_ai_log_and_alerts_unchanged(env) -> None:
    alerts_before = (env.run / "stage4_alerts.json").read_bytes()
    aid = _alert(env)
    _suggest(env, aid)
    env.c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(aid, "Expected movement", GOOD["reason_draft"]))
    assert env.c.get(f"/api/runs/{REF_ID}/assist/summary").json()["in_latest_evidence"] is False
    r = env.c.post(f"/api/runs/{REF_ID}/close-review", json={"role": "reviewer"})
    assert r.status_code == 200, r.text
    evs = sorted(env.run.glob("evidence_v*"), key=lambda p: int(p.name.split("_v")[1]))
    files = json.loads((evs[-1] / "manifest.json").read_text(encoding="utf-8"))["files"]
    entry = next(f for f in files if f["path"] == "ai_suggestions.jsonl")
    assert entry["sha256"] == hashlib.sha256((env.run / "ai_suggestions.jsonl").read_bytes()).hexdigest()
    assert env.c.get(f"/api/runs/{REF_ID}/assist/summary").json()["in_latest_evidence"] is True
    assert (env.run / "stage4_alerts.json").read_bytes() == alerts_before


def test_api_key_never_returned_logged_or_written(env, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    bodies = [env.c.get("/api/assist/status").text]
    aid = _alert(env)
    bodies.append(_suggest(env, aid).text)
    env.fake.raise_exc = _http_error(anthropic.AuthenticationError, 401)  # the error text contains the key
    bodies.append(_suggest(env, aid).text)
    env.fake.raise_exc = None
    bodies.append(env.c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(aid, "Deferred", "x")).text)
    bodies.append(env.c.get(f"/api/runs/{REF_ID}/assist/summary").text)
    bodies.append(env.c.get(f"/api/runs/{REF_ID}/files/ai_suggestions.jsonl").text)
    env.c.post(f"/api/runs/{REF_ID}/close-review", json={"role": "reviewer"})
    assert env.keys and all(k == FAKE_KEY for k in env.keys)  # the key reached the (fake) client only
    assert not any(FAKE_KEY in b for b in bodies)
    assert FAKE_KEY not in caplog.text
    for p in env.run.rglob("*"):
        if p.is_file():
            assert FAKE_KEY.encode() not in p.read_bytes(), p
