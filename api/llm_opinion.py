"""Language model opinion on one alert (decision D-084): the team's fine-tuned Ollama model.

A third experimental model opinion, next to the plausibility and controls models of api/model_service.py.
On click only, as a background job (one answer takes 34-49 s): POST {llm base}/api/chat with ITS OWN
key (llm.api_key_env = MINISTRAL_MODEL_API_KEY, never the model service key), the model named in the settings and ONE user message that AEGIS builds from that
alert only (country, series, quarter, why flagged, the AEGIS explanation, score vs limit, question).
The system prompt (the 31 controls) and temperature 0 are in the server's Modelfile.

The answer must be the JSON {control_name, stage, nature, explanation, control_id, recommended_action}
(French). It is checked strictly: JSON (also inside ``` fences), every required key a text, control_id
in the model service's catalogue (/models; else flagged "unknown_control" but shown), explanation word
count (flagged "over_80_words" above the limit, never cut), and compared with the alert's own AEGIS control.
An unreadable answer fails the job with a plain message; the raw text is logged (capped).

Every answer (and every failure) is appended to runs/<run_id>/model_opinions.jsonl with kind "llm":
model, digest (from /api/tags), exact input text, raw answer, parsed fields, flags, latency, who, when.
Never a key (both keys are scrubbed). Nothing else changes: no score, ranking, review or evidence rule reads it.
On practice-data (test) runs too since settings v1.3 (D-085); v1.2 refused them (D-084).

Answer language (D-087, settings v1.4 ``llm.languages``): every question carries the screen's language
(fr / en). French = exactly the request of v1.3 (no system message: the server's French Modelfile prompt).
English = an English SYSTEM message (it replaces the Modelfile prompt; asking in the user message alone
does not work) + a short user suffix. The log records lang and the system prompt's sha256; an answer that
looks written in the other language is flagged "language_not_followed" (shown, never hidden).

Control names in both languages (D-086): every answer served (also old ones read back from the log) gets
control_name_en / control_name_fr / stage_en / stage_fr for its control_id, computed when served and never
written to the log; the model's own fields stay as it wrote them.

Settings: the ``llm`` block of config/model_service_settings_v1.4.yaml.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from api import model_service as ms

log = logging.getLogger("aegis.api.llm_opinion")

RUNNING, DONE, FAILED = "RUNNING", "DONE", "FAILED"
KIND = "llm"
NO_LLM_SETTINGS = "The language model is not set up in the settings."

_busy = threading.Lock()          # one language-model answer at a time per server
_jobs: dict[str, "LlmJob"] = {}
_jobs_lock = threading.Lock()
_tags_cache: dict[str, tuple[float, Any]] = {}


# --------------------------------------------------------------------------- settings / availability
def llm_settings(s: dict) -> Optional[dict]:
    m = s.get("llm")
    return m if isinstance(m, dict) else None


def llm_base_url(s: dict) -> str:
    """The LLM server: env override (llm.base_url_env), else llm.base_url, else the model service base URL
    (with its own env override) WITHOUT the path prefix (Ollama answers at /api/...)."""
    import os  # noqa: PLC0415

    m = llm_settings(s) or {}
    env = os.environ.get(str(m.get("base_url_env") or ""), "").strip()
    if env:
        return env.rstrip("/")
    if m.get("base_url"):
        return str(m["base_url"]).rstrip("/")
    base = os.environ.get(str(s.get("base_url_env") or ""), "").strip() or str(s["base_url"])
    return base.rstrip("/")


def llm_key(s: dict) -> Optional[str]:
    """The language model key: env variable llm.api_key_env, else the secrets file. No fallback to the
    model service key (the two may differ after a rotation). Never logged."""
    from api.secrets_env import read_secret  # noqa: PLC0415

    m = llm_settings(s) or {}
    if not m.get("api_key_env"):
        return None
    return read_secret(str(m["api_key_env"]), m.get("secrets_file") or s.get("secrets_file"))


def _scrub_keys(obj: Any, s: dict) -> Any:
    """Removes both keys (language model and model service) should either ever appear."""
    for k in (llm_key(s), ms._api_key(s)):
        obj = ms._scrub(obj, k)
    return obj


def _reason(s: dict, public: bool) -> tuple[Optional[str], int]:
    """(plain reason or None, HTTP status for a refusal): settings, online switch, enabled, key."""
    m = llm_settings(s)
    if m is None:
        return NO_LLM_SETTINGS, 503
    if public and not s.get("enabled_in_public_mode"):
        return ms.OFF_ONLINE, 403
    if not s.get("enabled"):
        return ms.OFF_SETTINGS, 503
    if not m.get("enabled"):
        return str(m.get("switched_off")), 503
    if not llm_key(s):
        return str(m.get("key_not_set")), 503
    return None, 200


def status_block(s: dict, public: bool) -> Optional[dict]:
    """The ``llm`` part of GET /api/model-service/status (no network call, never the key)."""
    m = llm_settings(s)
    if m is None:
        return None
    reason, _ = _reason(s, public)
    return {"available": reason is None, "reason_if_not": reason, "model": m.get("model"),
            "label": m.get("label"), "note": m.get("note"), "allowed_datasets": list(m.get("allowed_datasets") or []),
            "busy": _busy.locked()}


def availability(run_dir: Optional[Path], public: bool) -> tuple[bool, Optional[str], int]:
    """(available, plain reason or None, HTTP status for a refusal) for asking on this run."""
    try:
        s = ms.load_settings()
    except ms.ConfigError:
        return False, ms.SETTINGS_BROKEN, 503
    m = llm_settings(s) or {}
    reason, code = _reason(s, public)
    if reason is not None:
        return False, reason, code
    if run_dir is not None:
        ds = _dataset(run_dir)
        if ds in [str(x) for x in m.get("practice_datasets") or []]:
            return False, str(m.get("practice_refusal")), 403
        if ds not in [str(x) for x in m.get("allowed_datasets") or []]:
            return False, str(m.get("dataset_refusal")), 403
    return True, None, 200


def _dataset(run_dir: Path) -> Optional[str]:
    from aegis import io_utils  # noqa: PLC0415

    try:
        ident = io_utils.read_json(Path(run_dir) / "run.json")
    except (OSError, ValueError):
        return None
    return str(ident.get("dataset")) if isinstance(ident, dict) and ident.get("dataset") else None


# --------------------------------------------------------------------------- answer language (D-087)
LANGUAGE_REFUSED = "The answer language must be one of: {allowed}."


def languages(s: dict) -> dict:
    """{allowed: [...], default: str, <lang>: {system_prompt, user_suffix}} from llm.languages. Without
    the block (settings up to v1.3): French only behaviour for every language (no system message, no
    suffix), fr and en accepted, default fr."""
    m = llm_settings(s) or {}
    lg = m.get("languages")
    if not isinstance(lg, dict):
        return {"allowed": ["fr", "en"], "default": "fr", "fr": {}, "en": {}}
    allowed = [str(x).strip().lower() for x in lg.get("allowed") or [] if str(x).strip()]
    out: dict[str, Any] = {"allowed": allowed, "default": str(lg.get("default") or (allowed or ["fr"])[0]).lower(),
                           "refused": lg.get("refused")}
    for code in allowed:
        out[code] = lg.get(code) if isinstance(lg.get(code), dict) else {}
    return out


def resolve_lang(s: dict, lang: Any) -> str:
    """The answer language: the given one (fr / en, any case) or the default. Raises
    ms.ModelServiceError(422) with a plain message for a language not allowed."""
    lg = languages(s)
    if lang is None or (isinstance(lang, str) and not lang.strip()):
        return lg["default"]
    code = str(lang).strip().lower()
    if code not in lg["allowed"]:
        msg = str(lg.get("refused") or LANGUAGE_REFUSED).format(allowed=", ".join(lg["allowed"]))
        raise ms.ModelServiceError(422, msg)
    return code


def lang_request(s: dict, lang: str) -> tuple[Optional[str], str]:
    """(system prompt or None, user suffix) for this language."""
    spec = languages(s).get(lang) or {}
    sp = spec.get("system_prompt")
    sp = str(sp).strip() if isinstance(sp, str) and sp.strip() else None
    suffix = spec.get("user_suffix")
    return sp, (str(suffix).strip() if isinstance(suffix, str) else "")


_FR_WORDS = {"le", "la", "les", "des", "du", "de", "est", "et", "une", "un", "pour", "dans", "avec", "sur", "que",
             "qui", "pas", "ce", "cette", "au", "aux", "en", "ou", "par", "il", "sont", "être", "vérifier"}
_EN_WORDS = {"the", "and", "is", "of", "to", "with", "for", "this", "that", "should", "are", "be", "in",
             "check", "data", "it", "was", "which", "from", "by", "an", "has", "not"}


def looks_like(text: str) -> Optional[str]:
    """'fr', 'en' or None (not clear) - a simple heuristic on common words and French accents."""
    words = re.findall(r"[a-zàâäçéèêëîïôöùûüÿœ']+", str(text or "").lower())
    fr = sum(1 for w in words if w in _FR_WORDS) + sum(1 for w in words if re.search(r"[àâçéèêëîïôùûœ]", w))
    en = sum(1 for w in words if w in _EN_WORDS)
    if fr >= 3 and fr > 2 * en:
        return "fr"
    if en >= 3 and en > 2 * fr:
        return "en"
    return None


# --------------------------------------------------------------------------- input text
def _fmt(x: Any, nd: int = 2) -> str:
    v = ms._num(x)
    return "not applicable" if v is None else (f"{v:.{nd}f}" if abs(v) < 1e6 else f"{v:g}")


def build_text(run_dir: Path, alert: dict, country_names: dict, s: dict) -> str:
    """The user message, from this alert only (public BIS data and AEGIS's own texts)."""
    m = llm_settings(s) or {}
    cty = alert.get("country")
    country = f"{country_names.get(cty, cty)} ({cty})" if cty else "not applicable (whole check)"
    series = alert.get("series") or ""
    try:
        from aegis.pipeline.review import run_profile  # noqa: PLC0415

        spec = run_profile(run_dir).series.get(series)
        if spec is not None:
            series = f"{spec.label} ({alert.get('series_id') or series})"
    except Exception:  # noqa: BLE001 - the series code is enough
        pass
    reason = f"{alert.get('reason_code') or 'unknown reason'} found by method {alert.get('method') or '?'}"
    factors = "; ".join(str(f) for f in alert.get("triggering_factors") or [] if f)
    values = {"country": country, "series": series or "not applicable", "period": alert.get("period") or "N/A",
              "reason": reason, "factors": (factors + ".") if factors and not factors.endswith(".") else factors,
              "summary": str(alert.get("summary") or "").strip(), "score": _fmt(alert.get("score")),
              "threshold": _fmt(alert.get("threshold"), 2).rstrip("0").rstrip(".") if ms._num(alert.get("threshold")) is not None else "not applicable"}
    out = str(m.get("prompt_template") or "")
    for k, v in values.items():
        out = out.replace("{" + k + "}", str(v))
    return out.strip()


# --------------------------------------------------------------------------- answer check
_FENCE = re.compile(r"^```[a-zA-Z]*\s*(.*?)\s*```$", re.S)


def parse_answer(content: Any, required: list[str]) -> tuple[Optional[dict], list[str]]:
    """(fields, []) or (None, problems). Accepts plain JSON or JSON inside ``` fences."""
    if not isinstance(content, str) or not content.strip():
        return None, ["empty answer"]
    text = content.strip()
    f = _FENCE.match(text)
    if f:
        text = f.group(1).strip()
    try:
        data = json.loads(text)
    except ValueError:
        i, j = text.find("{"), text.rfind("}")
        try:
            data = json.loads(text[i:j + 1]) if 0 <= i < j else None
        except ValueError:
            data = None
    if not isinstance(data, dict):
        return None, ["the answer is not a JSON object"]
    problems = [f"{k} is missing" for k in required if k not in data]
    problems += [f"{k} is not a text" for k in required if k in data and not isinstance(data[k], str)]
    if problems:
        return None, problems
    return {k: str(data[k]).strip() for k in required}, []


def _words(text: str) -> int:
    return len(str(text).split())


# --------------------------------------------------------------------------- HTTP
def _llm_client(s: dict, key: str):
    import httpx  # noqa: PLC0415

    m = llm_settings(s) or {}
    timeout = httpx.Timeout(float(m.get("read_timeout_seconds") or s["read_timeout_seconds"]),
                            connect=float(s["connect_timeout_seconds"]))
    kw: dict[str, Any] = {"base_url": llm_base_url(s) + "/",
                          "headers": {str(s["api_key_header"]): key, "Accept": "application/json"},
                          "timeout": timeout, "follow_redirects": False}
    transport = ms.make_transport()
    if transport is not None:
        kw["transport"] = transport
    return httpx.Client(**kw)


def _retryable(exc: Exception) -> bool:
    """A transport error ("could not be reached", connection dropped). Never a read/write/pool timeout."""
    import httpx  # noqa: PLC0415

    if isinstance(exc, httpx.ConnectTimeout):
        return True
    return isinstance(exc, httpx.TransportError) and not isinstance(exc, httpx.TimeoutException)


def _post_chat(client, s: dict, text: str, info: Optional[dict] = None,
               system: Optional[str] = None) -> tuple[Any, float]:
    """(answer JSON, latency ms of the answered attempt). Body: model, stream false, keep_alive (settings),
    the system message (only when ``system`` is given, D-087) and the user message. One automatic retry (llm.transport_retries, after llm.transport_retry_pause_seconds)
    on a transport error only; ``info["retried"]`` says whether it happened. Raises ms.ModelServiceError
    with the plain messages of the llm block."""
    import httpx  # noqa: PLC0415

    m = llm_settings(s) or {}
    info = info if info is not None else {}
    info.setdefault("retried", False)
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": text}]
    body: dict[str, Any] = {"model": str(m["model"]), "stream": False, "messages": messages}
    if m.get("keep_alive") not in (None, ""):
        body["keep_alive"] = m["keep_alive"]
    retries = max(0, int(m.get("transport_retries") or 0))
    attempt = 0
    while True:
        t0 = time.perf_counter()
        try:
            resp = client.post(str(m.get("chat_path") or "/api/chat").lstrip("/"), json=body)
            break
        except httpx.TransportError as exc:
            if _retryable(exc) and attempt < retries:
                attempt += 1
                info["retried"] = True
                log.warning("LLM chat: %s, retrying once", type(exc).__name__)
                _sleep(float(m.get("transport_retry_pause_seconds") or 0))
                continue
            if isinstance(exc, httpx.TimeoutException) and not isinstance(exc, httpx.ConnectTimeout):
                raise ms.ModelServiceError(504, str(m["timeout"])) from None
            raise ms.ModelServiceError(503, str(m["no_connection"])) from None
    latency = round((time.perf_counter() - t0) * 1000.0, 1)
    if resp.status_code in (401, 403):
        raise ms.ModelServiceError(503, str(m["key_refused"]))
    if resp.status_code == 404:
        raise ms.ModelServiceError(503, str(m["model_missing"]), ms._answer_for_log(resp, s))
    if resp.status_code >= 400:
        raise ms.ModelServiceError(502, str(m["service_error"]).format(code=resp.status_code),
                                   ms._answer_for_log(resp, s))
    try:
        return resp.json(), latency
    except ValueError:
        raise ms.ModelServiceError(502, str(m["unreadable"]), ms._answer_for_log(resp, s)) from None


def _sleep(seconds: float) -> None:
    """The retry pause (tests replace it)."""
    if seconds > 0:
        time.sleep(seconds)


def _tags(client, s: dict) -> Any:
    """GET /api/tags (cached models_cache_seconds). Raises ms.ModelServiceError on failure."""
    import httpx  # noqa: PLC0415

    m = llm_settings(s) or {}
    key = llm_base_url(s)
    hit = _tags_cache.get(key)
    if hit and time.monotonic() - hit[0] < float(s["models_cache_seconds"]):
        return hit[1]
    try:
        resp = client.get(str(m.get("tags_path") or "/api/tags").lstrip("/"))
    except httpx.TimeoutException:
        raise ms.ModelServiceError(504, str(m["timeout"])) from None
    except httpx.TransportError:
        raise ms.ModelServiceError(503, str(m["no_connection"])) from None
    if resp.status_code in (401, 403):
        raise ms.ModelServiceError(503, str(m["key_refused"]))
    if resp.status_code >= 400:
        raise ms.ModelServiceError(502, str(m["service_error"]).format(code=resp.status_code))
    try:
        data = resp.json()
    except ValueError:
        raise ms.ModelServiceError(502, str(m["unreadable"])) from None
    _tags_cache[key] = (time.monotonic(), data)
    return data


def _model_entry(tags: Any, model: str) -> Optional[dict]:
    items = tags.get("models") if isinstance(tags, dict) else tags
    for it in items or []:
        if isinstance(it, dict) and model in (it.get("name"), it.get("model")):
            return it
    return None


def check_block(s: dict) -> Optional[dict]:
    """The ``llm`` part of the live check: server reachable and model present in /api/tags (no chat).
    Uses the language model key only."""
    m = llm_settings(s)
    if m is None:
        return None
    out: dict[str, Any] = {"reachable": False, "model": m.get("model"), "model_present": None, "digest": None,
                           "error": None}
    key = llm_key(s)
    if not m.get("enabled"):
        out["error"] = m.get("switched_off")
        return out
    if not key:
        out["error"] = m.get("key_not_set")
        return out
    try:
        with _llm_client(s, key) as client:
            _tags_cache.pop(llm_base_url(s), None)
            entry = _model_entry(_tags(client, s), str(m["model"]))
        out.update(reachable=True, model_present=entry is not None, digest=(entry or {}).get("digest"))
        if entry is None:
            out["error"] = m.get("model_missing")
    except ms.ModelServiceError as exc:
        out["error"] = exc.message
    except Exception as exc:  # noqa: BLE001
        log.error("LLM check failed with an unexpected %s", type(exc).__name__)
        out["error"] = ms.UNEXPECTED
    return _scrub_keys(out, s)


# --------------------------------------------------------------------------- jobs
class LlmJob:
    def __init__(self, run_id: str, alert_id: str, asked_by: str):
        self.job_id = f"LLM-{uuid.uuid4().hex[:12]}"
        self.run_id, self.alert_id, self.asked_by = run_id, alert_id, asked_by
        self.status = RUNNING
        self.created_at = datetime.now().astimezone().isoformat(timespec="seconds")
        self.ended_at: Optional[str] = None
        self.llm: Optional[dict] = None
        self.detail: Optional[str] = None

    def view(self) -> dict:
        out = {"job_id": self.job_id, "kind": KIND, "status": self.status, "run_id": self.run_id,
               "alert_id": self.alert_id, "asked_by": self.asked_by, "created_at": self.created_at,
               "ended_at": self.ended_at}
        if self.status == DONE:
            llm = with_control_names(self.llm)
            out["llm"] = llm
            out["result"] = {"llm": llm}      # the UI reads "llm" or "result.llm"
        elif self.status == FAILED:
            out["detail"] = self.detail
        return out


def get_job(job_id: str) -> Optional[LlmJob]:
    with _jobs_lock:
        return _jobs.get(job_id)


def running_job() -> Optional[LlmJob]:
    with _jobs_lock:
        return next((j for j in _jobs.values() if j.status == RUNNING), None)


def start(run_dir: Path, alert_id: str, email: str, public: bool, *, wait: bool = False,
          lang: Optional[str] = None) -> LlmJob:
    """Checks, then starts the background answer in ``lang`` (fr / en; None = the default of the settings).
    Raises ms.ModelServiceError (403/404/409/422/503)."""
    from api import alerts_view  # noqa: PLC0415

    ok, reason, code = availability(run_dir, public)
    if not ok:
        raise ms.ModelServiceError(code, reason)
    s = ms.load_settings()
    m = llm_settings(s) or {}
    code = resolve_lang(s, lang)
    data = alerts_view.load_alerts(run_dir)
    alert = next((a for a in data["alerts"] if a.get("alert_id") == alert_id), None)
    if alert is None:
        raise ms.ModelServiceError(404, ms.NOT_AN_ALERT.format(aid=alert_id))
    if not _busy.acquire(blocking=False):
        raise ms.ModelServiceError(409, str(m.get("busy")))
    try:
        job = LlmJob(Path(run_dir).name, alert_id, email)
        with _jobs_lock:
            _jobs[job.job_id] = job
        th = threading.Thread(target=_work, args=(job, Path(run_dir), alert, data.get("country_names") or {}, s,
                                                  code),
                              name=job.job_id, daemon=True)
        th.start()
    except Exception:
        _busy.release()
        raise
    if wait:
        th.join()
    return job


def _work(job: LlmJob, run_dir: Path, alert: dict, country_names: dict, s: dict, lang: Optional[str] = None) -> None:
    """The background answer. Always ends the job and releases the busy lock; every outcome is logged."""
    m = llm_settings(s) or {}
    key = llm_key(s) or ""
    rec = ms._new_record(run_dir, s, {"kind": "alert", "alert_id": alert.get("alert_id"),
                                      "country": alert.get("country"), "period": alert.get("period"),
                                      "series_id": alert.get("series_id"), "method": alert.get("method")},
                         job.asked_by)
    rec.update(kind=KIND, job_id=job.job_id, model=m.get("model"), digest=None, input_text=None, raw_answer=None,
               parsed=None, problems=None, flags=[], latency_ms=None, retried=False, llm=None,
               service={"url": llm_base_url(s) + "/" + str(m.get("chat_path") or "/api/chat").lstrip("/"),
                        "settings_version": str(s["version"])})
    lang = lang or languages(s)["default"]
    system, suffix = lang_request(s, lang)
    rec.update(lang=lang, system_prompt_sha256=hashlib.sha256(system.encode("utf-8")).hexdigest() if system else None)
    cap = int(m.get("max_logged_answer_chars") or s["max_logged_answer_chars"])
    try:
        text = build_text(run_dir, alert, country_names, s)
        if suffix:
            text = f"{text}\n{suffix}"
        rec["input_text"] = text
        with _llm_client(s, key) as client:
            try:
                rec["digest"] = (_model_entry(_tags(client, s), str(m["model"])) or {}).get("digest")
            except ms.ModelServiceError:
                rec["digest"] = None  # the digest is nice to have; the chat call decides
            info: dict[str, Any] = {}
            try:
                answer, latency = _post_chat(client, s, text, info, system)
            finally:
                rec["retried"] = bool(info.get("retried"))
        rec["latency_ms"] = latency
        content = (answer.get("message") or {}).get("content") if isinstance(answer, dict) else None
        rec["raw_answer"] = (content if isinstance(content, str) else json.dumps(answer, ensure_ascii=False,
                                                                                default=str))[:cap]
        if isinstance(answer, dict) and answer.get("model"):
            rec["model_served"] = answer.get("model")
        fields, problems = parse_answer(content, [str(k) for k in m["required_keys"]])
        if fields is None:
            rec.update(problems=problems, error=str(m["unreadable"]))
            raise ms.ModelServiceError(502, str(m["unreadable"]))
        rec["parsed"] = fields
        cid = fields["control_id"].strip().upper()
        flags: list[str] = []
        catalogue = _catalogue(s)
        in_cat = None if catalogue is None else cid in catalogue
        if in_cat is None:
            flags.append("control_not_checked")
        elif not in_cat:
            flags.append("unknown_control")
        n_words = _words(fields["explanation"])
        if n_words > int(m["max_explanation_words"]):
            flags.append("over_80_words")
        seen = looks_like(f"{fields['explanation']} {fields['recommended_action']}")
        if seen is not None and seen != lang:
            flags.append("language_not_followed")
        aegis_cid = alert.get("control_id")
        llm = {"model": m.get("model"), "digest": rec["digest"], "control_id": cid,
               "control_name": fields["control_name"], "stage": fields["stage"], "nature": fields["nature"],
               "explanation": fields["explanation"], "recommended_action": fields["recommended_action"],
               "explanation_words": n_words, "flags": flags, "in_catalogue": in_cat,
               "agrees_with_aegis": bool(aegis_cid) and cid == str(aegis_cid).strip().upper(),
               "aegis_control_id": aegis_cid, "latency_ms": latency, "asked_by": job.asked_by,
               "asked_at": rec["at"], "opinion_id": rec["opinion_id"], "job_id": job.job_id,
               "label": m.get("label"), "note": m.get("note"), "lang": lang}
        rec.update(ok=True, flags=flags, llm=llm)
        ms._finish(run_dir, s, _scrub_keys(rec, s), key)
        job.llm = _scrub_keys(llm, s)
        job.status = DONE
    except ms.ModelServiceError as exc:
        if exc.answer is not None and rec.get("raw_answer") is None:
            rec["raw_answer"] = json.dumps(exc.answer, ensure_ascii=False, default=str)[:cap]
        rec.update(ok=False, error=exc.message)
        _safe_log(run_dir, s, rec, key)
        job.detail, job.status = _scrub_keys(exc.message, s), FAILED
    except Exception as exc:  # noqa: BLE001 - plain message; only the error type is logged
        log.error("LLM opinion failed with an unexpected %s", type(exc).__name__)
        rec.update(ok=False, error=ms.UNEXPECTED)
        _safe_log(run_dir, s, rec, key)
        job.detail, job.status = ms.UNEXPECTED, FAILED
    finally:
        job.ended_at = datetime.now().astimezone().isoformat(timespec="seconds")
        _busy.release()


def _safe_log(run_dir: Path, s: dict, rec: dict, key: str) -> None:
    try:
        ms._finish(run_dir, s, _scrub_keys(rec, s), key)
    except Exception:  # noqa: BLE001
        log.exception("LLM opinion could not be logged")


def _catalogue(s: dict) -> Optional[set[str]]:
    """The model service's control IDs from /models (cached; the MODEL SERVICE key), or None when they
    cannot be read (then in_catalogue is None and the flag is control_not_checked)."""
    key = ms._api_key(s)
    if not key:
        return None
    try:
        with ms._client(s, key) as client:
            ids = ms._models_info(client, s).get("control_ids")
        return set(ids) if ids else None
    except Exception:  # noqa: BLE001 - not checkable is a flag, not a failure
        return None


# --------------------------------------------------------------------------- latest opinion
def latest(run_dir: Path, alert_id: str) -> Optional[dict]:
    """The latest successful language-model opinion on this alert (from the log), or None."""
    try:
        s = ms.load_settings()
    except ms.ConfigError:
        return None
    for rec in reversed(ms.read_log(run_dir, s)):
        if rec.get("kind") == KIND and rec.get("ok") and (rec.get("target") or {}).get("alert_id") == alert_id:
            return with_control_names(rec.get("llm"))
    return None


_cat_cache: dict[tuple, Any] = {}


def _active_catalogue() -> Any:
    """The control catalogue of the app settings (cached per file and modification time), or None."""
    try:
        from aegis.config import load_app_settings, load_catalogue  # noqa: PLC0415

        p = Path(load_app_settings().catalogue_path)
        key = (str(p), p.stat().st_mtime_ns)
        if key not in _cat_cache:
            _cat_cache.clear()
            _cat_cache[key] = load_catalogue(p)
        return _cat_cache[key]
    except Exception:  # noqa: BLE001 - names are a nicety
        return None


def with_control_names(llm: Optional[dict]) -> Optional[dict]:
    """Copy of a language-model answer with, for its control_id, ``control_name_en`` / ``control_name_fr``
    / ``stage_en`` / ``stage_fr`` (active catalogue + config/french_texts_v1.0.yaml, D-086), and
    ``aegis_control_name_en`` / ``aegis_control_name_fr`` (the alert's own AEGIS control). Computed when served (also for old answers
    read from the log), never written to the log; the model's own fields are unchanged."""
    if not isinstance(llm, dict):
        return llm
    from aegis.pipeline.explain_fr import control_display  # noqa: PLC0415

    cat = _active_catalogue()
    own = control_display(llm.get("aegis_control_id"), cat)
    return {**llm, **control_display(llm.get("control_id"), cat),
            "aegis_control_name_en": own["control_name_en"], "aegis_control_name_fr": own["control_name_fr"]}


with_french_names = with_control_names   # earlier name


def latest_block(run_dir: Path, alert_id: str, public: bool) -> dict:
    """{llm_latest, llm_available, llm_unavailable_reason, llm_running_job_id} for the alert screens."""
    ok, reason, _ = availability(run_dir, public)
    job = running_job()
    return {"llm_latest": latest(run_dir, alert_id), "llm_available": ok, "llm_unavailable_reason": reason,
            "llm_running_job_id": job.job_id if job and job.run_id == Path(run_dir).name
            and job.alert_id == alert_id else None}


__all__ = ["start", "get_job", "running_job", "latest", "latest_block", "availability", "status_block",
           "with_control_names", "languages", "resolve_lang", "looks_like",
           "check_block", "build_text", "parse_answer", "llm_base_url", "llm_key", "RUNNING", "DONE", "FAILED"]
