"""Experimental model opinion from the team's own model service (decision D-074).

The AEGIS server (never the browser) asks the model service on the team's VPS for:
  * plausibility of ONE alert's quarter (Plausible / Doubtful / Implausible), from numbers AEGIS
    already computes for that country and quarter (credit and ratio changes, implied GDP change,
    M2 robust z-scores, M4 peer deviations);
  * the controls (among the service's catalogue) that best match the alert's plain-English summary;
  * volume stability of a run's data (Stable / Drifting / Broken), from the stage 1/2 quality numbers.

The answer is shown as an "experimental model opinion": it NEVER changes alert scores, severity, runs,
evidence completeness rules or the evaluation (nothing here is read by aegis/). Every call is appended
to ``runs/<run_id>/model_opinions.jsonl`` (append-only evidence, D-071 pattern): the inputs sent, the
raw answers, the parsed opinion, model versions from /models, latency and who asked. Never the key.

Settings: config/model_service_settings_v1.0.yaml (override with AEGIS_MODEL_SERVICE_SETTINGS).
The key comes from the environment variable named there, else from the git-ignored secrets file
named there (api/secrets_env.py). Off in public mode unless the settings allow it.
The service answer shapes are not fixed: the parsers below are tolerant and refuse only answers in
which no allowed label / no control can be found.

SRS: NFR-01 (settings only in config), NFR-06 (append-only log), FR-EVD-10 (evidence), rule 5
(an alert is a possible issue: the opinion is information only).
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import secrets as _secrets
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Optional

import yaml

from aegis.config import ConfigError, resolve_path

log = logging.getLogger("aegis.api.model_service")

DEFAULT_SETTINGS = "config/model_service_settings_v1.4.yaml"   # v1.4 = v1.3 + llm answer language (D-087)
ENV_SETTINGS = "AEGIS_MODEL_SERVICE_SETTINGS"

# Messages shown on the screens (plain English)
NOT_SET_UP = "The model service is not set up on this computer (no access key)."
OFF_ONLINE = "The model service is switched off on the online demo."
OFF_SETTINGS = "The model service is switched off in the settings."
SETTINGS_BROKEN = "The model service settings could not be read."
NO_CONNECTION = "The model service could not be reached. Please check the internet connection or try again later."
KEY_REFUSED = "The model service did not accept the access key. Ask the team to check it."
TIMEOUT = "The model service took too long to answer. Please try again."
BAD_ANSWER = "The model service answer could not be used (it was not in the expected form)."
INPUT_REFUSED = "The model service did not accept the values sent (HTTP {code})."
SERVICE_ERROR = "The model service had a problem (HTTP {code}). Please try again later."
UNEXPECTED = "The model service call failed. Please try again later."
NOT_AN_ALERT = "No alert with the ID {aid} in this check."
NO_FEATURES = "AEGIS could not compute any of the values the plausibility model needs for this alert."
NO_TEXT = "This alert has no summary text to send to the controls sorter."
NO_QUALITY = "This check has no data-quality results (stage 2), so no volume opinion can be asked."
NOTHING_SENT = "Nothing was sent to the model service."

PLAUSIBILITY_FEATURES = ("credit_chg_pct", "ratio_chg_pct", "implied_gdp_chg_pct", "credit_z", "ratio_z",
                         "peer_dev_credit", "peer_dev_ratio")
VOLUME_FEATURES = ("row_ratio_vs_baseline", "missing_rate_pct", "duplicate_rate_pct", "drift_4q_pct")

_lock = threading.Lock()
_models_cache: dict[str, tuple[float, dict]] = {}


class ModelServiceError(Exception):
    """A plain refusal: HTTP status + message (never contains the key or a traceback)."""

    def __init__(self, status: int, message: str, answer: Any = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.answer = answer  # the service's answer body, for the log only (never shown)


# --------------------------------------------------------------------------- settings and key
def load_settings() -> dict:
    path = resolve_path(os.environ.get(ENV_SETTINGS) or DEFAULT_SETTINGS)
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"The model service settings file {path.name} could not be read: {exc}") from None
    s = doc.get("model_service_settings") if isinstance(doc, dict) else None
    if not isinstance(s, dict):
        raise ConfigError(f"The model service settings file {path.name} has no 'model_service_settings' section.")
    need = ("version", "enabled", "enabled_in_public_mode", "base_url", "api_key_env", "api_key_header",
            "secrets_file", "connect_timeout_seconds", "read_timeout_seconds", "max_retries",
            "models_cache_seconds", "log_file", "max_logged_answer_chars", "endpoints", "controls",
            "plausibility_labels", "volume_stability_labels", "features", "label", "note")
    missing = [k for k in need if k not in s]
    if missing:
        raise ConfigError(f"The model service settings file {path.name} is missing: {', '.join(missing)}.")
    eps = s["endpoints"]
    if not isinstance(eps, dict) or not all(k in eps for k in ("health", "models", "controls", "plausibility",
                                                                "volume_stability")):
        raise ConfigError(f"In {path.name}, endpoints needs health, models, controls, plausibility, volume_stability.")
    c = s["controls"]
    if not isinstance(c, dict) or str(c.get("engine")) not in [str(x) for x in c.get("allowed_engines") or []]:
        raise ConfigError(f"In {path.name}, controls.engine must be one of controls.allowed_engines.")
    f = s["features"]
    checks = {"credit_change": ("simple_pct", "log_pct"), "ratio_change": ("relative_pct", "pp"),
              "z_kind": ("signed", "absolute"), "missing_feature_policy": ("send_null", "skip_call")}
    for k, allowed in checks.items():
        if not isinstance(f, dict) or str(f.get(k)) not in allowed:
            raise ConfigError(f"In {path.name}, features.{k} must be one of: {', '.join(allowed)}.")
    if int(f.get("drift_quarters") or 0) < 1:
        raise ConfigError(f"In {path.name}, features.drift_quarters must be at least 1.")
    lg = (s.get("llm") or {}).get("languages") if isinstance(s.get("llm"), dict) else None
    if lg is not None:  # v1.4 (D-087)
        allowed = lg.get("allowed") if isinstance(lg, dict) else None
        if not isinstance(allowed, list) or not allowed or str(lg.get("default")) not in [str(x) for x in allowed]:
            raise ConfigError(f"In {path.name}, llm.languages needs a list 'allowed' and a 'default' among them.")
        for code in allowed:
            spec = lg.get(code)
            if not isinstance(spec, dict) or not (spec.get("system_prompt") is None
                                                  or isinstance(spec.get("system_prompt"), str)) \
                    or not isinstance(spec.get("user_suffix", ""), str):
                raise ConfigError(f"In {path.name}, llm.languages.{code} needs system_prompt (text or null) "
                                  f"and user_suffix (text).")
    return s


def _api_key(s: dict) -> Optional[str]:
    """Env variable (container), else the git-ignored secrets file (team PC). Never logged."""
    from api.secrets_env import read_secret  # noqa: PLC0415

    return read_secret(str(s["api_key_env"]), s.get("secrets_file"))


def service_url(s: dict) -> str:
    """Base URL + path prefix, each overridable by the environment variable named in the settings
    (deployment: e.g. AEGIS_MODEL_SERVICE_URL=http://aegis-api:8090 and AEGIS_MODEL_SERVICE_PREFIX= for
    the root). An empty prefix variable means "no prefix"; an unset one keeps the settings value."""
    base = os.environ.get(str(s.get("base_url_env") or ""), "").strip() or str(s["base_url"])
    pe = str(s.get("path_prefix_env") or "")
    prefix = os.environ[pe] if pe and pe in os.environ else str(s.get("path_prefix") or "")
    prefix = prefix.strip().strip("/")
    return base.rstrip("/") + (("/" + prefix) if prefix else "")


def _host(s: dict) -> Optional[str]:
    m = re.match(r"^[a-z]+://([^/]+)", service_url(s))
    return m.group(1) if m else None


def status(public: bool) -> dict:
    """Body of GET /api/model-service/status (no network call, never the key)."""
    try:
        s = load_settings()
    except ConfigError:
        return {"available": False, "reason_if_not": SETTINGS_BROKEN, "label": None, "note": None,
                "engine": None, "top_k": None, "service_host": None, "settings_version": None, "llm": None}
    reason = None
    if public and not s.get("enabled_in_public_mode"):
        reason = OFF_ONLINE
    elif not s.get("enabled"):
        reason = OFF_SETTINGS
    elif not _api_key(s):
        reason = NOT_SET_UP
    return {"available": reason is None, "reason_if_not": reason, "label": s["label"], "note": s["note"],
            "engine": s["controls"]["engine"], "top_k": int(s["controls"]["top_k"]), "service_host": _host(s),
            "settings_version": str(s["version"]), "llm": _llm_status(s, public)}


def _llm_status(s: dict, public: bool) -> Optional[dict]:
    """The language model has its own key (D-084): its availability does not depend on this service's key."""
    from api import llm_opinion  # noqa: PLC0415

    return llm_opinion.status_block(s, public)


def public_refusal(path: str) -> Optional[str]:
    """Public mode: the 403 message for the model-opinion routes when the service is off online."""
    if not re.fullmatch(r"/api/runs/[^/]+/(?:alerts/.+|quality)/model-opinion(?:/llm)?/?", path):
        return None
    try:
        s = load_settings()
    except ConfigError:
        return OFF_ONLINE
    return None if s.get("enabled_in_public_mode") else OFF_ONLINE


def _require_available(public: bool) -> dict:
    st = status(public)
    if not st["available"]:
        raise ModelServiceError(403 if st["reason_if_not"] == OFF_ONLINE else 503, st["reason_if_not"])
    return load_settings()


# --------------------------------------------------------------------------- HTTP
def make_transport():
    """The httpx transport. None = the real network. Tests replace this function with one returning an
    ``httpx.MockTransport``: the real service is never called in tests."""
    return None


def _client(s: dict, key: str):
    import httpx  # noqa: PLC0415

    timeout = httpx.Timeout(float(s["read_timeout_seconds"]), connect=float(s["connect_timeout_seconds"]))
    kw: dict[str, Any] = {"base_url": service_url(s) + "/",
                          "headers": {str(s["api_key_header"]): key, "Accept": "application/json"},
                          "timeout": timeout, "follow_redirects": False}
    transport = make_transport()
    if transport is not None:
        kw["transport"] = transport
    return httpx.Client(**kw)


def _request(client, s: dict, method: str, endpoint: str, payload: Optional[dict] = None) -> tuple[Any, dict]:
    """One request. Returns (parsed JSON answer, call info). Raises ModelServiceError (plain message)."""
    import httpx  # noqa: PLC0415

    path = str(endpoint).lstrip("/")
    info: dict[str, Any] = {"endpoint": "/" + path, "method": method, "status_code": None, "latency_ms": None,
                            "attempts": 0}
    tries = 1 + max(0, int(s["max_retries"]))
    resp = None
    t0 = time.perf_counter()
    for attempt in range(tries):
        info["attempts"] = attempt + 1
        try:
            resp = client.request(method, path, json=payload) if payload is not None else client.request(method, path)
            break
        except (httpx.ConnectError, httpx.ConnectTimeout):
            if attempt + 1 < tries:
                continue
            info["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
            raise ModelServiceError(503, NO_CONNECTION) from None
        except httpx.TimeoutException:
            info["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
            raise ModelServiceError(504, TIMEOUT) from None
        except httpx.TransportError:
            info["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
            raise ModelServiceError(503, NO_CONNECTION) from None
        except Exception as exc:  # noqa: BLE001 - plain message; only the error type is logged
            log.error("Model service call failed with an unexpected %s", type(exc).__name__)
            raise ModelServiceError(502, UNEXPECTED) from None
    info["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
    info["status_code"] = resp.status_code
    code = resp.status_code
    if code in (401, 403):
        raise ModelServiceError(503, KEY_REFUSED)
    if code in (400, 422):
        raise ModelServiceError(502, INPUT_REFUSED.format(code=code), _answer_for_log(resp, s))
    if code >= 400:
        raise ModelServiceError(502, SERVICE_ERROR.format(code=code), _answer_for_log(resp, s))
    try:
        return resp.json(), info
    except ValueError:
        raise ModelServiceError(502, BAD_ANSWER, _answer_for_log(resp, s)) from None


def _answer_for_log(resp, s: dict) -> Any:
    try:
        return resp.json()
    except ValueError:
        return {"not_json": resp.text[: int(s["max_logged_answer_chars"])]}


# --------------------------------------------------------------------------- tolerant parsers
_LABEL_KEYS = ("label", "prediction", "predicted_label", "predicted_class", "class", "verdict", "result",
               "status", "opinion", "category", "pred")
_PROB_KEYS = ("probabilities", "probability", "probas", "proba", "scores", "class_probabilities", "distribution")
_ID_KEYS = ("control_id", "id", "control", "code", "control_code", "label", "class")
_SCORE_KEYS = ("score", "probability", "prob", "confidence", "similarity", "p", "proba")
_NAME_KEYS = ("name", "control_name", "title", "label_text", "description")
_CTRL_ID = re.compile(r"^[A-Z]{2,4}-\d{1,3}$")


def _num(x: Any) -> Optional[float]:
    if isinstance(x, bool) or x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _walk(obj: Any, depth: int = 0, max_depth: int = 5):
    """Breadth-first walk: yields (key, value, parent) for every dict entry."""
    queue = deque([(obj, 0)])
    while queue:
        cur, d = queue.popleft()
        if isinstance(cur, dict):
            for k, v in cur.items():
                yield str(k), v, cur
                if d < max_depth and isinstance(v, (dict, list)):
                    queue.append((v, d + 1))
        elif isinstance(cur, list) and d < max_depth:
            for v in cur:
                if isinstance(v, (dict, list)):
                    queue.append((v, d + 1))


def _canon(value: Any, labels: list[str]) -> Optional[str]:
    if not isinstance(value, str):
        return None
    low = value.strip().lower()
    return next((lab for lab in labels if lab.lower() == low), None)


def parse_label_answer(answer: Any, labels: list[str]) -> Optional[dict]:
    """{label, probabilities, confidence, model_version} from any answer shape, or None when no allowed
    label can be found. Label: a value of a label-like key (label, prediction, class, verdict, ...),
    else any text equal to an allowed label, else the highest of the probabilities found."""
    labels = [str(x) for x in labels]
    if isinstance(answer, str):
        lab = _canon(answer, labels)
        return {"label": lab, "probabilities": None, "confidence": None, "model_version": None} if lab else None
    probs: Optional[dict] = None
    for k, v, _ in _walk(answer):
        if probs is None and isinstance(v, dict):
            found = {_canon(kk, labels): _num(vv) for kk, vv in v.items()}
            found = {kk: vv for kk, vv in found.items() if kk and vv is not None}
            if len(found) >= 2 or (found and k.lower() in _PROB_KEYS):
                probs = found
        if probs is None and k.lower() in _PROB_KEYS and isinstance(v, list):
            found = {}
            for item in v:
                if isinstance(item, dict):
                    lab = next((_canon(item.get(x), labels) for x in _ID_KEYS + ("label",) if _canon(item.get(x), labels)), None)
                    p = next((_num(item.get(x)) for x in _SCORE_KEYS if _num(item.get(x)) is not None), None)
                    if lab and p is not None:
                        found[lab] = p
            if found:
                probs = found
    label = None
    for k, v, _ in _walk(answer):
        if k.lower() in _LABEL_KEYS and _canon(v, labels):
            label = _canon(v, labels)
            break
    if label is None:
        for k, v, _ in _walk(answer):
            if _canon(v, labels):
                label = _canon(v, labels)
                break
    if label is None and isinstance(answer, list):
        label = next((_canon(x, labels) for x in answer if _canon(x, labels)), None)
    if label is None and probs:
        label = max(probs, key=lambda x: probs[x])
    if label is None:
        return None
    conf = probs.get(label) if probs else None
    if conf is None:
        for k, v, _ in _walk(answer):
            if k.lower() in ("confidence", "probability", "score") and _num(v) is not None:
                conf = _num(v)
                break
    conf_pct = _first_num(answer, "confidence_pct")
    if conf_pct is None and conf is not None and 0 <= conf <= 1:
        conf_pct = round(100.0 * conf, 2)
    return {"label": label, "probabilities": probs, "confidence": conf, "confidence_pct": conf_pct,
            "service_latency_ms": _first_num(answer, "latency_ms"), "model_version": _first_version(answer)}


def _first_num(answer: Any, key: str) -> Optional[float]:
    for k, v, _ in _walk(answer):
        if k.lower() == key and _num(v) is not None:
            return _num(v)
    return None


def _first_version(answer: Any) -> Optional[str]:
    for k, v, _ in _walk(answer):
        if "version" in k.lower() and isinstance(v, (str, int, float)) and not isinstance(v, bool):
            return str(v)
    return None


def _control_items(obj: Any) -> Optional[list[dict]]:
    """The first list of control-like items found (breadth first), as [{control_id, name, score}]."""
    def from_list(lst: list) -> list[dict]:
        out = []
        for item in lst:
            if isinstance(item, dict):
                cid = next((str(item[x]).strip() for x in _ID_KEYS if isinstance(item.get(x), str)
                            and _CTRL_ID.match(str(item[x]).strip())), None)
                if cid is None:
                    continue
                score = next((_num(item.get(x)) for x in _SCORE_KEYS if _num(item.get(x)) is not None), None)
                md = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
                name = next((str(src[x]).strip() for src in (md, item) for x in _CTRL_NAME_KEYS
                             if isinstance(src.get(x), str) and str(src[x]).strip() and str(src[x]).strip() != cid),
                            None)
                name_fr = next((str(src[x]).strip() for src in (md, item) for x in ("control_fr", "name_fr")
                                if isinstance(src.get(x), str) and str(src[x]).strip()), None)
                pct = _num(item.get("confidence_pct"))
                if pct is None and score is not None and 0 <= score <= 1:
                    pct = round(100.0 * score, 2)
                out.append({"control_id": cid, "name": name, "name_fr": name_fr, "score": score,
                            "confidence_pct": pct})
            elif isinstance(item, (list, tuple)) and item and isinstance(item[0], str) and _CTRL_ID.match(item[0].strip()):
                sc = _num(item[1]) if len(item) > 1 else None
                out.append({"control_id": item[0].strip(), "name": None, "name_fr": None, "score": sc,
                            "confidence_pct": round(100.0 * sc, 2) if sc is not None and 0 <= sc <= 1 else None})
            elif isinstance(item, str) and _CTRL_ID.match(item.strip()):
                out.append({"control_id": item.strip(), "name": None, "name_fr": None, "score": None,
                            "confidence_pct": None})
        return out

    def from_dict(d: dict) -> list[dict]:
        if d and all(isinstance(k, str) and _CTRL_ID.match(k.strip()) for k in d) \
                and all(_num(v) is not None for v in d.values()):
            return [{"control_id": k.strip(), "name": None, "name_fr": None, "score": _num(v),
                     "confidence_pct": round(100.0 * _num(v), 2) if 0 <= _num(v) <= 1 else None}
                    for k, v in d.items()]
        return []

    queue = deque([obj])
    seen = 0
    while queue and seen < 500:
        cur = queue.popleft()
        seen += 1
        if isinstance(cur, list):
            got = from_list(cur)
            if got:
                return got
            queue.extend(x for x in cur if isinstance(x, (dict, list)))
        elif isinstance(cur, dict):
            got = from_dict(cur)
            if got:
                return got
            queue.extend(v for v in cur.values() if isinstance(v, (dict, list)))
    return None


def parse_controls_answer(answer: Any, engine: str, allowed_engines: list[str], top_k: int) -> Optional[list[dict]]:
    """[{engine, top_control, top_confidence_pct, top: [{control_id, name, name_fr, score, confidence_pct}]}]
    or None when no control can be found. An answer with one part per engine (keys xlmr / tfidf) gives one
    entry per engine. Real shape (2026-12-15): ``{"engine": "both", "xlmr": {"text", "top_control",
    "confidence_pct", "predictions": [{"control_id", "probability", "confidence_pct", "metadata":
    {"control_en", "control_fr", ...}}]}, "tfidf": {...}}``."""
    parts: list[tuple[str, Any]] = []
    engines = [e for e in allowed_engines if e != "both"]
    if isinstance(answer, dict):
        holder = answer
        for k in ("results", "predictions", "engines", "by_engine"):
            if isinstance(answer.get(k), dict) and any(e in answer[k] for e in engines):
                holder = answer[k]
                break
        parts = [(e, holder[e]) for e in engines if e in holder]
    if not parts:
        parts = [(engine if engine != "both" else "combined", answer)]
    out = []
    for name, part in parts:
        items = _control_items(part)
        if not items:
            continue
        if all(i["score"] is not None for i in items):
            items = sorted(items, key=lambda i: -i["score"])
        top_id = part.get("top_control") if isinstance(part, dict) and isinstance(part.get("top_control"), str) else None
        top_pct = _num(part.get("confidence_pct")) if isinstance(part, dict) else None
        if top_pct is None or top_id is None:
            top_id, top_pct = top_id or items[0]["control_id"], top_pct if top_pct is not None else items[0]["confidence_pct"]
        out.append({"engine": name, "top_control": top_id, "top_confidence_pct": top_pct,
                    "top": items[: max(1, int(top_k))]})
    return out or None


def _versions(models: Any) -> dict:
    """What identifies the models, from the /models answer (logged as "model versions").

    Real shape (2026-12-15): ``{"service", "runtime_device", "registry": {"created_at", "gpu_device",
    "random_seed", "models": {name: {"algorithm", metrics..., "file" | "dir"}}}, ...}`` -> the service
    name, device, registry created_at / gpu / seed and, per registry model, its plain values (algorithm,
    file, validation metrics). Any other shape: every value whose key mentions version / trained /
    created / sha / hash (path -> value), the control catalogue skipped. At most 50 entries."""
    reg = models.get("registry") if isinstance(models, dict) else None
    if isinstance(reg, dict) and isinstance(reg.get("models"), dict):
        out: dict[str, Any] = {k: models.get(k) for k in ("service", "runtime_device", "version")
                               if isinstance(models.get(k), (str, int, float)) and not isinstance(models.get(k), bool)}
        out.update({f"registry_{k}": v for k, v in reg.items()
                    if k != "models" and isinstance(v, (str, int, float)) and not isinstance(v, bool)})
        out["models"] = {str(name): {k: v for k, v in m.items()
                                     if isinstance(v, (str, int, float)) and not isinstance(v, bool)}
                         for name, m in list(reg["models"].items())[:20] if isinstance(m, dict)}
        return out
    flat: dict[str, Any] = {}

    def rec(obj: Any, path: str, depth: int) -> None:
        if len(flat) >= 50 or depth > 5:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = str(k).lower()
                p = f"{path}.{k}" if path else str(k)
                if "catalog" in kl or kl in ("controls", "expected_features", "features"):
                    continue
                if isinstance(v, (dict, list)):
                    rec(v, p, depth + 1)
                elif any(w in kl for w in ("version", "trained", "created", "sha", "hash")) and not isinstance(v, bool):
                    flat[p] = v
        elif isinstance(obj, list):
            for n, v in enumerate(obj[:20]):
                name = v.get("name") or v.get("model") or v.get("id") if isinstance(v, dict) else None
                rec(v, f"{path}[{name or n}]", depth + 1)

    rec(models, "", 0)
    return flat


_CTRL_NAME_KEYS = ("name", "control_en", "control_name", "title", "label_en")


def _catalogue_names(models: Any, keys: tuple = _CTRL_NAME_KEYS) -> dict[str, str]:
    """Control ID -> name from the /models answer (tolerant; empty if not found). English by default;
    ``keys=("control_fr",)`` gives the French names. Real shape:
    ``controls.metadata = {"LD-01": {"control_en": ..., "control_fr": ...}, ...}``."""
    names: dict[str, str] = {}
    french = keys != _CTRL_NAME_KEYS
    for k, v, _ in _walk(models, max_depth=6):
        if isinstance(v, dict) and v and all(isinstance(c, str) and _CTRL_ID.match(c.strip()) for c in v):
            for cid, val in v.items():
                nm = val if isinstance(val, str) else next(
                    (val[x] for x in keys if isinstance(val, dict) and isinstance(val.get(x), str)
                     and val[x].strip()), None)
                if nm:
                    names.setdefault(cid.strip(), nm.strip())
        elif not french and ("catalog" in k.lower() or k.lower() == "controls") and isinstance(v, list):
            for item in _control_items(v) or []:
                if item.get("name"):
                    names.setdefault(item["control_id"], item["name"])
    return names


def _control_ids(models: Any) -> Optional[list[str]]:
    """The service's control catalogue IDs (real shape: controls.labels, 31 IDs; also the metadata keys).
    None when /models lists no control (then an ID cannot be checked)."""
    ids: set[str] = set()
    ctl = models.get("controls") if isinstance(models, dict) else None
    if isinstance(ctl, dict):
        ids |= {str(x).strip() for x in ctl.get("labels") or [] if isinstance(x, str) and _CTRL_ID.match(x.strip())}
        if isinstance(ctl.get("metadata"), dict):
            ids |= {str(k).strip() for k in ctl["metadata"] if isinstance(k, str) and _CTRL_ID.match(k.strip())}
    ids |= set(_catalogue_names(models))
    return sorted(ids) or None


def _expected_features(models: Any) -> dict[str, list[str]]:
    """{"plausibility": [...], "volume_stability": [...]} as listed by /models (empty when absent)."""
    out: dict[str, list[str]] = {}
    if isinstance(models, dict):
        for part in ("plausibility", "volume_stability"):
            feats = (models.get(part) or {}).get("features") if isinstance(models.get(part), dict) else None
            if isinstance(feats, list) and all(isinstance(x, str) for x in feats):
                out[part] = list(feats)
    return out


def _feature_mismatch(part: str, sent: dict, models: dict) -> Optional[str]:
    """Plain message when /models lists other input names than the ones AEGIS sends (still sent as is)."""
    exp = (models.get("expected_features") or {}).get(part)
    if not exp or set(exp) == set(sent):
        return None
    missing, extra = sorted(set(exp) - set(sent)), sorted(set(sent) - set(exp))
    return (f"The service lists other {part.replace('_', ' ')} inputs than AEGIS sends"
            + (f"; not sent: {', '.join(missing)}" if missing else "")
            + (f"; not expected: {', '.join(extra)}" if extra else "") + ".")


def _models_info(client, s: dict) -> dict:
    """/models answer summary (cached for models_cache_seconds). Transport errors and a refused key are
    raised (nothing else would work); a bad /models answer only leaves the versions empty."""
    key = service_url(s)
    hit = _models_cache.get(key)
    if hit and time.monotonic() - hit[0] < float(s["models_cache_seconds"]):
        return {**hit[1], "from_cache": True}
    try:
        answer, info = _request(client, s, "GET", s["endpoints"]["models"])
    except ModelServiceError as exc:
        if exc.message in (NO_CONNECTION, KEY_REFUSED, TIMEOUT):
            raise
        return {"versions": None, "sha256": None, "catalogue_names": {}, "catalogue_names_fr": {},
                "expected_features": {}, "control_ids": None,
                "error": exc.message, "from_cache": False}
    text = json.dumps(answer, sort_keys=True, ensure_ascii=False, default=str)
    out = {"versions": _versions(answer), "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
           "catalogue_names": _catalogue_names(answer), "catalogue_names_fr": _catalogue_names(answer, ("control_fr",)),
           "expected_features": _expected_features(answer), "control_ids": _control_ids(answer),
           "error": None, "latency_ms": info["latency_ms"],
           "from_cache": False}
    _models_cache[key] = (time.monotonic(), out)
    return out


# --------------------------------------------------------------------------- input mapping
def _clean_float(x: Any) -> Optional[float]:
    v = _num(x)
    return None if v is None else float(v)


def plausibility_inputs(run_dir: Path, alert: dict, s: dict) -> tuple[dict, dict, list[dict]]:
    """(features, sources, not_computed) for the alert's country and quarter, from the run's own clean
    data (stage2_clean.csv) and saved profile, with AEGIS's own detection code (M2 RobustZ.score_series,
    M4 Peers.deviations, the DT-03 implied-GDP formula). Nothing is invented: a value that cannot be
    computed is None and listed in not_computed with the reason."""
    import numpy as np  # noqa: PLC0415
    import pandas as pd  # noqa: PLC0415

    from aegis.detection.base import build_panel  # noqa: PLC0415
    from aegis.detection.peers import Peers  # noqa: PLC0415
    from aegis.detection.robust_z import RobustZ  # noqa: PLC0415
    from aegis.detection.rules import DEFAULT_CREDIT_SERIES, DEFAULT_RATIO_SERIES  # noqa: PLC0415
    from aegis.pipeline.review import run_profile  # noqa: PLC0415

    f = s["features"]
    feats: dict[str, Optional[float]] = {k: None for k in PLAUSIBILITY_FEATURES}
    src: dict[str, str] = {}
    why: dict[str, str] = {}

    def done() -> tuple[dict, dict, list[dict]]:
        return feats, src, [{"feature": k, "why": why.get(k, "not computed")} for k in PLAUSIBILITY_FEATURES
                            if feats[k] is None]

    country, period = alert.get("country"), alert.get("period")
    if not country or not period or not re.fullmatch(r"\d{4}-Q[1-4]", str(period)):
        for k in PLAUSIBILITY_FEATURES:
            why[k] = "the alert is not about one country and quarter (run-level alert)"
        return done()
    clean_path = Path(run_dir) / "stage2_clean.csv"
    try:
        profile = run_profile(run_dir)
        clean = pd.read_csv(clean_path, dtype={"period": str, "series_id": str, "country": str, "series": str})
    except (OSError, FileNotFoundError, ConfigError, ValueError):
        for k in PLAUSIBILITY_FEATURES:
            why[k] = "the run's cleaned data (stage2_clean.csv) or saved profile could not be read"
        return done()
    panel = build_panel(clean, profile)
    cs = profile.detection.rules.cross_series
    credit = str(getattr(cs, "credit_series", None) or DEFAULT_CREDIT_SERIES)
    ratio = str(getattr(cs, "ratio_series", None) or DEFAULT_RATIO_SERIES)
    cr, ra = panel.get(f"{country}.{credit}"), panel.get(f"{country}.{ratio}")

    def val(sd, j):
        return sd.value_at(j) if sd is not None and j >= 0 else None

    i = cr.index_of(str(period)) if cr is not None else (ra.index_of(str(period)) if ra is not None else None)
    if i is None:
        for k in PLAUSIBILITY_FEATURES:
            why[k] = f"{country} {credit}/{ratio} have no quarter {period} in the cleaned data"
        return done()

    # credit change
    c1, c0 = val(cr, i), val(cr, i - 1)
    if c1 is None or c0 is None or c1 <= 0 or c0 <= 0:
        why["credit_chg_pct"] = f"{country}.{credit} has no positive value for {period} and the quarter before"
    elif f["credit_change"] == "log_pct":
        feats["credit_chg_pct"] = 100.0 * math.log(c1 / c0)
        src["credit_chg_pct"] = f"100 x ln({country}.{credit} {period} / previous quarter), as M2 (stage2_clean.csv)"
    else:
        feats["credit_chg_pct"] = 100.0 * (c1 / c0 - 1.0)
        src["credit_chg_pct"] = f"100 x ({country}.{credit} {period} / previous quarter - 1) (stage2_clean.csv)"
    # ratio change
    r1, r0 = val(ra, i), val(ra, i - 1)
    if r1 is None or r0 is None:
        why["ratio_chg_pct"] = f"{country}.{ratio} has no value for {period} and the quarter before"
    elif f["ratio_change"] == "pp":
        feats["ratio_chg_pct"] = r1 - r0
        src["ratio_chg_pct"] = f"{country}.{ratio} {period} minus previous quarter, percentage points (stage2_clean.csv)"
    elif r0 <= 0:
        why["ratio_chg_pct"] = f"{country}.{ratio} is zero or negative in the quarter before {period}"
    else:
        feats["ratio_chg_pct"] = 100.0 * (r1 / r0 - 1.0)
        src["ratio_chg_pct"] = f"100 x ({country}.{ratio} {period} / previous quarter - 1) (stage2_clean.csv)"
    # implied GDP (DT-03 formula: implied GDP = credit / ratio x 100)
    if None in (c1, c0, r1, r0) or min(c1, c0, r1, r0) <= 0:
        why["implied_gdp_chg_pct"] = "needs positive credit and ratio values for the quarter and the one before"
    else:
        g1, g0 = c1 / r1 * 100.0, c0 / r0 * 100.0
        feats["implied_gdp_chg_pct"] = 100.0 * (g1 / g0 - 1.0)
        src["implied_gdp_chg_pct"] = "implied GDP = credit / ratio x 100 (rule DT-03); 100 x (this quarter / previous - 1)"
    # M2 robust z
    m2 = RobustZ(profile)
    for name, sd, sname in (("credit_z", cr, credit), ("ratio_z", ra, ratio)):
        if sd is None:
            why[name] = f"{country}.{sname} is not in the cleaned data"
            continue
        sc = m2.score_series(sd).get(i)
        if sc is None:
            why[name] = (f"M2 cannot score {country}.{sname} in {period} (no change or fewer than "
                         f"{int(profile.detection.robust_z.min_history)} earlier changes)")
        elif not sc.get("spread"):
            why[name] = f"M2: the earlier changes of {country}.{sname} are all identical (no spread)"
        else:
            feats[name] = ((sc["change"] - sc["median"]) / sc["spread"] if f["z_kind"] == "signed"
                           else sc["score"])
            src[name] = (f"M2 robust z of the {sd.change_kind} change of {country}.{sname} in {period} vs its previous "
                         f"{sc['window_used']} changes ({'signed: (change - median) / spread' if f['z_kind'] == 'signed' else 'M2 score |change - median| / spread'})")
    # M4 peer deviation
    m4 = Peers(profile)
    countries = list(profile.countries)
    for name, sname in (("peer_dev_credit", credit), ("peer_dev_ratio", ratio)):
        group = [panel[sid] for sid in sorted(panel) if panel[sid].series == sname and panel[sid].country in countries]
        sid = f"{country}.{sname}"
        if sid not in {g.series_id for g in group}:
            why[name] = f"{sid} is not in the cleaned data or its country is not in the profile"
            continue
        if len(group) < 3:
            why[name] = f"only {len(group)} countries have {sname}; M4 needs at least 3 for a peer median"
            continue
        dev, _info = m4.deviations(group)
        d = dev[sid][i] if i < len(dev[sid]) else float("nan")
        if np.isnan(d):
            why[name] = f"no peer median for {sid} in {period} (own change missing or too few peers that quarter)"
        else:
            feats[name] = float(d)
            unit = "log % points" if panel[sid].change_kind == "log_pct" else "percentage points"
            src[name] = f"M4: change of {sid} minus the median change of the other countries in {period} ({unit})"
    feats = {k: _clean_float(v) for k, v in feats.items()}
    return done()


def volume_inputs(run_dir: Path, s: dict) -> tuple[dict, dict, list[dict]]:
    """(features, sources, not_computed) for volume stability, from stage1_load.json, stage2_quality.json
    and stage2_clean.csv of the run."""
    from aegis import io_utils  # noqa: PLC0415
    from aegis.config import index_to_period, period_to_index  # noqa: PLC0415

    run_dir = Path(run_dir)
    feats: dict[str, Optional[float]] = {k: None for k in VOLUME_FEATURES}
    src: dict[str, str] = {}
    why: dict[str, str] = {}
    q_path, l_path = run_dir / "stage2_quality.json", run_dir / "stage1_load.json"
    if not q_path.is_file():
        raise ModelServiceError(404, NO_QUALITY)
    try:
        q = io_utils.read_json(q_path)
    except (OSError, ValueError):
        raise ModelServiceError(404, NO_QUALITY) from None
    load = {}
    if l_path.is_file():
        try:
            load = io_utils.read_json(l_path) or {}
        except (OSError, ValueError):
            load = {}
    counts = q.get("counts") or {}
    # row_ratio_vs_baseline
    rows, expected = _num(load.get("row_count")), _num(load.get("expected_rows"))
    if rows is None or not expected:
        why["row_ratio_vs_baseline"] = "stage1_load.json has no row count or expected rows"
    else:
        feats["row_ratio_vs_baseline"] = rows / expected
        src["row_ratio_vs_baseline"] = "rows received / expected rows of the profile (stage1_load.json row_count / expected_rows, check LD-04)"
    # missing_rate_pct
    summ = [x for x in (q.get("series_summary") or []) if isinstance(x, dict)]
    total = sum(int(x.get("expected_periods") or 0) for x in summ)
    if not summ or total <= 0:
        why["missing_rate_pct"] = "stage2_quality.json has no series summary"
    else:
        miss = sum(len(x.get("missing_periods") or []) + len(x.get("empty_value_periods") or []) for x in summ)
        feats["missing_rate_pct"] = 100.0 * miss / total
        src["missing_rate_pct"] = ("100 x (missing quarters + empty values) / (expected series x expected quarters) "
                                   "(stage2_quality.json series_summary, check DQ-01)")
    # duplicate_rate_pct
    dup = _num((counts.get("excluded_by_reason") or {}).get("duplicate"))
    rows_in = _num(counts.get("rows_in"))
    if dup is None or not rows_in:
        why["duplicate_rate_pct"] = "stage2_quality.json has no duplicate count or rows in"
    else:
        feats["duplicate_rate_pct"] = 100.0 * dup / rows_in
        src["duplicate_rate_pct"] = "100 x duplicate rows set aside / rows in (stage2_quality.json, check DQ-02)"
    # drift_4q_pct
    nq = int(s["features"]["drift_quarters"])
    try:
        import pandas as pd  # noqa: PLC0415

        from aegis.pipeline.review import run_profile  # noqa: PLC0415

        last = str(run_profile(run_dir).periods.last)
        before = index_to_period(period_to_index(last) - nq)
        clean = pd.read_csv(run_dir / str(q.get("clean_file") or "stage2_clean.csv"), dtype={"period": str})
        vc = clean["period"].astype(str).value_counts()
        n_last, n_before = int(vc.get(last, 0)), int(vc.get(before, 0))
        if n_before == 0:
            why["drift_4q_pct"] = f"no rows in {before} to compare with"
        else:
            feats["drift_4q_pct"] = 100.0 * (n_last / n_before - 1.0)
            src["drift_4q_pct"] = (f"100 x (rows in {last} / rows in {before} - 1): change in the number of "
                                   f"observations over {nq} quarters (stage2_clean.csv, last quarter of the profile)")
    except Exception as exc:  # noqa: BLE001 - not computable is reported, never a failure
        why["drift_4q_pct"] = f"the cleaned data or saved profile could not be read ({type(exc).__name__})"
    feats = {k: _clean_float(v) for k, v in feats.items()}
    return feats, src, [{"feature": k, "why": why.get(k, "not computed")} for k in VOLUME_FEATURES if feats[k] is None]


# --------------------------------------------------------------------------- log (append-only)
def log_path(run_dir: Path, s: dict) -> Path:
    return Path(run_dir) / str(s["log_file"])


def read_log(run_dir: Path, s: Optional[dict] = None) -> list[dict]:
    s = s or load_settings()
    p = log_path(run_dir, s)
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def _scrub(obj: Any, key: Optional[str]) -> Any:
    """Defence in depth: should the key ever appear in an answer, it is removed before logging/returning."""
    if not key:
        return obj
    text = json.dumps(obj, ensure_ascii=False, default=str)
    if key not in text:
        return obj
    return json.loads(text.replace(key, "[removed]"))


def _append(run_dir: Path, s: dict, rec: dict) -> None:
    from aegis import io_utils  # noqa: PLC0415

    with _lock:
        io_utils.append_jsonl(log_path(run_dir, s), rec)


def _now(run_dir: Path):
    """Server time in the run profile's time zone (as review decisions), else local time."""
    from datetime import datetime  # noqa: PLC0415
    from zoneinfo import ZoneInfo  # noqa: PLC0415

    try:
        from aegis.pipeline.review import run_profile  # noqa: PLC0415

        return datetime.now(ZoneInfo(run_profile(run_dir).review.timezone))
    except Exception:  # noqa: BLE001
        return datetime.now().astimezone()


def _new_record(run_dir: Path, s: dict, target: dict, email: str) -> dict:
    now = _now(run_dir)
    return {"type": "model_opinion", "opinion_id": f"MO-{now:%Y%m%d-%H%M%S}-{_secrets.token_hex(4)}",
            "run_id": Path(run_dir).name, "target": target, "at": now.isoformat(timespec="seconds"), "by": email,
            "service": {"url": service_url(s), "settings_version": str(s["version"])},
            "model_versions": None, "models_answer_sha256": None, "calls": [], "ok": False, "error": None,
            "experimental": True}


# --------------------------------------------------------------------------- one part (call + parse)
def _call_part(client, s: dict, endpoint_key: str, payload: dict, parse) -> tuple[dict, dict]:
    """(part result, logged call). Never raises ModelServiceError (it is put in the result)."""
    call: dict[str, Any] = {"part": endpoint_key, "endpoint": s["endpoints"][endpoint_key], "request": payload,
                            "status_code": None, "latency_ms": None, "ok": False, "answer": None, "parsed": None,
                            "error": None}
    try:
        answer, info = _request(client, s, "POST", s["endpoints"][endpoint_key], payload)
    except ModelServiceError as exc:
        call.update(error=exc.message, answer=exc.answer)
        return {"ok": False, "error": exc.message, "status": exc.status}, call
    call.update(status_code=info["status_code"], latency_ms=info["latency_ms"], answer=answer)
    parsed = parse(answer)
    if parsed is None:
        call["error"] = BAD_ANSWER
        return {"ok": False, "error": BAD_ANSWER, "status": 502, "latency_ms": info["latency_ms"]}, call
    call.update(ok=True, parsed=parsed)
    return {"ok": True, "error": None, "latency_ms": info["latency_ms"], "parsed": parsed}, call


def _finish(run_dir: Path, s: dict, rec: dict, key: str) -> None:
    _append(run_dir, s, _scrub(rec, key))


def _fail_all(parts: list[dict]) -> Optional[ModelServiceError]:
    """When every attempted part failed: the error to return (the first one)."""
    tried = [p for p in parts if not p.get("skipped")]
    if tried and all(not p["ok"] for p in tried):
        first = tried[0]
        return ModelServiceError(int(first.get("status") or 502), first["error"])
    return None


# --------------------------------------------------------------------------- alert opinion
def alert_opinion(run_dir: Path, alert_id: str, email: str, public: bool) -> dict:
    """Plausibility of the alert's quarter + the controls sorter on its summary. Logged; never changes
    the alert. Raises ModelServiceError with a plain message."""
    from api import alerts_view  # noqa: PLC0415

    s = _require_available(public)
    alert = next((a for a in alerts_view.load_alerts(run_dir)["alerts"] if a.get("alert_id") == alert_id), None)
    if alert is None:
        raise ModelServiceError(404, NOT_AN_ALERT.format(aid=alert_id))
    key = _api_key(s) or ""
    feats, src, missing = plausibility_inputs(run_dir, alert, s)
    text = str(alert.get("summary") or "").strip()
    cs = s["controls"]
    rec = _new_record(run_dir, s, {"kind": "alert", "alert_id": alert_id, "country": alert.get("country"),
                                   "period": alert.get("period"), "series_id": alert.get("series_id"),
                                   "method": alert.get("method")}, email)
    messages: list[str] = [f"{m['feature']} could not be computed: {m['why']}" for m in missing]
    plaus: dict[str, Any] = {"inputs": feats, "sources": src, "not_computed": missing, "skipped": False}
    controls: dict[str, Any] = {"engine": cs["engine"], "top_k": int(cs["top_k"]), "text_sent": text or None,
                                "skipped": False}
    all_null = all(v is None for v in feats.values())
    skip_plaus = all_null or (missing and s["features"]["missing_feature_policy"] == "skip_call")
    if skip_plaus:
        plaus.update(skipped=True, ok=False, error=NO_FEATURES if all_null else
                     "Not asked: some values could not be computed and the settings say not to send incomplete inputs.")
        messages.append("Plausibility: " + plaus["error"] + " " + NOTHING_SENT)
    if not text:
        controls.update(skipped=True, ok=False, error=NO_TEXT)
        messages.append(NO_TEXT)
    if skip_plaus and controls["skipped"]:
        msg = plaus["error"] + " " + NO_TEXT + " " + NOTHING_SENT
        rec.update(error=msg, plausibility_inputs={"inputs": feats, "sources": src, "not_computed": missing},
                   plausibility={"ok": False, "skipped": True, "error": plaus["error"]},
                   controls={"ok": False, "skipped": True, "error": NO_TEXT})
        _finish(run_dir, s, rec, key)
        raise ModelServiceError(422, msg)
    try:
        with _client(s, key) as client:
            try:
                models = _models_info(client, s)
            except ModelServiceError as exc:
                rec.update(error=exc.message, calls=[{"part": "models", "endpoint": s["endpoints"]["models"],
                                                      "ok": False, "error": exc.message}])
                rec["plausibility_inputs"] = {"inputs": feats, "sources": src, "not_computed": missing}
                _finish(run_dir, s, rec, key)
                raise
            rec.update(model_versions=models.get("versions"), models_answer_sha256=models.get("sha256"))
            mism = None if skip_plaus else _feature_mismatch("plausibility", feats, models)
            if mism:
                messages.append(mism)
                rec["feature_check"] = mism
            if not skip_plaus:
                part, call = _call_part(client, s, "plausibility", dict(feats),
                                        lambda a: parse_label_answer(a, s["plausibility_labels"]))
                rec["calls"].append(call)
                plaus.update(part)
            if not controls["skipped"]:
                payload = {"text": text, "engine": cs["engine"], "top_k": int(cs["top_k"])}
                part, call = _call_part(client, s, "controls", payload,
                                        lambda a: parse_controls_answer(a, cs["engine"], cs["allowed_engines"],
                                                                        int(cs["top_k"])))
                rec["calls"].append(call)
                controls.update(part)
    except ModelServiceError:
        raise
    except Exception as exc:  # noqa: BLE001 - plain message; only the error type is logged
        log.error("Model opinion failed with an unexpected %s", type(exc).__name__)
        rec["error"] = UNEXPECTED
        _finish(run_dir, s, rec, key)
        raise ModelServiceError(502, UNEXPECTED) from None
    # parsed parts -> screen shape
    p = plaus.pop("parsed", None) or {}
    plaus.update(label=p.get("label"), probabilities=p.get("probabilities"), confidence=p.get("confidence"),
                 confidence_pct=p.get("confidence_pct"), service_latency_ms=p.get("service_latency_ms"),
                 model_version=p.get("model_version"))
    c = controls.pop("parsed", None) or []
    names = models.get("catalogue_names") or {}
    names_fr = models.get("catalogue_names_fr") or {}
    aegis_names = _aegis_control_names(run_dir)
    below = _num(cs.get("unsure_below_pct"))
    for eng in c:
        for item in eng["top"]:
            item["name"] = item.get("name") or names.get(item["control_id"]) or aegis_names.get(item["control_id"])
            item["name_fr"] = item.get("name_fr") or names_fr.get(item["control_id"])
            item["in_aegis_catalogue"] = item["control_id"] in aegis_names
        pct = eng.get("top_confidence_pct")
        eng["unsure"] = bool(below is not None and pct is not None and pct < below)
        eng["hint"] = cs.get("unsure_hint") if eng["unsure"] else None
    controls["unsure_below_pct"] = below
    controls["engines"] = c
    for part in (plaus, controls):
        part.setdefault("ok", False)
        part.setdefault("error", None)
        part.setdefault("latency_ms", None)
    err = _fail_all([plaus, controls])
    for part in (plaus, controls):
        part.pop("status", None)
    rec.update(ok=err is None and (plaus["ok"] or controls["ok"]), error=err.message if err else None,
               plausibility={k: plaus.get(k) for k in ("ok", "skipped", "label", "probabilities", "confidence",
                                                       "confidence_pct", "model_version", "error")},
               plausibility_inputs={"inputs": feats, "sources": src, "not_computed": missing},
               controls={"ok": controls["ok"], "skipped": controls["skipped"], "engines": c,
                         "error": controls["error"]})
    _finish(run_dir, s, rec, key)
    if err is not None:
        raise err
    _team_french_names(c)  # after the log is written: display only (D-086)
    out = {"opinion_id": rec["opinion_id"], "run_id": rec["run_id"], "alert_id": alert_id, "at": rec["at"],
           "label": s["label"], "note": s["note"], "experimental": True, "changes_nothing": True,
           "plausibility": plaus, "controls": controls, "model_versions": rec["model_versions"],
           "messages": messages}
    return _scrub(out, key)


def _team_french_names(engines: list[dict]) -> None:
    """French control names of the team's list (config/french_texts_v1.0.yaml, D-086) on the screen
    answer, so the screens, the catalogue and the language model use the same names; the service's
    own French name is kept when the list has none. Never written to the log."""
    try:
        from aegis.pipeline.explain_fr import control_names_fr  # noqa: PLC0415

        names = control_names_fr()
    except Exception:  # noqa: BLE001
        return
    for eng in engines or []:
        for item in eng.get("top") or []:
            if isinstance(item, dict) and names.get(str(item.get("control_id") or "").upper()):
                item["name_fr"] = names[str(item["control_id"]).upper()]


def _aegis_control_names(run_dir: Path) -> dict[str, str]:
    try:
        from aegis.pipeline.review import run_catalogue  # noqa: PLC0415

        return {c.id: c.name for c in run_catalogue(run_dir).controls}
    except Exception:  # noqa: BLE001
        return {}


# --------------------------------------------------------------------------- quality opinion
def quality_opinion(run_dir: Path, email: str, public: bool) -> dict:
    """Volume stability of the run's data from its stage 1/2 numbers. Logged; changes nothing."""
    s = _require_available(public)
    key = _api_key(s) or ""
    feats, src, missing = volume_inputs(run_dir, s)
    rec = _new_record(run_dir, s, {"kind": "quality"}, email)
    rec["volume_inputs"] = {"inputs": feats, "sources": src, "not_computed": missing}
    messages = [f"{m['feature']} could not be computed: {m['why']}" for m in missing]
    vol: dict[str, Any] = {"inputs": feats, "sources": src, "not_computed": missing, "skipped": False}
    if all(v is None for v in feats.values()) or (missing and s["features"]["missing_feature_policy"] == "skip_call"):
        msg = ("AEGIS could not compute the values the volume-stability model needs." if
               all(v is None for v in feats.values()) else
               "Not asked: some values could not be computed and the settings say not to send incomplete inputs.")
        rec.update(error=msg, volume_stability={"ok": False, "skipped": True, "error": msg})
        _finish(run_dir, s, rec, key)
        raise ModelServiceError(422, msg + " " + NOTHING_SENT)
    try:
        with _client(s, key) as client:
            try:
                models = _models_info(client, s)
            except ModelServiceError as exc:
                rec.update(error=exc.message, calls=[{"part": "models", "endpoint": s["endpoints"]["models"],
                                                      "ok": False, "error": exc.message}])
                _finish(run_dir, s, rec, key)
                raise
            rec.update(model_versions=models.get("versions"), models_answer_sha256=models.get("sha256"))
            mism = _feature_mismatch("volume_stability", feats, models)
            if mism:
                messages.append(mism)
                rec["feature_check"] = mism
            part, call = _call_part(client, s, "volume_stability", dict(feats),
                                    lambda a: parse_label_answer(a, s["volume_stability_labels"]))
            rec["calls"].append(call)
            vol.update(part)
    except ModelServiceError:
        raise
    except Exception as exc:  # noqa: BLE001
        log.error("Volume opinion failed with an unexpected %s", type(exc).__name__)
        rec["error"] = UNEXPECTED
        _finish(run_dir, s, rec, key)
        raise ModelServiceError(502, UNEXPECTED) from None
    p = vol.pop("parsed", None) or {}
    status_code = vol.pop("status", None)
    vol.update(label=p.get("label"), probabilities=p.get("probabilities"), confidence=p.get("confidence"),
               confidence_pct=p.get("confidence_pct"), service_latency_ms=p.get("service_latency_ms"),
               model_version=p.get("model_version"))
    vol.setdefault("latency_ms", None)
    rec.update(ok=bool(vol["ok"]), error=vol.get("error"),
               volume_stability={k: vol.get(k) for k in ("ok", "skipped", "label", "probabilities", "confidence",
                                                         "confidence_pct", "model_version", "error")})
    _finish(run_dir, s, rec, key)
    if not vol["ok"]:
        raise ModelServiceError(int(status_code or 502), vol["error"])
    out = {"opinion_id": rec["opinion_id"], "run_id": rec["run_id"], "at": rec["at"], "label": s["label"],
           "note": s["note"], "experimental": True, "changes_nothing": True, "volume_stability": vol,
           "model_versions": rec["model_versions"], "messages": messages}
    return _scrub(out, key)


# --------------------------------------------------------------------------- live check (no run)
def check(public: bool) -> dict:
    """GET /health and /models now (for the status screen). Not written to any run."""
    from api import llm_opinion  # noqa: PLC0415

    st = status(public)
    if not st["available"] and st["reason_if_not"] != NOT_SET_UP:
        return {**st, "check": None}
    s = load_settings()
    key = _api_key(s) or ""
    res: dict[str, Any] = {"reachable": False, "health": None, "model_versions": None, "latency_ms": None,
                           "error": None}
    if not key:     # this service has no key here; the language model (own key) is still checked
        res.update(error=NOT_SET_UP, llm=llm_opinion.check_block(s))
        return {**st, "check": res}
    try:
        with _client(s, key) as client:
            health, info = _request(client, s, "GET", s["endpoints"]["health"])
            res.update(reachable=True, health=health, latency_ms=info["latency_ms"])
            _models_cache.pop(service_url(s), None)
            res["model_versions"] = _models_info(client, s).get("versions")
    except ModelServiceError as exc:
        res["error"] = exc.message
    except Exception as exc:  # noqa: BLE001
        log.error("Model service check failed with an unexpected %s", type(exc).__name__)
        res["error"] = UNEXPECTED
    res["llm"] = llm_opinion.check_block(s)
    return _scrub({**st, "check": res}, key)


def summary(run_dir: Path) -> dict:
    """How many opinions this run has (for the evidence screen): calls, ok, failed, log file name."""
    s = load_settings()
    recs = [r for r in read_log(run_dir, s) if r.get("type") == "model_opinion"]
    return {"opinions": len(recs), "ok": sum(1 for r in recs if r.get("ok")),
            "failed": sum(1 for r in recs if not r.get("ok")),
            "log_file": str(s["log_file"]) if log_path(run_dir, s).is_file() else None}


__all__ = ["ModelServiceError", "load_settings", "status", "public_refusal", "make_transport", "parse_label_answer",
           "parse_controls_answer", "plausibility_inputs", "volume_inputs", "alert_opinion", "quality_opinion",
           "check", "summary", "read_log", "PLAUSIBILITY_FEATURES", "VOLUME_FEATURES"]
