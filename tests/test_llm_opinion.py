"""Language model opinion on one alert (D-084; docs/API.md §14; owner: pipeline-engineer).

The Ollama server is ALWAYS fake: ``api.model_service.make_transport`` returns an ``httpx.MockTransport``
(see tests/test_model_service.py, whose fixtures are reused here), so the real model is never called.
Every write goes to private copies of official runs (AEGIS_RUNS_DIR); the real runs/ is checked unchanged.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import threading
import time

import pytest

from conftest import PROJECT_ROOT, QA_EMAIL
from test_model_service import (  # noqa: F401 - fixtures used by name
    FAKE_KEY, FAKE_LLM_KEY, LOG, MODELS, REF_ID, RUNS, TAGS, _alerts, _log, _never_the_real_service, _public, env, real_before,
)

httpx = pytest.importorskip("httpx")
TestClient = pytest.importorskip("fastapi.testclient").TestClient

TEST_RUN = "RUN-20261215-145950-test-4bf3"      # official practice-data run (only its run.json/alerts are read)
UNREADABLE = "The model's answer could not be read."
PRACTICE = "The language model is not used on the practice data, so the practice result stays independent."
BUSY = "The language model is already answering a question. Please wait."
KEY_NOT_SET = "The language model key is not set on this server."

# 31 control IDs in the fake /models (the AEGIS 22 + 9 others), as the real service lists 31
IDS31 = ["LD-01", "LD-02", "LD-03", "LD-04", "LD-05", "DQ-01", "DQ-02", "DQ-03", "DQ-04", "DQ-05", "DT-01", "DT-02",
         "DT-03", "DT-04", "EX-01", "RV-01", "RV-02", "RV-03", "EV-01", "EV-02", "EV-03", "EV-04", "GV-01", "GV-02",
         "GV-03", "GV-04", "GV-05", "GV-06", "GV-07", "MO-01", "MO-02"]
MODELS31 = copy.deepcopy(MODELS)
MODELS31["controls"]["labels"] = IDS31
MODELS31["controls"]["count"] = 31

FR = {"control_name": "Divergence par rapport aux pairs", "stage": "Détection", "nature": "Détective",
      "explanation": "La variation du pays s'écarte nettement de celle des pays comparables ce trimestre.",
      "control_id": "DT-04",
      "recommended_action": "Comparer avec les publications nationales et documenter la cause avant de décider."}


def _chat_answer(content: str) -> dict:
    return {"model": "aegis-ministral:v2", "created_at": "2026-12-15T18:00:00Z",
            "message": {"role": "assistant", "content": content}, "done": True, "total_duration": 41_000_000_000}


@pytest.fixture
def llm(env):
    from api import llm_opinion

    llm_opinion._tags_cache.clear()
    with llm_opinion._jobs_lock:
        llm_opinion._jobs.clear()
    env.fake.answers["/aegis/models"] = MODELS31
    env.fake.answers["/api/tags"] = TAGS
    env.fake.answers["/api/chat"] = _chat_answer(json.dumps(FR, ensure_ascii=False))
    env.lo = llm_opinion
    env.pauses = []
    env.monkeypatch.setattr(llm_opinion, "_sleep", env.pauses.append)    # the retry pause, without waiting
    yield env
    assert not llm_opinion._busy.locked(), "the busy lock was not released"


def _m2(env) -> dict:
    return next(a for a in _alerts(env) if a["method"] == "M2")


def _ask(env, aid: str, run_id: str = REF_ID, client=None):
    return (client or env.c).post(f"/api/runs/{run_id}/alerts/{aid}/model-opinion/llm")


def _wait(env, job_id: str, client=None) -> dict:
    for _ in range(200):
        body = (client or env.c).get(f"/api/jobs/{job_id}").json()      # the route the UI polls
        if body["status"] != "RUNNING":
            return body
        time.sleep(0.05)
    raise AssertionError("job did not end")


def _llm_lines(env) -> list[dict]:
    return [r for r in _log(env) if r.get("kind") == "llm"]


def _chats(env) -> list[dict]:
    return [c for c in env.fake.calls if c["path"] == "/api/chat"]


# --------------------------------------------------------------------------- happy path
def test_happy_path_french_answer(llm) -> None:
    a = _m2(llm)
    r = _ask(llm, a["alert_id"])
    assert r.status_code == 202 and set(r.json()) == {"job_id"}
    job = _wait(llm, r.json()["job_id"])
    assert job["status"] == "DONE" and job["kind"] == "llm" and job["alert_id"] == a["alert_id"], job
    out = job["llm"]
    assert job["result"] == {"llm": out}                          # the UI reads "llm" or "result.llm"
    assert llm.c.get(f"/api/model-opinion/llm/jobs/{job['job_id']}").json() == job   # same view on the alias
    for k in ("model", "control_id", "control_name", "stage", "nature", "explanation", "recommended_action",
              "explanation_words", "flags", "agrees_with_aegis", "aegis_control_id", "latency_ms", "asked_by",
              "asked_at"):
        assert k in out, k
    assert out["model"] == "aegis-ministral:v2" and out["digest"] == TAGS["models"][0]["digest"]
    assert out["control_id"] == "DT-04" and out["control_name"] == FR["control_name"]
    assert out["recommended_action"] == FR["recommended_action"] and out["flags"] == []
    assert out["explanation_words"] == len(FR["explanation"].split()) and out["in_catalogue"] is True
    assert out["aegis_control_id"] == a["control_id"] == "DT-01" and out["agrees_with_aegis"] is False
    assert out["asked_by"] == QA_EMAIL and isinstance(out["latency_ms"], float)
    # what was sent: Ollama native chat, no /aegis prefix, only the user message, the key in the header only
    chat = _chats(llm)
    assert len(chat) == 1 and chat[0]["host"] == "ia.blueseatra.com" and chat[0]["key"] == FAKE_LLM_KEY
    body = chat[0]["json"]
    assert body["model"] == "aegis-ministral:v2" and body["stream"] is False and body["keep_alive"] == "30m"
    assert [m["role"] for m in body["messages"]] == ["user"]
    text = body["messages"][0]["content"]
    assert a["period"] in text and a["summary"] in text and f"({a['country']})" in text
    assert text.rstrip().endswith("Which control applies and what should the reviewer do?")
    assert f"Score {a['score']:.2f} against a limit of 3.5" in text
    # logged, and shown as the latest opinion
    rec = _llm_lines(llm)[-1]
    assert rec["ok"] is True and rec["input_text"] == text and rec["raw_answer"] == json.dumps(FR, ensure_ascii=False)
    assert rec["parsed"]["control_id"] == "DT-04" and rec["digest"] == TAGS["models"][0]["digest"]
    assert rec["by"] == QA_EMAIL and rec["model"] == "aegis-ministral:v2" and rec["job_id"] == job["job_id"]
    assert rec["retried"] is False and llm.pauses == []
    latest = llm.c.get(f"/api/runs/{REF_ID}/alerts/{a['alert_id']}/model-opinion/llm").json()
    assert latest["llm_latest"] == out and latest["llm_available"] is True and latest["llm_unavailable_reason"] is None
    full = llm.c.get(f"/api/runs/{REF_ID}/alerts/{a['alert_id']}/model-opinion").json()
    assert full["llm_latest"] == out and full["llm_available"] is True


def test_agrees_when_same_control(llm) -> None:
    llm.fake.answers["/api/chat"] = _chat_answer(json.dumps({**FR, "control_id": "dt-01"}))
    out = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])["llm"]
    assert out["control_id"] == "DT-01" and out["agrees_with_aegis"] is True


def test_fenced_json_is_accepted(llm) -> None:
    llm.fake.answers["/api/chat"] = _chat_answer("```json\n" + json.dumps(FR, ensure_ascii=False) + "\n```")
    job = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    assert job["status"] == "DONE" and job["llm"]["control_id"] == "DT-04"


# --------------------------------------------------------------------------- strict checks
@pytest.mark.parametrize("content", [
    json.dumps({k: v for k, v in FR.items() if k != "recommended_action"}),
    json.dumps({**FR, "stage": 3}),
    "Je pense que le contrôle DT-04 s'applique.",
    "",
])
def test_unreadable_answer_fails_and_raw_text_is_logged(llm, content) -> None:
    llm.fake.answers["/api/chat"] = _chat_answer(content)
    job = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    assert job == {**job, "status": "FAILED", "detail": UNREADABLE} and "llm" not in job
    rec = _llm_lines(llm)[-1]
    assert rec["ok"] is False and rec["error"] == UNREADABLE and rec["raw_answer"] == content and rec["problems"]
    assert llm.c.get(f"/api/runs/{REF_ID}/alerts/{_m2(llm)['alert_id']}/model-opinion/llm").json()["llm_latest"] is None


def test_raw_answer_is_capped_in_the_log(llm) -> None:
    llm.fake.answers["/api/chat"] = _chat_answer("x" * 50_000)
    _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    assert len(_llm_lines(llm)[-1]["raw_answer"]) == 20_000


def test_unknown_control_is_flagged_but_shown(llm) -> None:
    llm.fake.answers["/api/chat"] = _chat_answer(json.dumps({**FR, "control_id": "ZZ-99"}))
    out = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])["llm"]
    assert out["control_id"] == "ZZ-99" and out["flags"] == ["unknown_control"] and out["in_catalogue"] is False


def test_catalogue_unreadable_is_flagged_not_failed(llm) -> None:
    llm.fake.answers["/aegis/models"] = httpx.Response(500)
    out = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])["llm"]
    assert out["flags"] == ["control_not_checked"] and out["in_catalogue"] is None


def test_long_explanation_is_flagged_never_cut(llm) -> None:
    long = " ".join(["mot"] * 95)
    llm.fake.answers["/api/chat"] = _chat_answer(json.dumps({**FR, "explanation": long}))
    out = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])["llm"]
    assert out["flags"] == ["over_80_words"] and out["explanation"] == long and out["explanation_words"] == 95


def test_parse_answer_unit() -> None:
    from api.llm_opinion import parse_answer

    keys = list(FR)
    assert parse_answer(json.dumps(FR), keys) == (FR, [])
    assert parse_answer("```\n" + json.dumps(FR) + "\n```", keys)[0] == FR
    assert parse_answer("Voici la réponse : " + json.dumps(FR) + " Merci.", keys)[0] == FR
    got, problems = parse_answer(json.dumps({"control_id": "DT-01"}), keys)
    assert got is None and "explanation is missing" in problems


# --------------------------------------------------------------------------- who and where
def test_practice_data_run_is_allowed_v13(llm) -> None:
    """D-085 (settings v1.3): the language model also answers on practice-data (test) runs; only the log grows."""
    shutil.copytree(RUNS / TEST_RUN, llm.runs / TEST_RUN)
    aid = json.loads((llm.runs / TEST_RUN / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"][0]["alert_id"]
    latest = llm.c.get(f"/api/runs/{TEST_RUN}/alerts/{aid}/model-opinion/llm").json()
    assert latest["llm_available"] is True and latest["llm_unavailable_reason"] is None
    before = sorted(p.name for p in (llm.runs / TEST_RUN).rglob("*") if p.is_file())
    r = _ask(llm, aid, run_id=TEST_RUN)
    assert r.status_code == 202, r.text
    job = _wait(llm, r.json()["job_id"])
    assert job["status"] == "DONE" and job["llm"]["control_id"] == "DT-04", job
    assert len(_chats(llm)) == 1
    after = sorted(p.name for p in (llm.runs / TEST_RUN).rglob("*") if p.is_file())
    assert sorted(set(after) - set(before)) == ([LOG] if LOG not in before else [])


def test_practice_data_run_is_refused_with_v12(llm) -> None:
    """Settings v1.2 (D-084) still refuse practice-data runs: the old version is kept unchanged."""
    import yaml

    doc = yaml.safe_load((PROJECT_ROOT / "config" / "model_service_settings_v1.2.yaml").read_text(encoding="utf-8"))
    doc["model_service_settings"]["secrets_file"] = str(llm.tmp / "fake_secrets.env")   # as the fixture
    f = llm.tmp / "v12.yaml"
    f.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
    llm.monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS", str(f))
    shutil.copytree(RUNS / TEST_RUN, llm.runs / TEST_RUN)
    aid = json.loads((llm.runs / TEST_RUN / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"][0]["alert_id"]
    r = _ask(llm, aid, run_id=TEST_RUN)
    assert (r.status_code, r.json()) == (403, {"detail": PRACTICE})
    assert _chats(llm) == [] and not (llm.runs / TEST_RUN / LOG).exists()


def test_imported_data_run_is_allowed(llm) -> None:
    imp = "RUN-20261215-145947-imported-0bb2"
    shutil.copytree(llm.run, llm.runs / imp)
    ident = json.loads((llm.runs / imp / "run.json").read_text(encoding="utf-8"))
    (llm.runs / imp / "run.json").write_text(json.dumps({**ident, "dataset": "imported", "run_id": imp}), encoding="utf-8")
    job = _wait(llm, _ask(llm, _m2(llm)["alert_id"], run_id=imp).json()["job_id"])
    assert job["status"] == "DONE"


def test_viewer_is_refused(llm) -> None:
    from conftest import sign_in

    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as viewer:
        sign_in(viewer, "qa.viewer.llm@example.com", roles=["viewer"])
        r = _ask(llm, _m2(llm)["alert_id"], client=viewer)
        assert r.status_code == 403, r.text
    assert _chats(llm) == []


def test_public_mode_allowed_for_permitted_user(llm) -> None:
    _public(llm)
    job = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    assert job["status"] == "DONE"


def test_busy_gives_409(llm) -> None:
    gate, entered = threading.Event(), threading.Event()

    def slow(request):
        entered.set()
        gate.wait(10)
        return httpx.Response(200, json=_chat_answer(json.dumps(FR)))

    llm.fake.answers["/api/chat"] = slow
    first = _ask(llm, _m2(llm)["alert_id"]).json()["job_id"]
    assert entered.wait(5)
    r = _ask(llm, _alerts(llm)[1]["alert_id"])
    assert (r.status_code, r.json()) == (409, {"detail": BUSY})
    st = llm.c.get("/api/model-service/status").json()
    assert st["llm"]["busy"] is True
    running = llm.c.get(f"/api/runs/{REF_ID}/alerts/{_m2(llm)['alert_id']}/model-opinion/llm").json()
    assert running["llm_running_job_id"] == first
    gate.set()
    assert _wait(llm, first)["status"] == "DONE"
    again = _ask(llm, _m2(llm)["alert_id"])                                 # free again
    assert again.status_code == 202 and _wait(llm, again.json()["job_id"])["status"] == "DONE"


@pytest.mark.parametrize("answer,detail", [
    (httpx.ReadTimeout("slow"), "The language model took too long to answer. Please try again."),
    (httpx.ConnectError("down"), "The language model could not be reached. Please try again later."),
    (httpx.Response(401), "The language model server did not accept the access key. Ask the team to check it."),
    (httpx.Response(404, json={"error": "model 'aegis-ministral:v2' not found"}),
     "The language model named in the settings is not on the server."),
    (httpx.Response(500), "The language model server had a problem (HTTP 500). Please try again later."),
])
def test_server_errors_give_plain_messages(llm, answer, detail) -> None:
    llm.fake.answers["/api/chat"] = answer
    job = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    assert job["status"] == "FAILED" and job["detail"] == detail
    assert _llm_lines(llm)[-1]["error"] == detail


# --------------------------------------------------------------------------- keep_alive + one retry
def test_keep_alive_comes_from_settings(llm) -> None:
    from test_model_service import _settings_file

    llm.monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS", str(_settings_file(llm.tmp, llm={"keep_alive": "5m"})))
    _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    assert _chats(llm)[-1]["json"]["keep_alive"] == "5m"


@pytest.mark.parametrize("exc", [httpx.ConnectError("busy"), httpx.RemoteProtocolError("dropped"),
                                 httpx.ConnectTimeout("busy")])
def test_one_retry_after_a_transport_error(llm, exc) -> None:
    seen = []

    def flaky(request):
        seen.append(1)
        if len(seen) == 1:
            raise exc
        return httpx.Response(200, json=_chat_answer(json.dumps(FR, ensure_ascii=False)))

    llm.fake.answers["/api/chat"] = flaky
    job = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    assert job["status"] == "DONE" and job["llm"]["control_id"] == "DT-04"
    assert len(_chats(llm)) == 2 and llm.pauses == [3.0]
    rec = _llm_lines(llm)[-1]
    assert rec["ok"] is True and rec["retried"] is True


def test_only_one_retry_then_plain_message(llm) -> None:
    llm.fake.answers["/api/chat"] = httpx.ConnectError("down")
    job = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    assert job["status"] == "FAILED" and job["detail"] == "The language model could not be reached. Please try again later."
    assert len(_chats(llm)) == 2 and llm.pauses == [3.0]
    rec = _llm_lines(llm)[-1]
    assert rec["ok"] is False and rec["retried"] is True


@pytest.mark.parametrize("answer", [httpx.ReadTimeout("slow"), httpx.Response(401), httpx.Response(403),
                                    httpx.Response(404, json={"error": "no"}), httpx.Response(500),
                                    httpx.Response(503)])
def test_no_retry_on_read_timeout_refused_key_or_http_errors(llm, answer) -> None:
    llm.fake.answers["/api/chat"] = answer
    job = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    assert job["status"] == "FAILED" and len(_chats(llm)) == 1 and llm.pauses == []
    assert _llm_lines(llm)[-1]["retried"] is False


def test_read_timeout_from_settings(llm) -> None:
    s = llm.lo.ms.load_settings()
    with llm.lo._llm_client(s, "k") as c:
        assert c.timeout.read == 150 and str(c.base_url) == "https://ia.blueseatra.com/"


def test_unknown_job_404(llm) -> None:
    assert llm.c.get("/api/model-opinion/llm/jobs/LLM-nope").status_code == 404
    assert llm.c.get("/api/jobs/LLM-nope").status_code == 404


def test_jobs_list_still_lists_check_jobs_only(llm) -> None:
    _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    r = llm.c.get("/api/jobs")
    assert r.status_code == 200 and all(not str(j.get("job_id", "")).startswith("LLM-") for j in r.json())


# --------------------------------------------------------------------------- its own key (MINISTRAL_MODEL_API_KEY)
def _only_service_key(env) -> None:
    (env.tmp / "fake_secrets.env").write_text(f"AEGIS_MODEL_API_KEY={FAKE_KEY}\n", encoding="utf-8")


def test_missing_llm_key_gives_plain_message_and_no_fallback(llm) -> None:
    _only_service_key(llm)
    aid = _m2(llm)["alert_id"]
    st = llm.c.get("/api/model-service/status").json()
    assert st["available"] is True                                   # the model service itself still works
    assert st["llm"]["available"] is False and st["llm"]["reason_if_not"] == KEY_NOT_SET
    r = _ask(llm, aid)
    assert (r.status_code, r.json()) == (503, {"detail": KEY_NOT_SET})
    latest = llm.c.get(f"/api/runs/{REF_ID}/alerts/{aid}/model-opinion/llm").json()
    assert latest["llm_available"] is False and latest["llm_unavailable_reason"] == KEY_NOT_SET
    assert llm.c.get(f"/api/runs/{REF_ID}/alerts/{aid}/model-opinion").json()["llm_unavailable_reason"] == KEY_NOT_SET
    chk = llm.c.get("/api/model-service/status?check=true").json()["check"]["llm"]
    assert chk["reachable"] is False and chk["error"] == KEY_NOT_SET
    assert not any(c["path"].startswith("/api/") for c in llm.fake.calls)   # never sent with the service key
    assert _llm_lines(llm) == []


def test_llm_key_from_env_wins_and_works_without_service_key(llm) -> None:
    (llm.tmp / "fake_secrets.env").write_text("# no keys\n", encoding="utf-8")
    llm.monkeypatch.setenv("MINISTRAL_MODEL_API_KEY", "sk-llm-FAKE-from-env")
    assert llm.c.get("/api/model-service/status").json()["llm"]["available"] is True
    job = _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    assert job["status"] == "DONE" and job["llm"]["in_catalogue"] is None
    assert job["llm"]["flags"] == ["control_not_checked"]
    assert {c["key"] for c in llm.fake.calls} == {"sk-llm-FAKE-from-env"}
    assert all(c["path"].startswith("/api/") for c in llm.fake.calls)     # no /aegis call without its key
    chk = llm.c.get("/api/model-service/status?check=true").json()["check"]
    assert chk["llm"]["reachable"] is True and chk["error"] == "The model service is not set up on this computer (no access key)."


def test_render_yaml_has_the_llm_key_unsynced() -> None:
    import yaml

    text = (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
    env_vars = yaml.safe_load(text)["services"][0]["envVars"]
    keys = [e["key"] for e in env_vars]
    i = keys.index("AEGIS_MODEL_API_KEY")
    assert keys[i + 1] == "MINISTRAL_MODEL_API_KEY" and env_vars[i + 1].get("sync") is False
    assert "value" not in env_vars[i + 1]


# --------------------------------------------------------------------------- status
def test_status_and_check_never_call_chat(llm) -> None:
    st = llm.c.get("/api/model-service/status").json()["llm"]
    assert st["available"] is True and st["model"] == "aegis-ministral:v2"
    chk = llm.c.get("/api/model-service/status?check=true").json()["check"]["llm"]
    assert chk["reachable"] is True and chk["model_present"] is True
    llm.fake.answers["/api/tags"] = {"models": [{"name": "other:latest", "digest": "x"}]}
    llm.lo._tags_cache.clear()
    chk = llm.c.get("/api/model-service/status?check=true").json()["check"]["llm"]
    assert chk["model_present"] is False and chk["error"] == "The language model named in the settings is not on the server."
    assert _chats(llm) == []


# --------------------------------------------------------------------------- log, key, nothing else changes
def test_log_is_append_only_and_latest_wins(llm) -> None:
    aid = _m2(llm)["alert_id"]
    _wait(llm, _ask(llm, aid).json()["job_id"])
    first = (llm.run / LOG).read_bytes()
    llm.fake.answers["/api/chat"] = _chat_answer(json.dumps({**FR, "control_id": "DT-01"}))
    _wait(llm, _ask(llm, aid).json()["job_id"])
    grown = (llm.run / LOG).read_bytes()
    assert grown.startswith(first) and len(grown.splitlines()) == 2
    assert llm.c.get(f"/api/runs/{REF_ID}/alerts/{aid}/model-opinion/llm").json()["llm_latest"]["control_id"] == "DT-01"


def test_key_never_in_answers_or_logs(llm) -> None:
    def echo(request):
        return httpx.Response(200, json=_chat_answer(json.dumps(
            {**FR, "explanation": "clé " + request.headers["X-Api-Key"]})))

    llm.fake.answers["/api/chat"] = echo
    r = _ask(llm, _m2(llm)["alert_id"])
    job = _wait(llm, r.json()["job_id"])
    texts = [r.text, json.dumps(job), llm.c.get("/api/model-service/status?check=true").text,
             llm.c.get(f"/api/runs/{REF_ID}/alerts/{_m2(llm)['alert_id']}/model-opinion/llm").text,
             (llm.run / LOG).read_text(encoding="utf-8")]
    assert all(FAKE_KEY not in t and FAKE_LLM_KEY not in t and "sk-llm" not in t for t in texts)
    assert "[removed]" in job["llm"]["explanation"]
    assert all(c["key"] == FAKE_LLM_KEY for c in _chats(llm))


def test_scores_reviews_and_evidence_unchanged(llm) -> None:
    keep = [p for p in llm.run.rglob("*") if p.is_file() and p.name != LOG]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in keep}
    _wait(llm, _ask(llm, _m2(llm)["alert_id"]).json()["job_id"])
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in keep} == before
    assert sorted(p.name for p in llm.run.iterdir() if p.is_file()) == \
        sorted({p.name for p in keep if p.parent == llm.run} | {LOG})


def test_settings_v13_llm_on_practice_data() -> None:
    import yaml

    s = yaml.safe_load((PROJECT_ROOT / "config" / "model_service_settings_v1.3.yaml").read_text(encoding="utf-8"))
    assert s["model_service_settings"]["version"] == "1.3"
    m = s["model_service_settings"]["llm"]
    assert m["allowed_datasets"] == ["reference", "imported", "test"] and m["practice_datasets"] == []
    v12 = yaml.safe_load((PROJECT_ROOT / "config" / "model_service_settings_v1.2.yaml").read_text(encoding="utf-8"))
    m12 = v12["model_service_settings"]["llm"]
    assert {k: v for k, v in m.items() if k not in ("allowed_datasets", "practice_datasets")} == \
        {k: v for k, v in m12.items() if k not in ("allowed_datasets", "practice_datasets")}


def test_settings_v12_llm_block() -> None:
    import yaml

    s = yaml.safe_load((PROJECT_ROOT / "config" / "model_service_settings_v1.2.yaml").read_text(encoding="utf-8"))
    m = s["model_service_settings"]["llm"]
    assert m["enabled"] is True and m["model"] == "aegis-ministral:v2" and m["chat_path"] == "/api/chat"
    assert m["read_timeout_seconds"] == 150 and m["allowed_datasets"] == ["reference", "imported"]
    assert m["max_explanation_words"] == 80 and m["required_keys"] == list(FR)
    assert "test" not in m["allowed_datasets"] and m["practice_refusal"] == PRACTICE
    assert m["api_key_env"] == "MINISTRAL_MODEL_API_KEY" and m["key_not_set"] == KEY_NOT_SET
    assert m["busy"] == BUSY and m["unreadable"] == UNREADABLE
    assert m["keep_alive"] == "30m" and m["transport_retries"] == 1 and m["transport_retry_pause_seconds"] == 3
    roles = (PROJECT_ROOT / "config" / "roles_v1.1.yaml").read_text(encoding="utf-8")
    assert '"POST /api/runs/{run_id}/alerts/{alert_id:path}/model-opinion/llm": model_opinion.ask' in roles



# --------------------------------------------------------------------------- answer language (D-087)
EN = {"control_name": "Peer divergence", "stage": "Detection", "nature": "Detective",
      "explanation": "The change of this country is far from the change of the other countries in this quarter.",
      "control_id": "DT-04",
      "recommended_action": "Check the national publications and write down the cause before you decide."}
V14 = PROJECT_ROOT / "config" / "model_service_settings_v1.4.yaml"
# the exact English system prompt of the language model's training data (744 bilingual examples)
TRAINING_EN_PROMPT = (
    "You are AEGIS, a banking data quality and governance expert. Official 31-control catalogue: [LD-01:Schema | "
    "LD-02:Types and formats | LD-03:Source integrity | LD-04:Row count | LD-05:Data age | DQ-01:Completeness | "
    "DQ-02:Uniqueness | DQ-03:Validity | DQ-04:Timeliness | DQ-05:Reconciliation | DT-01:Unusual change | "
    "DT-02:Stale series | DT-03:Cross-series consistency | DT-04:Peer divergence | EX-01:Explanation completeness | "
    "RV-01:Review completeness | RV-02:Deferred follow-up | RV-03:Accepted-proposal sampling | "
    "EV-01:Evidence completeness | EV-02:Evidence blockers | EV-03:Integrity re-check | EV-04:Reproduction | "
    "HR-01:Payroll headcount and Human Resources system headcount | HR-02:Joiner and leaver consistency | "
    "HR-03:Personal data minimisation | FIN-01:Trial balance zero-sum | FIN-02:Intercompany reconciliation | "
    "FIN-03:Exchange rate validity | REG-01:Regulatory taxonomy | REG-02:Cross-template consistency | "
    "REG-03:Default value usage]. Classify the input and reply ONLY with a valid JSON object containing exact keys "
    "in this order: control_name, stage, nature, explanation (<= 80 words), control_id, recommended_action.")


def _en_prompt() -> str:
    import yaml

    return yaml.safe_load(V14.read_text(encoding="utf-8"))["model_service_settings"]["llm"]["languages"]["en"]["system_prompt"]


def test_settings_v14_is_v13_plus_languages() -> None:
    import yaml

    v14 = yaml.safe_load(V14.read_text(encoding="utf-8"))["model_service_settings"]
    v13 = yaml.safe_load((PROJECT_ROOT / "config" / "model_service_settings_v1.3.yaml").read_text(encoding="utf-8"))[
        "model_service_settings"]
    assert v14["version"] == "1.4" and v13["version"] == "1.3"
    lg = v14["llm"].pop("languages")
    assert lg["allowed"] == ["fr", "en"] and lg["default"] == "fr"
    assert lg["fr"] == {"system_prompt": None, "user_suffix": ""} and lg["en"]["user_suffix"] == ""   # as in training
    assert lg["en"]["system_prompt"] == TRAINING_EN_PROMPT
    note14, note13 = v14["llm"].pop("note"), v13["llm"].pop("note")
    assert "language of the screen" in note14 and "(in French)" in note13
    assert v14["llm"].pop("practice_refusal") == ("The language model is not used on the validation data (known "
                                                  "issues), so the detection validation stays independent.")
    assert v13["llm"].pop("practice_refusal") == PRACTICE
    assert {k: v for k, v in v14.items() if k != "version"} == {k: v for k, v in v13.items() if k != "version"}


def test_french_request_is_exactly_as_before(llm) -> None:
    a = _m2(llm)
    texts = []
    for kw in ({}, {"json": {"lang": "fr"}}, {"json": {}}, {"params": {"lang": "FR"}}):
        r = llm.c.post(f"/api/runs/{REF_ID}/alerts/{a['alert_id']}/model-opinion/llm", **kw)
        assert r.status_code == 202, (kw, r.text)
        job = _wait(llm, r.json()["job_id"])
        assert job["status"] == "DONE" and job["llm"]["lang"] == "fr" and job["llm"]["flags"] == []
        body = _chats(llm)[-1]["json"]
        assert [m["role"] for m in body["messages"]] == ["user"], kw
        texts.append(body["messages"][0]["content"])
        rec = _llm_lines(llm)[-1]
        assert rec["lang"] == "fr" and rec["system_prompt_sha256"] is None and rec["input_text"] == texts[-1]
    assert len(set(texts)) == 1 and texts[0].rstrip().endswith("Which control applies and what should the reviewer do?")


def test_english_request_sends_the_system_message_and_suffix(llm) -> None:
    import hashlib as _h

    llm.fake.answers["/api/chat"] = _chat_answer(json.dumps(EN))
    a = _m2(llm)
    r = llm.c.post(f"/api/runs/{REF_ID}/alerts/{a['alert_id']}/model-opinion/llm", json={"lang": "en"})
    assert r.status_code == 202, r.text
    job = _wait(llm, r.json()["job_id"])
    out = job["llm"]
    assert job["status"] == "DONE" and out["lang"] == "en" and out["flags"] == [] and out["control_id"] == "DT-04"
    msgs = _chats(llm)[-1]["json"]["messages"]
    assert [m["role"] for m in msgs] == ["system", "user"] and msgs[0]["content"] == _en_prompt()
    assert msgs[0]["content"] == TRAINING_EN_PROMPT
    assert msgs[1]["content"].endswith("Which control applies and what should the reviewer do?")   # no suffix
    rec = _llm_lines(llm)[-1]
    assert rec["lang"] == "en" and rec["input_text"] == msgs[1]["content"]
    assert rec["system_prompt_sha256"] == _h.sha256(_en_prompt().encode("utf-8")).hexdigest()
    # the query form too (body wins when both are given)
    r = llm.c.post(f"/api/runs/{REF_ID}/alerts/{a['alert_id']}/model-opinion/llm", params={"lang": "en"})
    assert _wait(llm, r.json()["job_id"])["llm"]["lang"] == "en"
    r = llm.c.post(f"/api/runs/{REF_ID}/alerts/{a['alert_id']}/model-opinion/llm", params={"lang": "en"},
                   json={"lang": "fr"})
    assert _wait(llm, r.json()["job_id"])["llm"]["lang"] == "fr"


@pytest.mark.parametrize("bad", ["de", "english", "x"])
def test_language_not_allowed_is_422(llm, bad) -> None:
    a = _m2(llm)
    before = len(_log(llm))
    r = llm.c.post(f"/api/runs/{REF_ID}/alerts/{a['alert_id']}/model-opinion/llm", json={"lang": bad})
    assert r.status_code == 422 and r.json() == {"detail": "The answer language must be one of: fr, en."}
    assert _chats(llm) == [] and len(_log(llm)) == before and not llm.lo._busy.locked()


@pytest.mark.parametrize("lang,answer", [("en", FR), ("fr", EN)])
def test_answer_in_the_other_language_is_flagged_not_hidden(llm, lang, answer) -> None:
    llm.fake.answers["/api/chat"] = _chat_answer(json.dumps(answer, ensure_ascii=False))
    r = llm.c.post(f"/api/runs/{REF_ID}/alerts/{_m2(llm)['alert_id']}/model-opinion/llm", json={"lang": lang})
    job = _wait(llm, r.json()["job_id"])
    assert job["status"] == "DONE" and job["llm"]["flags"] == ["language_not_followed"]
    assert job["llm"]["explanation"] == answer["explanation"]
    assert _llm_lines(llm)[-1]["flags"] == ["language_not_followed"]


def test_looks_like_unit() -> None:
    from api.llm_opinion import looks_like

    assert looks_like(FR["explanation"] + " " + FR["recommended_action"]) == "fr"
    assert looks_like(EN["explanation"] + " " + EN["recommended_action"]) == "en"
    assert looks_like("DT-04") is None and looks_like("") is None and looks_like(" ".join(["mot"] * 95)) is None


# --------------------------------------------------------------------------- control names in both languages
@pytest.mark.parametrize("cid,en,fr,st_en,st_fr", [
    ("DT-04", "Peer divergence", "Divergence par rapport aux pairs", "3. Detection", "3. Détection"),
    ("LD-01", "Schema check", "Schéma", "1. Load", "1. Chargement"),
    ("EV-02", "Evidence blockers", "Éléments bloquants", "6. Evidence", "6. Preuves"),
    ("HR-01", "Payroll headcount and Human Resources system headcount",
     "Effectif paie et effectif du système Ressources Humaines",
     None, None),
    ("REG-03", "Default value usage", "Usage des valeurs par défaut", None, None),
    ("FIN-01", "Trial balance zero-sum", "Équilibre de la balance", None, None),
    ("DQ-04", "Timeliness", "Fraîcheur", "2. Quality", "2. Qualité"),
    ("ZZ-99", None, None, None, None),
])
def test_answer_control_names_in_both_languages(llm, cid, en, fr, st_en, st_fr) -> None:
    llm.fake.answers["/api/chat"] = _chat_answer(json.dumps({**FR, "control_id": cid}, ensure_ascii=False))
    a = _m2(llm)
    job = _wait(llm, _ask(llm, a["alert_id"]).json()["job_id"])
    out = job["llm"]
    assert (out["control_name_en"], out["control_name_fr"], out["stage_en"], out["stage_fr"]) == (en, fr, st_en, st_fr)
    assert out["control_name"] == FR["control_name"] and out["stage"] == FR["stage"]          # the model's own words
    assert out["aegis_control_name_fr"] == "Variation inhabituelle"                          # DT-01, the alert's control
    assert out["aegis_control_name_en"] == "Unusual change"
    rec = _llm_lines(llm)[-1]["llm"]                                                         # never written to the log
    assert not {"control_name_en", "control_name_fr", "stage_en", "stage_fr", "aegis_control_name_en",
                "aegis_control_name_fr"} & set(rec)
    latest = llm.c.get(f"/api/runs/{REF_ID}/alerts/{a['alert_id']}/model-opinion/llm").json()["llm_latest"]
    assert latest == out                                                                     # computed when served


def test_old_answer_in_the_log_gets_names_when_served(llm) -> None:
    a = _m2(llm)
    old = {"model": "aegis-ministral:v2", "control_id": "FIN-02", "control_name": "Réconciliation intragroupe",
           "stage": "Contrôle", "aegis_control_id": "DT-01", "flags": []}
    line = {"type": "model_opinion", "kind": "llm", "ok": True, "target": {"alert_id": a["alert_id"]}, "llm": old}
    with open(llm.run / LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    raw = (llm.run / LOG).read_bytes()
    got = llm.c.get(f"/api/runs/{REF_ID}/alerts/{a['alert_id']}/model-opinion/llm").json()["llm_latest"]
    assert got == {**old, "control_name_en": "Intercompany reconciliation", "control_name_fr": "Réconciliation intragroupe",
                   "stage_en": None, "stage_fr": None, "aegis_control_name_en": "Unusual change",
                   "aegis_control_name_fr": "Variation inhabituelle"}
    assert (llm.run / LOG).read_bytes() == raw
