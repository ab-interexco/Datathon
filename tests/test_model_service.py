"""Experimental model opinion from the team's model service (D-074; docs/API.md §14; owner: pipeline-engineer).

The model service is ALWAYS mocked: ``api.model_service.make_transport`` is replaced by an
``httpx.MockTransport`` for every test in this file (autouse), so the real service is never called.
The settings file used is a temporary copy whose secrets_file points to a temporary FAKE file, and
AEGIS_MODEL_API_KEY is removed from the environment, so the real secrets.local.env is never read.
Every write goes to a private copy of an official run (AEGIS_RUNS_DIR); the real runs/ is checked unchanged.
SRS: NFR-01 (settings in config), NFR-06 / FR-EVD-10 (append-only log, verify), rule 5 (information only).
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from conftest import PROJECT_ROOT, QA_EMAIL, sign_in

httpx = pytest.importorskip("httpx")
fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261215-145947-reference-0bb2"          # official reference run, profile v1.1
FAKE_KEY = "sk-model-FAKE-test-key-0123456789abcdef"
FAKE_LLM_KEY = "sk-llm-FAKE-test-key-fedcba9876543210"   # MINISTRAL_MODEL_API_KEY (D-084), a different key
SETTINGS = PROJECT_ROOT / "config" / "model_service_settings_v1.3.yaml"      # active (v1.2 + llm on practice data, D-085)
SETTINGS_V11 = PROJECT_ROOT / "config" / "model_service_settings_v1.1.yaml"  # on in public mode (D-079)
SETTINGS_V10 = PROJECT_ROOT / "config" / "model_service_settings_v1.0.yaml"
LOG = "model_opinions.jsonl"

pytestmark = pytest.mark.skipif(not (RUNS / REF_ID).is_dir(), reason="official reference run not present")


def _snapshot(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


@pytest.fixture(scope="module")
def real_before():
    return _snapshot(RUNS / REF_ID)


def _settings_file(tmp: Path, **over) -> Path:
    doc = yaml.safe_load(SETTINGS.read_text(encoding="utf-8"))
    doc["model_service_settings"]["secrets_file"] = str(tmp / "fake_secrets.env")
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(doc["model_service_settings"].get(k), dict):
            doc["model_service_settings"][k].update(v)
        else:
            doc["model_service_settings"][k] = v
    p = tmp / "model_settings.yaml"
    p.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return p


PLAUS_FEATURES = ["credit_chg_pct", "ratio_chg_pct", "implied_gdp_chg_pct", "credit_z", "ratio_z",
                  "peer_dev_credit", "peer_dev_ratio"]
VOL_FEATURES = ["row_ratio_vs_baseline", "missing_rate_pct", "duplicate_rate_pct", "drift_4q_pct"]
# The real /models shape (connection test by the Lead, 2026-12-15); texts shortened, 2 of 31 controls.
MODELS = {"service": "aegis-models-api", "runtime_device": "cpu",
          "registry": {"created_at": "2026-12-15T13:13:23Z", "gpu_device": "Tesla T4", "random_seed": 42,
                       "models": {"plausibility_xgb_gpu": {"algorithm": "XGBClassifier (cuda)", "validation_macro_f1": 0.8994,
                                                           "file": "plausibility_xgb_gpu_v1.0.joblib"},
                                  "volume_stability_xgb_gpu": {"algorithm": "XGBClassifier (cuda)",
                                                               "validation_macro_f1": 0.9907,
                                                               "file": "volume_stability_xgb_gpu_v1.0.joblib"},
                                  "controls_xlmr_gpu": {"algorithm": "xlm-roberta-base (fp16 GPU fine-tuned)",
                                                        "accuracy": 0.9319, "macro_f1": 0.9316, "top3": 0.9948,
                                                        "dir": "xlmr_controls_ft"},
                                  "controls_tfidf_baseline": {"algorithm": "TF-IDF + LogisticRegression",
                                                              "accuracy": 0.9686, "file": "control_router_v1.0.joblib"}}},
          "plausibility": {"classes": ["Plausible", "Doubtful", "Implausible"], "features": PLAUS_FEATURES},
          "volume_stability": {"classes": ["Stable", "Drifting", "Broken"], "features": VOL_FEATURES},
          "controls": {"count": 31, "labels": ["DQ-01", "DT-01", "GV-07"],
                       "metadata": {"DT-01": {"control_en": "Unusual change (service name)", "control_fr": "Variation inhabituelle",
                                              "stage_en": "Detect", "definition_en": "…", "status_v18": "kept"},
                                    "GV-07": {"control_en": "Model governance sign-off", "control_fr": "Validation du modèle",
                                              "stage_en": "Govern"}}}}
# Ollama GET /api/tags (D-084)
TAGS = {"models": [{"name": "aegis-ministral:v2", "model": "aegis-ministral:v2", "digest": "sha256:fake0123456789",
                    "size": 5400000000, "details": {"family": "mistral", "quantization_level": "Q4_K_M"}}]}
HEALTH = {"status": "ok", "service": "aegis-models-api", "models_loaded": True, "startup_load_ms": 9045.5,
          "endpoints": ["/health", "/models", "/predict/controls", "/predict/plausibility",
                        "/predict/volume-stability", "/predict/all"]}
# The REAL predict answer shapes (one real call per endpoint by the Lead, 2026-12-15).
PLAUS = {"label": "Implausible", "class_index": 2, "confidence_pct": 99.73,
         "probabilities": {"Plausible": 0.000584, "Doubtful": 0.002136, "Implausible": 0.997281}, "latency_ms": 9.05}
VOLUME = {"label": "Drifting", "class_index": 1, "confidence_pct": 99.5,
          "probabilities": {"Stable": 0.003, "Drifting": 0.995, "Broken": 0.002}, "latency_ms": 3.0}


def _pred(cid: str, p: float, en: str, fr: str) -> dict:
    return {"control_id": cid, "probability": p, "confidence_pct": round(100 * p, 2),
            "metadata": {"control_en": en, "control_fr": fr, "stage_en": "Detect", "stage_fr": "Détecter",
                         "definition_en": "…", "definition_fr": "…"}}


def _engine_part(text: str, preds: list[dict]) -> dict:
    return {"text": text, "top_control": preds[0]["control_id"], "confidence_pct": preds[0]["confidence_pct"],
            "predictions": preds}


# engine xlmr: the top level holds only "xlmr" (real AEGIS alert text: the sorter was unsure, top 19 %)
CONTROLS = {"engine": "xlmr", "xlmr": _engine_part("<alert summary>", [
    _pred("DT-04", 0.1936, "Peer divergence", "Divergence par rapport aux pairs"),
    _pred("DT-01", 0.1500, "Unusual change", "Variation inhabituelle"),
    _pred("GV-07", 0.1200, "Model governance sign-off", "Validation du modèle"),
    _pred("DQ-01", 0.0500, "Completeness", "Complétude")])}


class FakeService:
    """Stands in for the model service: records every request, answers what the test sets."""

    def __init__(self):
        self.calls: list[dict] = []
        self.answers: dict[str, object] = {"/aegis/health": HEALTH, "/aegis/models": MODELS,
                                           "/aegis/predict/plausibility": PLAUS, "/aegis/predict/controls": CONTROLS,
                                           "/aegis/predict/volume-stability": VOLUME, "/api/tags": TAGS}

    def handler(self, request):
        body = json.loads(request.content) if request.content else None
        self.calls.append({"method": request.method, "path": request.url.path, "host": request.url.host,
                           "key": request.headers.get("X-Api-Key"), "json": body})
        ans = self.answers.get(request.url.path, httpx.Response(404, json={"detail": "no"}))
        if isinstance(ans, Exception):
            raise ans
        if callable(ans):
            ans = ans(request)
        if isinstance(ans, httpx.Response):
            return ans
        return httpx.Response(200, json=ans)

    def paths(self) -> list[str]:
        return [c["path"] for c in self.calls]


@pytest.fixture(autouse=True)
def _never_the_real_service(monkeypatch):
    """Safety net for this whole file: any request goes to a mock that fails loudly."""
    from api import model_service

    def refuse(request):
        raise AssertionError(f"unexpected real call to {request.url}")

    monkeypatch.setattr(model_service, "make_transport", lambda: httpx.MockTransport(refuse))
    model_service._models_cache.clear()
    yield
    model_service._models_cache.clear()


@pytest.fixture
def env(tmp_path, monkeypatch, real_before):
    from api import model_service

    runs = tmp_path / "pe_mo_runs"
    runs.mkdir()
    shutil.copytree(RUNS / REF_ID, runs / REF_ID)
    for k in ("AEGIS_APP_SETTINGS", "AEGIS_PUBLIC_MODE", "AEGIS_MODEL_API_KEY", "AEGIS_MODEL_SERVICE_URL",
              "AEGIS_MODEL_SERVICE_PREFIX", "MINISTRAL_MODEL_API_KEY", "AEGIS_LLM_URL"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "fake_secrets.env").write_text(f"# fake\nAEGIS_MODEL_API_KEY={FAKE_KEY}\n"
                                               f"MINISTRAL_MODEL_API_KEY={FAKE_LLM_KEY}\n", encoding="utf-8")
    monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS", str(_settings_file(tmp_path)))
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    fake = FakeService()
    monkeypatch.setattr(model_service, "make_transport", lambda: httpx.MockTransport(fake.handler))
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        sign_in(c)
        yield SimpleNamespace(c=c, runs=runs, run=runs / REF_ID, fake=fake, tmp=tmp_path, ms=model_service,
                              monkeypatch=monkeypatch)
    assert _snapshot(RUNS / REF_ID) == real_before, "real runs/ was changed"


def _alerts(env) -> list[dict]:
    return json.loads((env.run / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"]


def _alert(env, **match) -> dict:
    return next(a for a in _alerts(env) if all(a.get(k) == v for k, v in match.items()))


def _opinion(env, aid: str):
    return env.c.get(f"/api/runs/{REF_ID}/alerts/{aid}/model-opinion")


def _quality(env):
    return env.c.get(f"/api/runs/{REF_ID}/quality/model-opinion")


def _log(env) -> list[dict]:
    p = env.run / LOG
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.is_file() else []


# --------------------------------------------------------------------------- settings
def test_settings_file_is_complete_and_has_no_key() -> None:
    from api import model_service

    text = SETTINGS.read_text(encoding="utf-8")
    s = yaml.safe_load(text)["model_service_settings"]
    assert s["enabled_in_public_mode"] is True and s["api_key_env"] == "AEGIS_MODEL_API_KEY"
    assert s["controls"]["unsure_below_pct"] == 50 and "unsure" in s["controls"]["unsure_hint"].lower()
    v10 = yaml.safe_load(SETTINGS_V10.read_text(encoding="utf-8"))["model_service_settings"]
    v11 = yaml.safe_load(SETTINGS_V11.read_text(encoding="utf-8"))["model_service_settings"]
    assert v10["version"] == "1.0" and v10["enabled_in_public_mode"] is False          # v1.0 kept unchanged
    assert v11["version"] == "1.1" and "llm" not in v11                                 # v1.1 kept unchanged
    assert {k for k in set(s) | set(v11) if s.get(k) != v11.get(k)} == {"version", "llm"}
    assert {k for k in set(v11) | set(v10) if v11.get(k) != v10.get(k)} == {"version", "enabled_in_public_mode", "controls"}
    assert {k: v for k, v in s["controls"].items() if k not in ("unsure_below_pct", "unsure_hint")} == v10["controls"]
    assert s["controls"]["engine"] == "xlmr" and s["controls"]["top_k"] == 3
    assert s["base_url"] == "https://ia.blueseatra.com" and s["path_prefix"] == "/aegis" and s["log_file"] == LOG
    assert s["base_url_env"] == "AEGIS_MODEL_SERVICE_URL" and s["path_prefix_env"] == "AEGIS_MODEL_SERVICE_PREFIX"
    assert "sk-" not in text
    assert "secrets.local.env" in (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert model_service.load_settings()["version"] == "1.3"
    assert model_service.DEFAULT_SETTINGS.endswith("model_service_settings_v1.3.yaml")


@pytest.mark.parametrize("bad", [{"features": {"z_kind": "both"}}, {"controls": {"engine": "gpt"}}])
def test_broken_settings_give_a_plain_status(env, bad) -> None:
    env.monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS", str(_settings_file(env.tmp, **bad)))
    body = env.c.get("/api/model-service/status").json()
    assert body["available"] is False and body["reason_if_not"] == "The model service settings could not be read."
    assert env.fake.calls == []


# --------------------------------------------------------------------------- status
def test_status_available_with_key_from_secrets_file(env) -> None:
    r = env.c.get("/api/model-service/status")
    assert r.status_code == 200
    assert r.json() == {"available": True, "reason_if_not": None,
                        "label": "Experimental model opinion – for information only",
                        "note": yaml.safe_load(SETTINGS.read_text(encoding="utf-8"))["model_service_settings"]["note"],
                        "engine": "xlmr", "top_k": 3, "service_host": "ia.blueseatra.com", "settings_version": "1.3",
                        "llm": {"available": True, "reason_if_not": None, "model": "aegis-ministral:v2",
                                "label": "Language model opinion (experimental) – for information only",
                                "note": yaml.safe_load(SETTINGS.read_text(encoding="utf-8"))["model_service_settings"]["llm"]["note"],
                                "allowed_datasets": ["reference", "imported", "test"], "busy": False}}
    assert env.fake.calls == []                       # status alone never calls the service


def test_status_not_set_up_without_key(env) -> None:
    (env.tmp / "fake_secrets.env").unlink()
    msg = "The model service is not set up on this computer (no access key)."
    assert env.c.get("/api/model-service/status").json()["reason_if_not"] == msg
    aid = _alerts(env)[0]["alert_id"]
    assert (_opinion(env, aid).status_code, _opinion(env, aid).json()) == (503, {"detail": msg})
    assert _quality(env).json() == {"detail": msg}
    assert env.fake.calls == [] and _log(env) == []


def test_env_variable_wins_over_secrets_file(env) -> None:
    env.monkeypatch.setenv("AEGIS_MODEL_API_KEY", "sk-model-FAKE-from-env")
    assert _quality(env).status_code == 200
    assert {c["key"] for c in env.fake.calls} == {"sk-model-FAKE-from-env"}


def test_status_switched_off_in_settings(env) -> None:
    env.monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS", str(_settings_file(env.tmp, enabled=False)))
    msg = "The model service is switched off in the settings."
    assert env.c.get("/api/model-service/status").json()["reason_if_not"] == msg
    assert _quality(env).json() == {"detail": msg} and env.fake.calls == []


def test_status_check_calls_health_and_models(env) -> None:
    body = env.c.get("/api/model-service/status?check=true").json()
    assert body["available"] is True
    assert body["check"]["reachable"] is True
    assert body["check"]["health"] == HEALTH
    mv = body["check"]["model_versions"]
    assert mv["service"] == "aegis-models-api" and mv["registry_created_at"] == "2026-12-15T13:13:23Z"
    assert mv["models"]["controls_xlmr_gpu"]["top3"] == 0.9948
    assert env.fake.paths() == ["/aegis/health", "/aegis/models", "/api/tags"]
    assert body["check"]["llm"] == {"reachable": True, "model": "aegis-ministral:v2", "model_present": True,
                                    "digest": TAGS["models"][0]["digest"], "error": None}
    assert env.fake.calls[0]["host"] == "ia.blueseatra.com" and env.fake.calls[0]["key"] == FAKE_KEY
    assert _log(env) == []                            # a live check is not about a run


def test_status_check_unreachable(env) -> None:
    env.fake.answers["/aegis/health"] = httpx.ConnectError("no route")
    body = env.c.get("/api/model-service/status?check=true").json()
    assert body["check"]["reachable"] is False
    assert body["check"]["error"].startswith("The model service could not be reached.")


# --------------------------------------------------------------------------- public mode, sign-in
def _public(env) -> None:
    from api import public_mode

    env.monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    env.monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: False)
    env.monkeypatch.setattr(public_mode, "host_allowed", lambda h, s: True)


def test_public_mode_on_with_v11_for_a_permitted_user(env) -> None:
    """v1.1: enabled_in_public_mode true -> online the opinion is allowed; the permission model.ask decides."""
    _public(env)
    body = env.c.get("/api/model-service/status").json()
    assert body["available"] is True and body["reason_if_not"] is None
    aid = _alerts(env)[0]["alert_id"]
    assert env.ms.public_refusal(f"/api/runs/{REF_ID}/alerts/{aid}/model-opinion") is None
    r = _opinion(env, aid)
    assert r.status_code == 200, r.text
    assert _quality(env).status_code == 200
    assert len(_log(env)) == 2


def test_public_mode_viewer_without_permission_is_refused(env) -> None:
    from conftest import sign_in as _sign_in

    from api.main import app

    _public(env)
    with TestClient(app, raise_server_exceptions=False, base_url="https://testserver") as viewer:
        _sign_in(viewer, "qa.viewer@example.com", roles=["viewer"])
        aid = _alerts(env)[0]["alert_id"]
        for r in (_opinion(SimpleNamespace(c=viewer), aid), _quality(SimpleNamespace(c=viewer))):
            assert r.status_code == 403, r.text
            assert "switched off" not in r.json()["detail"]                         # refused by the role, not the setting
    assert env.fake.calls == [] and _log(env) == []


def test_public_mode_off(env) -> None:
    from api import public_mode

    env.monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS", str(_settings_file(env.tmp, enabled_in_public_mode=False)))
    env.monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    env.monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: False)
    env.monkeypatch.setattr(public_mode, "host_allowed", lambda h, s: True)
    off = "The model service is switched off on the online demo."
    body = env.c.get("/api/model-service/status").json()
    assert body["available"] is False and body["reason_if_not"] == off
    aid = _alerts(env)[0]["alert_id"]
    for r in (_opinion(env, aid), _quality(env), env.c.get(f"/api/runs/{REF_ID}/alerts/AN08-x/y/model-opinion")):
        assert (r.status_code, r.json()) == (403, {"detail": off})
    with pytest.raises(env.ms.ModelServiceError) as ei:
        env.ms.alert_opinion(env.run, aid, QA_EMAIL, public=True)
    assert ei.value.status == 403
    assert env.fake.calls == [] and _log(env) == []


def test_sign_in_required(env) -> None:
    from api import identity
    from api.main import app

    aid = _alerts(env)[0]["alert_id"]
    with TestClient(app, raise_server_exceptions=False) as anon:
        for url in (f"/api/runs/{REF_ID}/alerts/{aid}/model-opinion", f"/api/runs/{REF_ID}/quality/model-opinion",
                    "/api/model-service/status?check=true"):
            r = anon.get(url)
            assert (r.status_code, r.json()) == (401, {"detail": identity.NOT_SIGNED_IN}), url
    assert env.fake.calls == [] and _log(env) == []


def test_unknown_alert_and_run(env) -> None:
    r = _opinion(env, "AN03-XX-NOPE-2020Q1-M2")
    assert (r.status_code, r.json()) == (404, {"detail": "No alert with the ID AN03-XX-NOPE-2020Q1-M2 in this check."})
    assert env.c.get("/api/runs/RUN-20990101-000000-reference-zzzz/quality/model-opinion").status_code == 404
    assert env.fake.calls == []


# --------------------------------------------------------------------------- alert opinion
def test_alert_opinion_shape_and_requests(env) -> None:
    a = _alert(env, method="M2", series="CREDIT")
    r = _opinion(env, a["alert_id"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"opinion_id", "run_id", "alert_id", "at", "label", "note", "experimental",
                         "changes_nothing", "plausibility", "controls", "model_versions", "messages",
                         "llm_latest", "llm_available", "llm_unavailable_reason", "llm_running_job_id"}
    assert body["llm_latest"] is None and body["llm_available"] is True and body["llm_unavailable_reason"] is None
    assert body["experimental"] is True and body["changes_nothing"] is True and body["alert_id"] == a["alert_id"]
    assert body["opinion_id"].startswith("MO-")
    p = body["plausibility"]
    assert p["ok"] is True and p["label"] == "Implausible" and p["confidence"] == 0.997281
    assert p["confidence_pct"] == 99.73 and p["service_latency_ms"] == 9.05
    assert p["probabilities"] == PLAUS["probabilities"]
    assert p["model_version"] is None and p["error"] is None and p["skipped"] is False
    assert set(p["inputs"]) == set(env.ms.PLAUSIBILITY_FEATURES) and p["not_computed"] == []
    assert set(p["sources"]) == set(env.ms.PLAUSIBILITY_FEATURES)
    c = body["controls"]
    assert c["ok"] is True and c["engine"] == "xlmr" and c["top_k"] == 3 and c["text_sent"] == a["summary"]
    eng = c["engines"][0]
    top = eng["top"]
    assert eng["engine"] == "xlmr" and [t["control_id"] for t in top] == ["DT-04", "DT-01", "GV-07"]
    assert eng["top_control"] == "DT-04" and eng["top_confidence_pct"] == 19.36
    assert eng["unsure"] is True and eng["hint"] == env.ms.load_settings()["controls"]["unsure_hint"]
    assert c["unsure_below_pct"] == 50
    assert top[0] == {"control_id": "DT-04", "name": "Peer divergence", "name_fr": "Divergence par rapport aux pairs",
                      "score": 0.1936, "confidence_pct": 19.36, "in_aegis_catalogue": True}
    assert top[1]["name"] == "Unusual change" and top[1]["name_fr"] == "Variation inhabituelle"
    assert top[2]["name"] == "Model governance sign-off" and top[2]["in_aegis_catalogue"] is False
    assert body["model_versions"]["models"]["plausibility_xgb_gpu"]["validation_macro_f1"] == 0.8994
    assert not any("inputs than AEGIS sends" in m for m in body["messages"])   # same 7 names as /models
    # what was sent
    assert env.fake.paths() == ["/aegis/models", "/aegis/predict/plausibility", "/aegis/predict/controls"]
    assert all(x["key"] == FAKE_KEY and x["method"] in ("GET", "POST") for x in env.fake.calls)
    assert env.fake.calls[1]["json"] == p["inputs"]
    assert env.fake.calls[2]["json"] == {"text": a["summary"], "engine": "xlmr", "top_k": 3}


def test_models_answer_is_cached(env) -> None:
    aid = _alerts(env)[0]["alert_id"]
    assert _opinion(env, aid).status_code == 200 and _opinion(env, aid).status_code == 200
    assert env.fake.paths().count("/aegis/models") == 1


def test_engine_and_top_k_from_settings(env) -> None:
    env.monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS",
                           str(_settings_file(env.tmp, controls={"engine": "both", "top_k": 2})))
    env.fake.answers["/aegis/predict/controls"] = {
        "engine": "both",
        "xlmr": _engine_part("t", [_pred("DT-01", 0.90, "Unusual change", "Variation inhabituelle")]),
        "tfidf": _engine_part("t", [_pred("DT-02", 0.60, "Stale series", "Série figée"),
                                    _pred("DT-04", 0.30, "Peer divergence", "Divergence"),
                                    _pred("DQ-01", 0.10, "Completeness", "Complétude")])}
    body = _opinion(env, _alerts(env)[0]["alert_id"]).json()
    assert env.fake.calls[-1]["json"]["engine"] == "both" and env.fake.calls[-1]["json"]["top_k"] == 2
    eng = {e["engine"]: [t["control_id"] for t in e["top"]] for e in body["controls"]["engines"]}
    assert eng == {"xlmr": ["DT-01"], "tfidf": ["DT-02", "DT-04"]}
    unsure = {e["engine"]: (e["unsure"], e["hint"]) for e in body["controls"]["engines"]}
    assert unsure["xlmr"] == (False, None) and unsure["tfidf"][0] is False      # 90 % and 60 %: no hint
    # older answer shapes still parse (tolerance kept)
    env.fake.answers["/aegis/predict/controls"] = {"results": {"xlmr": [{"id": "DT-01", "probability": 0.9}],
                                                               "tfidf": {"DT-04": 0.4, "DT-02": 0.6, "DQ-01": 0.1}}}
    body = _opinion(env, _alerts(env)[0]["alert_id"]).json()
    eng = {e["engine"]: [t["control_id"] for t in e["top"]] for e in body["controls"]["engines"]}
    assert eng == {"xlmr": ["DT-01"], "tfidf": ["DT-02", "DT-04"]}


# --------------------------------------------------------------------------- the mapping
def test_mapping_matches_what_aegis_computed(env) -> None:
    s = env.ms.load_settings()
    # M2 alert on CREDIT: credit_z is its own score (signed), the credit change is its own log change
    a = _alert(env, method="M2", series="CREDIT")
    f, src, missing = env.ms.plausibility_inputs(env.run, a, s)
    assert missing == []
    assert f["credit_z"] == pytest.approx(math.copysign(a["score"], a["reference_values"]["change"]
                                                        - a["reference_values"]["median"]), abs=1e-9)
    assert 100 * math.log(1 + f["credit_chg_pct"] / 100) == pytest.approx(a["reference_values"]["change"], abs=1e-9)
    # identity: implied GDP change from credit and ratio changes
    assert (1 + f["implied_gdp_chg_pct"] / 100) == pytest.approx((1 + f["credit_chg_pct"] / 100)
                                                                 / (1 + f["ratio_chg_pct"] / 100), abs=1e-12)
    # M4 alert on CREDIT: peer_dev_credit is its own deviation
    m4 = _alert(env, method="M4", series="CREDIT")
    f4, _, _ = env.ms.plausibility_inputs(env.run, m4, s)
    assert f4["peer_dev_credit"] == pytest.approx(m4["reference_values"]["deviation"], abs=1e-9)
    # M4 alert on RATIO: peer_dev_ratio is its own deviation (pp)
    m4r = next((x for x in _alerts(env) if x["method"] == "M4" and x["series"] == "RATIO"), None)
    if m4r is not None:
        assert env.ms.plausibility_inputs(env.run, m4r, s)[0]["peer_dev_ratio"] == \
            pytest.approx(m4r["reference_values"]["deviation"], abs=1e-9)
    # M2 alert on RATIO: ratio_z is its own score in absolute value
    m2r = next((x for x in _alerts(env) if x["method"] == "M2" and x["series"] == "RATIO"), None)
    if m2r is not None:
        assert abs(env.ms.plausibility_inputs(env.run, m2r, s)[0]["ratio_z"]) == pytest.approx(m2r["score"], abs=1e-9)
    assert "DT-03" in src["implied_gdp_chg_pct"] and "M4" in src["peer_dev_credit"] and "M2" in src["credit_z"]


def test_mapping_options_from_settings(env) -> None:
    env.monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS", str(_settings_file(
        env.tmp, features={"credit_change": "log_pct", "ratio_change": "pp", "z_kind": "absolute"})))
    s = env.ms.load_settings()
    a = _alert(env, method="M2", series="CREDIT")
    f, _, _ = env.ms.plausibility_inputs(env.run, a, s)
    assert f["credit_chg_pct"] == pytest.approx(a["reference_values"]["change"], abs=1e-9)
    assert f["credit_z"] == pytest.approx(a["score"], abs=1e-9) and f["credit_z"] >= 0
    m2r = next((x for x in _alerts(env) if x["series"] == "RATIO" and x["method"] in ("M2", "M4")), None)
    if m2r is not None:
        assert env.ms.plausibility_inputs(env.run, m2r, s)[0]["ratio_chg_pct"] == \
            pytest.approx(m2r["reference_values"]["change"], abs=1e-9)


def test_values_that_cannot_be_computed_are_null_and_said(env) -> None:
    s = env.ms.load_settings()
    first = {"alert_id": "x", "country": "FR", "period": "2010-Q1", "summary": "First quarter."}
    f, _, missing = env.ms.plausibility_inputs(env.run, first, s)
    assert all(v is None for v in f.values())         # no quarter before 2010-Q1: nothing invented
    assert {m["feature"] for m in missing} == set(env.ms.PLAUSIBILITY_FEATURES)
    early = {"alert_id": "y", "country": "FR", "period": "2011-Q1"}
    f2, _, missing2 = env.ms.plausibility_inputs(env.run, early, s)
    assert f2["credit_chg_pct"] is not None and f2["implied_gdp_chg_pct"] is not None
    assert f2["credit_z"] is None and f2["ratio_z"] is None      # fewer than min_history earlier changes
    assert "M2 cannot score" in {m["feature"]: m["why"] for m in missing2}["credit_z"]
    run_level = {"alert_id": "AN08-RUN-N/A", "country": None, "period": "N/A"}
    assert all(v is None for v in env.ms.plausibility_inputs(env.run, run_level, s)[0].values())


def test_partial_inputs_sent_as_null_and_reported(env, monkeypatch) -> None:
    import api.alerts_view as av

    real = av.load_alerts
    extra = {"alert_id": "AN03-FR-CREDIT-2011Q1-TEST", "country": "FR", "period": "2011-Q1",
             "summary": "Test alert on an early quarter."}

    def with_extra(run_dir):
        out = real(run_dir)
        out["alerts"] = out["alerts"] + [extra]
        return out

    monkeypatch.setattr(av, "load_alerts", with_extra)
    body = _opinion(env, extra["alert_id"]).json()
    sent = env.fake.calls[1]["json"]
    assert sent["credit_z"] is None and sent["ratio_z"] is None and sent["credit_chg_pct"] is not None
    assert any(m.startswith("credit_z could not be computed") for m in body["messages"])
    # skip_call policy: nothing sent for plausibility, the controls part still answers
    env.monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS",
                           str(_settings_file(env.tmp, features={"missing_feature_policy": "skip_call"})))
    n = len(env.fake.calls)
    body = _opinion(env, extra["alert_id"]).json()
    assert "/aegis/predict/plausibility" not in [c["path"] for c in env.fake.calls[n:]]
    assert body["plausibility"]["skipped"] is True and body["controls"]["ok"] is True


def test_run_level_alert_without_summary_sends_nothing(env, monkeypatch) -> None:
    import api.alerts_view as av

    real = av.load_alerts
    an08 = {"alert_id": "AN08-RUN-N/A", "country": None, "period": "N/A", "summary": ""}
    monkeypatch.setattr(av, "load_alerts", lambda d: {**real(d), "alerts": real(d)["alerts"] + [an08]})
    r = _opinion(env, an08["alert_id"])
    assert r.status_code == 422 and "Nothing was sent to the model service." in r.json()["detail"]
    assert env.fake.calls == [] and _log(env)[-1]["ok"] is False


def test_volume_mapping(env) -> None:
    s = env.ms.load_settings()
    f, src, missing = env.ms.volume_inputs(env.run, s)
    assert f == {"row_ratio_vs_baseline": 1.0, "missing_rate_pct": 0.0, "duplicate_rate_pct": 0.0,
                 "drift_4q_pct": 0.0} and missing == []
    assert "LD-04" in src["row_ratio_vs_baseline"] and "DQ-01" in src["missing_rate_pct"]
    # a damaged copy: numbers follow the documented formulas
    q = json.loads((env.run / "stage2_quality.json").read_text(encoding="utf-8"))
    q["counts"]["excluded_by_reason"]["duplicate"] = 12
    q["series_summary"][0]["missing_periods"] = ["2026-Q2", "2026-Q1"]
    q["series_summary"][1]["empty_value_periods"] = ["2015-Q1"]
    (env.run / "stage2_quality.json").write_text(json.dumps(q), encoding="utf-8")
    ld = json.loads((env.run / "stage1_load.json").read_text(encoding="utf-8"))
    ld["row_count"] = 1100
    (env.run / "stage1_load.json").write_text(json.dumps(ld), encoding="utf-8")
    clean = (env.run / "stage2_clean.csv").read_text(encoding="utf-8").splitlines()
    kept = [clean[0]] + [ln for ln in clean[1:] if not (",2026-Q2," in ln and ln.startswith(("DE.", "ES.")))]
    (env.run / "stage2_clean.csv").write_text("\n".join(kept) + "\n", encoding="utf-8")
    f, _, _ = env.ms.volume_inputs(env.run, s)
    assert f["row_ratio_vs_baseline"] == pytest.approx(1100 / 1188)
    assert f["missing_rate_pct"] == pytest.approx(100 * 3 / (18 * 66))
    assert f["duplicate_rate_pct"] == pytest.approx(100 * 12 / 1188)
    assert f["drift_4q_pct"] == pytest.approx(100 * (12 / 18 - 1))


def test_quality_opinion_shape(env) -> None:
    r = _quality(env)
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"opinion_id", "run_id", "at", "label", "note", "experimental", "changes_nothing",
                         "volume_stability", "model_versions", "messages"}
    v = body["volume_stability"]
    assert v["ok"] is True and v["label"] == "Drifting" and v["probabilities"] == VOLUME["probabilities"]
    assert v["confidence_pct"] == 99.5 and v["service_latency_ms"] == 3.0 and v["error"] is None
    assert env.fake.calls[-1]["path"] == "/aegis/predict/volume-stability"
    assert env.fake.calls[-1]["json"] == v["inputs"]


def test_quality_opinion_without_stage2(env) -> None:
    (env.run / "stage2_quality.json").unlink()
    r = _quality(env)
    assert (r.status_code, r.json()["detail"]) == (404, "This check has no data-quality results (stage 2), "
                                                        "so no volume opinion can be asked.")
    assert env.fake.calls == []


# --------------------------------------------------------------------------- errors (plain English)
@pytest.mark.parametrize("answer,status,msg", [
    (httpx.Response(401, json={"detail": "no key"}), 503,
     "The model service did not accept the access key. Ask the team to check it."),
    (httpx.ConnectError("refused"), 503,
     "The model service could not be reached. Please check the internet connection or try again later."),
    (httpx.ReadTimeout("slow"), 504, "The model service took too long to answer. Please try again."),
])
def test_transport_errors(env, answer, status, msg) -> None:
    env.fake.answers["/aegis/models"] = answer
    for r in (_opinion(env, _alerts(env)[0]["alert_id"]), _quality(env)):
        assert (r.status_code, r.json()) == (status, {"detail": msg})
    logged = _log(env)
    assert len(logged) == 2 and all(x["ok"] is False and x["error"] == msg for x in logged)


def test_connect_error_is_retried_per_settings(env) -> None:
    env.fake.answers["/aegis/models"] = httpx.ConnectError("refused")
    _quality(env)
    assert env.fake.paths() == ["/aegis/models", "/aegis/models"]            # max_retries: 1


@pytest.mark.parametrize("answer,status,msg", [
    (httpx.Response(200, text="<html>not json</html>"), 502,
     "The model service answer could not be used (it was not in the expected form)."),
    ({"something": "else", "value": 3}, 502,
     "The model service answer could not be used (it was not in the expected form)."),
    (httpx.Response(500, json={"detail": "boom"}), 502, "The model service had a problem (HTTP 500). Please try again later."),
    (httpx.Response(422, json={"detail": [{"msg": "field required"}]}), 502,
     "The model service did not accept the values sent (HTTP 422)."),
    (httpx.Response(403, json={"detail": "forbidden"}), 503,
     "The model service did not accept the access key. Ask the team to check it."),
])
def test_bad_answers(env, answer, status, msg) -> None:
    env.fake.answers["/aegis/predict/plausibility"] = answer
    env.fake.answers["/aegis/predict/controls"] = answer
    env.fake.answers["/aegis/predict/volume-stability"] = answer
    r = _opinion(env, _alerts(env)[0]["alert_id"])
    assert (r.status_code, r.json()) == (status, {"detail": msg})
    r = _quality(env)
    assert (r.status_code, r.json()) == (status, {"detail": msg})
    logged = _log(env)
    assert all(x["ok"] is False for x in logged) and logged[0]["calls"][0]["error"] == msg


def test_refused_values_answer_is_logged_for_diagnosis(env) -> None:
    detail = {"detail": [{"loc": ["body", "credit_z"], "msg": "field required"}]}
    env.fake.answers["/aegis/predict/volume-stability"] = httpx.Response(422, json=detail)
    assert _quality(env).status_code == 502
    call = _log(env)[-1]["calls"][0]
    assert call["answer"] == detail and call["ok"] is False


def test_one_part_failing_keeps_the_other(env) -> None:
    env.fake.answers["/aegis/predict/controls"] = {"nothing": []}
    r = _opinion(env, _alerts(env)[0]["alert_id"])
    assert r.status_code == 200
    body = r.json()
    assert body["plausibility"]["ok"] is True and body["controls"]["ok"] is False
    assert body["controls"]["error"] == "The model service answer could not be used (it was not in the expected form)."
    assert body["controls"]["engines"] == []
    assert _log(env)[-1]["ok"] is True


def test_models_failure_does_not_block_predictions(env) -> None:
    env.fake.answers["/aegis/models"] = httpx.Response(500)
    r = _opinion(env, _alerts(env)[0]["alert_id"])
    assert r.status_code == 200 and r.json()["model_versions"] is None


# --------------------------------------------------------------------------- tolerant parsers
@pytest.mark.parametrize("answer,label,conf", [
    ({"label": "Implausible"}, "Implausible", None),
    ({"prediction": "doubtful", "confidence": 0.61}, "Doubtful", 0.61),
    ({"result": {"class": "Plausible", "probabilities": {"plausible": 0.8, "doubtful": 0.15, "implausible": 0.05}}},
     "Plausible", 0.8),
    ({"probabilities": {"Plausible": 0.1, "Doubtful": 0.3, "Implausible": 0.6}}, "Implausible", 0.6),
    ({"plausibility": {"verdict": "Doubtful", "proba": [{"label": "Doubtful", "p": 0.5},
                                                         {"label": "Plausible", "p": 0.4}]}}, "Doubtful", 0.5),
    ("Plausible", "Plausible", None),
    (["Doubtful"], "Doubtful", None),
])
def test_label_parser_shapes(answer, label, conf) -> None:
    from api import model_service

    out = model_service.parse_label_answer(answer, ["Plausible", "Doubtful", "Implausible"])
    assert out["label"] == label and out["confidence"] == conf


@pytest.mark.parametrize("answer", [{"label": "Maybe"}, {}, [], None, 3, {"probabilities": {"x": 1}}])
def test_label_parser_refuses_unknown(answer) -> None:
    from api import model_service

    assert model_service.parse_label_answer(answer, ["Stable", "Drifting", "Broken"]) is None


@pytest.mark.parametrize("answer,ids", [
    ({"predictions": [{"control_id": "DT-02", "score": 0.2}, {"control_id": "DT-01", "score": 0.7}]}, ["DT-01", "DT-02"]),
    ([["EV-01", 0.9], ["EV-02", 0.3]], ["EV-01", "EV-02"]),
    ({"top": ["RV-01", "RV-02"]}, ["RV-01", "RV-02"]),
    ({"scores": {"LD-01": 0.1, "LD-04": 0.6}}, ["LD-04", "LD-01"]),
    ({"controls": [{"code": "DQ-03", "name": "Validity", "similarity": 0.4}]}, ["DQ-03"]),
])
def test_controls_parser_shapes(answer, ids) -> None:
    from api import model_service

    out = model_service.parse_controls_answer(answer, "xlmr", ["xlmr", "tfidf", "both"], 3)
    assert [i["control_id"] for i in out[0]["top"]] == ids and out[0]["engine"] == "xlmr"


def test_controls_parser_refuses_unknown() -> None:
    from api import model_service

    assert model_service.parse_controls_answer({"top": ["hello"]}, "xlmr", ["xlmr", "tfidf", "both"], 3) is None


# --------------------------------------------------------------------------- the key never leaks
def test_key_never_in_answers_logs_or_run_files(env, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    env.fake.answers["/aegis/predict/controls"] = lambda req: httpx.Response(
        200, json={"xlmr": [{"control_id": "DT-01", "score": 0.9, "name": "echo " + req.headers["X-Api-Key"]}]})
    texts = [env.c.get("/api/model-service/status").text, env.c.get("/api/model-service/status?check=true").text,
             _opinion(env, _alerts(env)[0]["alert_id"]).text, _quality(env).text]
    env.fake.answers["/aegis/models"] = httpx.Response(401)
    env.ms._models_cache.clear()
    texts.append(_opinion(env, _alerts(env)[0]["alert_id"]).text)
    assert all(FAKE_KEY not in t and FAKE_LLM_KEY not in t for t in texts)
    assert "[removed]" in texts[2]                    # the echoed key was scrubbed
    run_text = "".join(p.read_text(encoding="utf-8", errors="replace") for p in env.run.rglob("*") if p.is_file()
                       and p.suffix in (".json", ".jsonl", ".csv", ".md", ".html", ".yaml"))
    assert FAKE_KEY not in run_text and "sk-model" not in run_text and "sk-llm" not in run_text
    assert FAKE_KEY not in caplog.text and "sk-model" not in caplog.text and "sk-llm" not in caplog.text
    # each key was sent, only in the header, and only to its own server (D-084: separate LLM key)
    assert all(c["key"] == (FAKE_LLM_KEY if c["path"].startswith("/api/") else FAKE_KEY) for c in env.fake.calls)
    assert any(c["path"] == "/api/tags" for c in env.fake.calls)


# --------------------------------------------------------------------------- log: append-only, Verify intact
def test_log_record_content(env) -> None:
    a = _alerts(env)[0]
    _opinion(env, a["alert_id"])
    rec = _log(env)[-1]
    assert rec["type"] == "model_opinion" and rec["by"] == QA_EMAIL and rec["run_id"] == REF_ID
    assert rec["target"]["kind"] == "alert" and rec["target"]["alert_id"] == a["alert_id"]
    assert rec["service"] == {"url": "https://ia.blueseatra.com/aegis", "settings_version": "1.3"}
    mv = rec["model_versions"]
    assert mv == {"service": "aegis-models-api", "runtime_device": "cpu", "registry_created_at": "2026-12-15T13:13:23Z",
                  "registry_gpu_device": "Tesla T4", "registry_random_seed": 42,
                  "models": MODELS["registry"]["models"]}
    assert len(rec["models_answer_sha256"]) == 64 and "feature_check" not in rec
    assert [c["part"] for c in rec["calls"]] == ["plausibility", "controls"]
    assert all(isinstance(c["latency_ms"], float) and c["status_code"] == 200 and c["ok"] for c in rec["calls"])
    assert rec["calls"][0]["request"] == rec["plausibility_inputs"]["inputs"]
    assert rec["calls"][0]["answer"] == PLAUS and rec["plausibility"]["label"] == "Implausible"
    assert rec["plausibility"]["confidence_pct"] == 99.73
    assert rec["experimental"] is True


def test_opinions_change_nothing_and_log_is_append_only(env) -> None:
    keep = ("stage3_detect.json", "stage4_alerts.json", "stage4_alerts.csv", "stage2_quality.json", "run.json")
    before = {k: hashlib.sha256((env.run / k).read_bytes()).hexdigest() for k in keep}
    aid = _alerts(env)[0]["alert_id"]
    detail_before = env.c.get(f"/api/runs/{REF_ID}/alerts/{aid}").json()
    _opinion(env, aid)
    first = (env.run / LOG).read_bytes()
    _quality(env)
    _opinion(env, aid)
    grown = (env.run / LOG).read_bytes()
    assert grown.startswith(first) and len(grown.splitlines()) == 3
    assert {k: hashlib.sha256((env.run / k).read_bytes()).hexdigest() for k in keep} == before
    assert env.c.get(f"/api/runs/{REF_ID}/alerts/{aid}").json() == detail_before


def test_checklist_v12_is_v11_plus_model_log_only() -> None:
    v11 = yaml.safe_load((PROJECT_ROOT / "config" / "evidence_checklist_v1.1.yaml").read_text(encoding="utf-8"))
    v12 = yaml.safe_load((PROJECT_ROOT / "config" / "evidence_checklist_v1.2.yaml").read_text(encoding="utf-8"))
    assert v12["checklist"]["version"] == "1.2" and v12["checklist"]["previous_version"] == "1.1"
    assert v12["append_only_files"] == v11["append_only_files"] + [LOG]
    for k in set(v11) | set(v12):
        if k not in ("checklist", "append_only_files"):
            assert v11.get(k) == v12.get(k), k
    from aegis.config import load_app_settings
    from aegis.evidence.manifest import component_for

    assert load_app_settings().checklist_path.name == "evidence_checklist_v1.2.yaml"
    assert component_for(LOG) == "Review"


def test_verify_stays_intact(env) -> None:
    from aegis.evidence.runstate import evidence_versions
    from aegis.evidence.verify import verify
    from aegis.pipeline.review import close_review, record_decision

    aid = _alerts(env)[0]["alert_id"]
    olds = evidence_versions(env.run)
    _opinion(env, aid)
    for k in olds:                                    # earlier versions: the new log is only a new file
        v = verify(env.run, version=k)
        assert v["intact"] and not v["changed"] and not v["missing"], v["message"]
    record_decision(env.run, {"alert_id": aid, "status": "False positive", "reviewer_id": "QA",
                              "reason": "Test decision", "feedback_label": "other"})
    out = close_review(env.run)
    k = out["version"]
    assert out["status"] == "COMPLETE", out["status_reason"]
    man = json.loads((env.run / f"evidence_v{k}" / "manifest.json").read_text(encoding="utf-8"))
    entry = {e["path"]: e for e in man["files"]}[LOG]
    assert entry["status"] == "OK" and entry["component"] == "Review"
    assert LOG in man["append_only_files"]
    assert man["append_only_sources"][-1] == "config/evidence_checklist_v1.2.yaml"
    _quality(env)                                     # more calls after the review was closed
    _opinion(env, aid)
    v = verify(env.run, version=k)
    assert v["intact"] and v["appended"] == [LOG] and not v["changed"], v["message"]
    for old in olds:
        assert verify(env.run, version=old)["intact"]
    # an edited earlier line is still an integrity problem
    lines = (env.run / LOG).read_bytes().splitlines(keepends=True)
    (env.run / LOG).write_bytes(lines[0].replace(b"model_opinion", b"model_opinioX") + b"".join(lines[1:]))
    v = verify(env.run, version=k)
    assert not v["intact"] and v["changed"] == [LOG]


# --------------------------------------------------------------------------- v2 additions
def test_other_models_shape_still_gives_versions() -> None:
    from api import model_service

    flat = {"service_version": "1.3.0", "models": [{"name": "xlmr", "version": "x-2"}], "catalogue": []}
    assert model_service._versions(flat) == {"service_version": "1.3.0", "models[xlmr].version": "x-2"}
    assert model_service._catalogue_names(MODELS) == {"DT-01": "Unusual change (service name)",
                                                      "GV-07": "Model governance sign-off"}
    assert model_service._expected_features(MODELS) == {"plausibility": PLAUS_FEATURES,
                                                        "volume_stability": VOL_FEATURES}


def test_feature_names_differing_from_models_are_reported(env) -> None:
    env.fake.answers["/aegis/models"] = {**MODELS, "volume_stability": {"features": VOL_FEATURES[:3] + ["drift_pct"]}}
    body = _quality(env).json()
    msg = [m for m in body["messages"] if "inputs than AEGIS sends" in m]
    assert msg == ["The service lists other volume stability inputs than AEGIS sends; not sent: drift_pct; "
                   "not expected: drift_4q_pct."]
    assert _log(env)[-1]["feature_check"] == msg[0]
    assert env.fake.calls[-1]["json"] == body["volume_stability"]["inputs"]      # still sent as documented


@pytest.mark.parametrize("url,prefix,expect_host,expect_path", [
    ("http://aegis-api:8090", "", "aegis-api", "/health"),
    ("http://aegis-api:8090/", "/aegis", "aegis-api", "/aegis/health"),
    (None, None, "ia.blueseatra.com", "/aegis/health"),
])
def test_service_url_from_environment(env, url, prefix, expect_host, expect_path) -> None:
    if url is not None:
        env.monkeypatch.setenv("AEGIS_MODEL_SERVICE_URL", url)
    if prefix is not None:
        env.monkeypatch.setenv("AEGIS_MODEL_SERVICE_PREFIX", prefix)
    seen = []

    def handler(request):
        seen.append((request.url.host, request.url.port, request.url.path))
        return httpx.Response(200, json=HEALTH if request.url.path.endswith("/health") else MODELS)

    env.monkeypatch.setattr(env.ms, "make_transport", lambda: httpx.MockTransport(handler))
    body = env.c.get("/api/model-service/status?check=true").json()
    assert body["service_host"] == (expect_host + (":8090" if url else "")) and body["check"]["reachable"]
    assert seen[0][0] == expect_host and seen[0][2] == expect_path


def test_timeouts_come_from_settings(env) -> None:
    env.monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS", str(_settings_file(
        env.tmp, connect_timeout_seconds=2, read_timeout_seconds=45)))
    with env.ms._client(env.ms.load_settings(), "k") as c:
        assert c.timeout.connect == 2 and c.timeout.read == 45


def test_no_anthropic_left_in_code() -> None:
    """D-075: the Anthropic AI assistant is removed; nothing reads ANTHROPIC_API_KEY any more."""
    assert not (PROJECT_ROOT / "api" / "assist.py").exists()
    assert not (PROJECT_ROOT / "config" / "ai_assist_settings_v1.0.yaml").exists()
    assert "anthropic" not in (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    for folder in ("aegis", "api"):
        for f in (PROJECT_ROOT / folder).rglob("*.py"):
            text = f.read_text(encoding="utf-8")
            assert "ANTHROPIC" not in text and "import anthropic" not in text, f
    from api.main import app

    paths = {getattr(r, "path", "") for r in app.routes}
    assert not any("assist" in p or p.endswith("/suggest") or "/suggest/" in p for p in paths), paths


def test_old_ai_logs_stay_append_only() -> None:
    """Runs that already have ai_suggestions.jsonl must still verify (D-075 keeps it in the lists)."""
    for v in ("1.1", "1.2"):
        doc = yaml.safe_load((PROJECT_ROOT / "config" / f"evidence_checklist_v{v}.yaml").read_text(encoding="utf-8"))
        assert "ai_suggestions.jsonl" in doc["append_only_files"]


def test_unsure_hint_off_when_not_in_settings(env) -> None:
    """v1.0 has no unsure level: no hint is invented."""
    doc = yaml.safe_load(SETTINGS_V10.read_text(encoding="utf-8"))
    doc["model_service_settings"]["secrets_file"] = str(env.tmp / "fake_secrets.env")
    f = env.tmp / "v10.yaml"
    f.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    env.monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS", str(f))
    eng = _opinion(env, _alerts(env)[0]["alert_id"]).json()["controls"]["engines"][0]
    assert eng["top_confidence_pct"] == 19.36 and eng["unsure"] is False and eng["hint"] is None


def test_real_label_answers_parse() -> None:
    from api import model_service

    out = model_service.parse_label_answer(PLAUS, ["Plausible", "Doubtful", "Implausible"])
    assert out == {"label": "Implausible", "probabilities": PLAUS["probabilities"], "confidence": 0.997281,
                   "confidence_pct": 99.73, "service_latency_ms": 9.05, "model_version": None}
    out = model_service.parse_label_answer(VOLUME, ["Stable", "Drifting", "Broken"])
    assert out["label"] == "Drifting" and out["confidence_pct"] == 99.5
