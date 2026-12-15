"""AI suggestion for reviewers (decision D-070), over the Anthropic API.

The AI only SUGGESTS a review status and a draft reason for ONE alert ("AI suggestion – you decide");
a person always saves the decision (FR-REV-02 unchanged). Detection, alert records, scores and replay do
not use it. Every call is appended to ``runs/<run_id>/ai_suggestions.jsonl`` (append-only): the exact
prompt sent, the raw answer, the checked suggestion, tokens, request id and - later - the outcome
(accepted unchanged / edited / rejected). The next evidence version lists the file (the manifest lists
every run file). RV-03 compares the share of suggestions accepted unchanged with the threshold in the
settings. Off in public mode unless the settings allow it.

Settings: config/ai_assist_settings_v1.0.yaml (provider anthropic | local | off, model, effort,
max_tokens, prompt template, ...). The API key comes from the environment variable named there, else
from the git-ignored secrets file named there; it is never logged, stored or returned.
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets as _secrets
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

import yaml

from aegis.config import ConfigError, resolve_path

log = logging.getLogger("aegis.api.assist")

DEFAULT_SETTINGS = "config/ai_assist_settings_v1.0.yaml"
ENV_SETTINGS = "AEGIS_AI_ASSIST_SETTINGS"
OUTCOMES = ("accepted_unchanged", "edited", "rejected")

# Messages shown on the screens (plain English)
NOT_SET_UP = "The AI assistant is not set up on this computer."
OFF_ONLINE = "The AI assistant is switched off on the online demo."
OFF_SETTINGS = "The AI assistant is switched off in the settings."
LOCAL_NOT_AVAILABLE = "A local AI model is not available in this version."
NOT_INSTALLED = "The AI assistant is not installed on this computer."
SETTINGS_BROKEN = "The AI assistant settings could not be read."
REFUSED = "The AI did not make a suggestion for this alert. Please decide yourself."
TOO_LONG = "The AI answer was cut off before it was complete. Please try again or decide yourself."
INVALID = "The AI answer could not be used (it did not follow the expected form). Please try again or decide yourself."
KEY_INVALID = "The AI assistant key was not accepted. Ask the team to check it."
MODEL_MISSING = "The AI model named in the settings is not available."
BUSY = "The AI assistant is busy. Please try again in a minute."
TIMEOUT = "The AI assistant took too long to answer. Please try again."
NO_CONNECTION = "The AI assistant could not be reached. Please check the internet connection."
SERVICE_ERROR = "The AI service had a problem. Please try again later."
NO_SUGGESTION = "No AI suggestion with the ID {sid} for this alert."
OUTCOME_EXISTS = "An outcome is already recorded for this AI suggestion."
BAD_OUTCOME = "Please choose one of: accepted_unchanged, edited, rejected."
NOT_AN_ALERT = "No alert with the ID {aid} in this check."

_lock = threading.Lock()


class AssistError(Exception):
    """A plain refusal: HTTP status + message (never contains the key or a traceback)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


# --------------------------------------------------------------------------- settings
def load_settings() -> dict:
    path = resolve_path(os.environ.get(ENV_SETTINGS) or DEFAULT_SETTINGS)
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"The AI assistant settings file {path.name} could not be read: {exc}") from None
    s = doc.get("ai_assist_settings") if isinstance(doc, dict) else None
    if not isinstance(s, dict):
        raise ConfigError(f"The AI assistant settings file {path.name} has no 'ai_assist_settings' section.")
    need = ("provider", "model", "effort", "max_tokens", "timeout_seconds", "api_key_env", "secrets_file",
            "enabled_in_public_mode", "log_file", "rv03_accept_unchanged_threshold_pct", "reason_max_words",
            "what_to_check_max_items", "what_to_check_max_words", "confidence_levels", "prompt")
    missing = [k for k in need if k not in s]
    if missing:
        raise ConfigError(f"The AI assistant settings file {path.name} is missing: {', '.join(missing)}.")
    if str(s["provider"]) not in ("anthropic", "local", "off"):
        raise ConfigError(f"In {path.name}, provider must be anthropic, local or off.")
    p = s["prompt"]
    if not isinstance(p, dict) or not all(k in p for k in ("version", "system", "user")):
        raise ConfigError(f"In {path.name}, prompt needs version, system and user.")
    return s


def _api_key(s: dict) -> Optional[str]:
    """The key from the environment variable, else from the secrets file (KEY=VALUE lines). Never logged."""
    name = str(s["api_key_env"])
    val = os.environ.get(name, "").strip()
    if val:
        return val
    f = resolve_path(str(s["secrets_file"]))
    if not f.is_file():
        return None
    try:
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == name:
                v = v.strip().strip('"').strip("'")
                return v or None
    except OSError:
        return None
    return None


def _sdk():
    try:
        import anthropic  # noqa: PLC0415
    except ImportError:
        return None
    return anthropic


def status(public: bool) -> dict:
    """Body of GET /api/assist/status: {available, provider, model, reason_if_not}."""
    try:
        s = load_settings()
    except ConfigError:
        return {"available": False, "provider": None, "model": None, "reason_if_not": SETTINGS_BROKEN}
    provider, model = str(s["provider"]), str(s["model"])
    reason = None
    if public and not s.get("enabled_in_public_mode"):
        reason = OFF_ONLINE
    elif provider == "off":
        reason = OFF_SETTINGS
    elif provider == "local":
        reason = LOCAL_NOT_AVAILABLE
    elif _sdk() is None:
        reason = NOT_INSTALLED
    elif not _api_key(s):
        reason = NOT_SET_UP
    return {"available": reason is None, "provider": provider, "model": model if provider == "anthropic" else None,
            "reason_if_not": reason}


def public_refusal(path: str) -> Optional[str]:
    """Public mode: the 403 message for the AI write routes when the assistant is off online."""
    if not re.fullmatch(r"/api/runs/[^/]+/alerts/.+/suggest(?:/[^/]+/outcome)?/?", path):
        return None
    try:
        s = load_settings()
    except ConfigError:
        return OFF_ONLINE
    return None if s.get("enabled_in_public_mode") else OFF_ONLINE


# --------------------------------------------------------------------------- prompt
def _schema(choosable: list[str], labels: list[str], s: dict) -> dict:
    return {
        "type": "object",
        "properties": {
            "suggested_status": {"type": "string", "enum": list(choosable)},
            "reason_draft": {"type": "string"},
            "feedback_label": {"anyOf": [{"type": "string", "enum": list(labels)}, {"type": "null"}]},
            "confidence": {"type": "string", "enum": [str(x) for x in s["confidence_levels"]]},
            "what_to_check": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["suggested_status", "reason_draft", "feedback_label", "confidence", "what_to_check"],
        "additionalProperties": False,
    }


def _fill(template: str, values: dict) -> str:
    out = str(template)
    for k, v in values.items():
        out = out.replace("{" + k + "}", str(v))
    return out


_ALERT_FIELDS = ("alert_id", "series_id", "country", "series", "period", "method", "method_version", "reason_code",
                 "anomaly_code", "severity", "score", "threshold", "observed_value", "expected_range", "summary",
                 "triggering_factors", "reference_values", "comparison_group")


def build_prompt(alert: dict, history: list[dict], rules: dict, s: dict) -> tuple[str, list[dict], dict]:
    """(system text, messages, schema). Only public data of this alert; no person's name or email."""
    obs = list(alert.get("supporting_observations") or [])[-int(s.get("max_supporting_observations") or 24):]
    data = {k: alert.get(k) for k in _ALERT_FIELDS if alert.get(k) is not None}
    data["supporting_observations"] = obs
    prev = [{k: h.get(k) for k in ("version", "status", "reason", "feedback_label", "why_valid", "proposed_action",
                                    "information_needed", "decided_at") if h.get(k) not in (None, "")}
            for h in history][-int(s.get("max_previous_decisions") or 5):]
    statuses = {st: [rules["field_labels"].get(f, f) for f in rules["required_by_status"][st]]
                for st in rules["choosable_statuses"]}
    values = {"reason_max_words": s["reason_max_words"], "what_to_check_max_items": s["what_to_check_max_items"],
              "what_to_check_max_words": s["what_to_check_max_words"],
              "statuses_json": json.dumps(statuses, ensure_ascii=False, sort_keys=True),
              "feedback_labels_json": json.dumps(rules["feedback_labels"], ensure_ascii=False),
              "alert_json": json.dumps(data, ensure_ascii=False, sort_keys=True, default=str),
              "previous_json": json.dumps(prev, ensure_ascii=False, sort_keys=True, default=str)}
    system = _fill(s["prompt"]["system"], values)
    messages = [{"role": "user", "content": _fill(s["prompt"]["user"], values)}]
    return system, messages, _schema(rules["choosable_statuses"], rules["feedback_labels"], s)


# --------------------------------------------------------------------------- answer check
def _words(text: str) -> int:
    return len(str(text).split())


def validate(parsed: Any, rules: dict, s: dict) -> tuple[Optional[dict], list[str]]:
    """Strict check of the answer. (suggestion, []) or (None, problems)."""
    problems: list[str] = []
    keys = {"suggested_status", "reason_draft", "feedback_label", "confidence", "what_to_check"}
    if not isinstance(parsed, dict):
        return None, ["the answer is not a JSON object"]
    if set(parsed) != keys:
        problems.append(f"unexpected or missing fields: {sorted(set(parsed) ^ keys)}")
    st = parsed.get("suggested_status")
    if st not in rules["choosable_statuses"]:
        problems.append(f"suggested_status {st!r} is not an allowed status")
    reason = parsed.get("reason_draft")
    if not isinstance(reason, str) or not reason.strip():
        problems.append("reason_draft is empty")
    elif _words(reason) > int(s["reason_max_words"]):
        problems.append(f"reason_draft has {_words(reason)} words (limit {s['reason_max_words']})")
    label = parsed.get("feedback_label")
    if st == "False positive":
        if label not in rules["feedback_labels"]:
            problems.append(f"feedback_label {label!r} is not an allowed label")
    elif label is not None:
        label = None  # only meaningful for False positive: dropped, not an error
    conf = parsed.get("confidence")
    if conf not in [str(x) for x in s["confidence_levels"]]:
        problems.append(f"confidence {conf!r} is not allowed")
    items = parsed.get("what_to_check")
    if not isinstance(items, list) or not all(isinstance(x, str) and x.strip() for x in items):
        problems.append("what_to_check is not a list of texts")
        items = []
    elif len(items) > int(s["what_to_check_max_items"]):
        problems.append(f"what_to_check has {len(items)} items (limit {s['what_to_check_max_items']})")
    elif any(_words(x) > int(s["what_to_check_max_words"]) for x in items):
        problems.append(f"a what_to_check item is longer than {s['what_to_check_max_words']} words")
    if problems:
        return None, problems
    return {"suggested_status": st, "reason_draft": reason.strip(), "feedback_label": label,
            "confidence": conf, "what_to_check": [x.strip() for x in items]}, []


# --------------------------------------------------------------------------- the call
def make_client(api_key: str, s: dict):
    """The Anthropic client (tests replace this function: the real API is never called in tests)."""
    anthropic = _sdk()
    return anthropic.Anthropic(api_key=api_key, timeout=float(s["timeout_seconds"]),
                               max_retries=int(s.get("max_retries", 2)))


def _to_dict(resp: Any) -> Any:
    if hasattr(resp, "to_dict"):
        try:
            return resp.to_dict()
        except Exception:  # noqa: BLE001
            pass
    if hasattr(resp, "model_dump"):
        try:
            return resp.model_dump(mode="json")
        except Exception:  # noqa: BLE001
            pass
    return resp if isinstance(resp, (dict, list, str, int, float, type(None))) else str(resp)


def _call(system: str, messages: list[dict], schema: dict, s: dict, api_key: str) -> tuple[Any, dict]:
    """One request. Returns (response, call info). Raises AssistError with a plain message on errors
    (typed SDK errors, most specific first)."""
    anthropic = _sdk()
    kwargs: dict[str, Any] = {
        "model": str(s["model"]), "max_tokens": int(s["max_tokens"]), "system": system, "messages": messages,
        "output_config": {"effort": str(s["effort"]), "format": {"type": "json_schema", "schema": schema}},
    }
    if s.get("fallback_beta"):
        kwargs["betas"] = [str(s["fallback_beta"])]
        kwargs["fallbacks"] = s.get("fallbacks") or "default"
    try:
        client = make_client(api_key, s)
        resp = client.beta.messages.create(**kwargs)
    except anthropic.AuthenticationError:
        raise AssistError(503, KEY_INVALID) from None
    except anthropic.PermissionDeniedError:
        raise AssistError(503, KEY_INVALID) from None
    except anthropic.NotFoundError:
        raise AssistError(503, MODEL_MISSING) from None
    except anthropic.RateLimitError:
        raise AssistError(503, BUSY) from None
    except anthropic.BadRequestError:
        raise AssistError(502, SERVICE_ERROR) from None
    except anthropic.APIStatusError:
        raise AssistError(502, SERVICE_ERROR) from None
    except anthropic.APITimeoutError:
        raise AssistError(504, TIMEOUT) from None
    except anthropic.APIConnectionError:
        raise AssistError(503, NO_CONNECTION) from None
    except anthropic.AnthropicError:
        raise AssistError(502, SERVICE_ERROR) from None
    except Exception as exc:  # noqa: BLE001 - defect D-23: any other error -> plain message, type only logged
        log.error("AI call failed with an unexpected %s", type(exc).__name__)
        raise AssistError(502, SERVICE_ERROR) from None
    return resp, {"betas": kwargs.get("betas"), "fallbacks": kwargs.get("fallbacks")}


def _answer_text(resp: Any) -> Optional[str]:
    for block in getattr(resp, "content", None) or []:
        if getattr(block, "type", None) == "text":
            return getattr(block, "text", None)
    return None


def _usage(resp: Any) -> Optional[dict]:
    u = getattr(resp, "usage", None)
    if u is None:
        return None
    d = _to_dict(u)
    if isinstance(d, dict):
        return {k: d.get(k) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                       "cache_read_input_tokens") if k in d}
    return None


# --------------------------------------------------------------------------- log (append-only)
def log_path(run_dir: Path, s: dict) -> Path:
    return Path(run_dir) / str(s["log_file"])


def read_log(run_dir: Path, s: dict) -> list[dict]:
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


def _append(run_dir: Path, s: dict, rec: dict) -> None:
    from aegis import io_utils

    with _lock:
        io_utils.append_jsonl(log_path(run_dir, s), rec)


def _now(run_dir: Path) -> datetime:
    try:
        from aegis.pipeline.review import run_profile

        return datetime.now(ZoneInfo(run_profile(run_dir).review.timezone))
    except Exception:  # noqa: BLE001
        return datetime.now().astimezone()


def _rules(run_dir: Path) -> dict:
    from aegis.pipeline.review import run_profile

    from api import review_view

    return review_view.review_rules(run_profile(run_dir))


def suggest(run_dir: Path, alert_id: str, email: str, public: bool) -> dict:
    """Ask the AI for one alert; append the call to the run's AI log; return the checked suggestion."""
    from aegis.pipeline.review import decision_history

    from api import alerts_view

    st = status(public)
    if not st["available"]:
        raise AssistError(403 if st["reason_if_not"] == OFF_ONLINE else 503, st["reason_if_not"])
    s = load_settings()
    alert = next((a for a in alerts_view.load_alerts(run_dir)["alerts"] if a.get("alert_id") == alert_id), None)
    if alert is None:
        raise AssistError(404, NOT_AN_ALERT.format(aid=alert_id))
    rules = _rules(run_dir)
    system, messages, schema = build_prompt(alert, decision_history(run_dir, alert_id), rules, s)
    now = _now(run_dir)
    sid = f"AI-{now:%Y%m%d-%H%M%S}-{_secrets.token_hex(4)}"
    rec: dict[str, Any] = {
        "type": "suggestion", "suggestion_id": sid, "alert_id": alert_id, "run_id": Path(run_dir).name,
        "at": now.isoformat(timespec="seconds"), "by": email, "provider": s["provider"], "model": s["model"],
        "effort": s["effort"], "prompt_version": s["prompt"]["version"], "settings_version": str(s.get("version")),
        "request": {"system": system, "messages": messages, "output_schema": schema},
        "ok": False, "stop_reason": None, "raw_answer": None, "suggestion": None, "problems": None,
        "usage": None, "request_id": None, "model_served": None, "error": None,
    }
    try:
        resp, info = _call(system, messages, schema, s, _api_key(s) or "")
    except AssistError as exc:
        rec["error"] = exc.message
        _append(run_dir, s, rec)
        raise
    rec["request"].update({k: v for k, v in info.items() if v is not None})
    try:
        rec.update(stop_reason=getattr(resp, "stop_reason", None), raw_answer=_to_dict(resp), usage=_usage(resp),
                   request_id=getattr(resp, "_request_id", None), model_served=getattr(resp, "model", None))
    except Exception as exc:  # noqa: BLE001 - defect D-23: unreadable answer -> plain message, type only logged
        log.error("AI answer could not be read: unexpected %s", type(exc).__name__)
        rec["error"] = SERVICE_ERROR
        _append(run_dir, s, rec)
        raise AssistError(502, SERVICE_ERROR) from None
    stop = rec["stop_reason"]
    if stop == "refusal":
        rec["error"] = REFUSED
        _append(run_dir, s, rec)
        raise AssistError(502, REFUSED)
    if stop == "max_tokens":
        rec["error"] = TOO_LONG
        _append(run_dir, s, rec)
        raise AssistError(502, TOO_LONG)
    text = _answer_text(resp)
    try:
        parsed = json.loads(text) if isinstance(text, str) else None
    except ValueError:
        parsed = None
    suggestion, problems = validate(parsed, rules, s)
    if suggestion is None:
        rec.update(error=INVALID, problems=problems)
        _append(run_dir, s, rec)
        raise AssistError(502, INVALID)
    rec.update(ok=True, suggestion=suggestion)
    _append(run_dir, s, rec)
    return {"suggestion_id": sid, "alert_id": alert_id, **suggestion, "model": s["model"],
            "prompt_version": s["prompt"]["version"], "at": rec["at"], "label": "AI suggestion – you decide"}


# --------------------------------------------------------------------------- outcomes
def _outcomes(records: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in records:
        if r.get("type") == "outcome" and r.get("suggestion_id") and r["suggestion_id"] not in out:
            out[r["suggestion_id"]] = r  # the first outcome counts; later ones are never written
    return out


def _norm(text: Any) -> str:
    return " ".join(str(text or "").split())


def derive_outcome(suggestion: dict, decision: dict) -> str:
    """accepted_unchanged: same status, same reason (spaces ignored) and, for False positive, same label;
    edited: same status but reason or label changed; rejected: another status."""
    if decision.get("status") != suggestion.get("suggested_status"):
        return "rejected"
    same_reason = _norm(decision.get("reason")) == _norm(suggestion.get("reason_draft"))
    same_label = (decision.get("status") != "False positive"
                  or decision.get("feedback_label") == suggestion.get("feedback_label"))
    return "accepted_unchanged" if same_reason and same_label else "edited"


def record_outcome_from_decision(run_dir: Path, decision: dict, email: str) -> Optional[dict]:
    """After a decision is saved: the latest successful suggestion on that alert without an outcome
    gets one, derived by comparison. Never raises (the decision is already saved)."""
    try:
        s = load_settings()
        recs = read_log(run_dir, s)
        done = _outcomes(recs)
        cand = [r for r in recs if r.get("type") == "suggestion" and r.get("ok")
                and r.get("alert_id") == decision.get("alert_id") and r.get("suggestion_id") not in done]
        if not cand:
            return None
        sug = cand[-1]
        out = {"type": "outcome", "suggestion_id": sug["suggestion_id"], "alert_id": sug["alert_id"],
               "outcome": derive_outcome(sug["suggestion"], decision), "source": "derived from the saved decision",
               "decision_version": decision.get("version"), "decision_status": decision.get("status"),
               "at": _now(run_dir).isoformat(timespec="seconds"), "by": email}
        _append(run_dir, s, out)
        return out
    except Exception:  # noqa: BLE001
        log.exception("AI outcome could not be recorded for %s", decision.get("alert_id"))
        return None


def record_outcome(run_dir: Path, alert_id: str, suggestion_id: str, outcome: str, email: str) -> dict:
    """Manual outcome (mainly "rejected" when the person dismisses the suggestion without saving)."""
    if outcome not in OUTCOMES:
        raise AssistError(422, BAD_OUTCOME)
    s = load_settings()
    recs = read_log(run_dir, s)
    if not any(r.get("type") == "suggestion" and r.get("ok") and r.get("suggestion_id") == suggestion_id
               and r.get("alert_id") == alert_id for r in recs):
        raise AssistError(404, NO_SUGGESTION.format(sid=suggestion_id))
    if suggestion_id in _outcomes(recs):
        raise AssistError(409, OUTCOME_EXISTS)
    out = {"type": "outcome", "suggestion_id": suggestion_id, "alert_id": alert_id, "outcome": outcome,
           "source": "set by the reviewer", "decision_version": None, "decision_status": None,
           "at": _now(run_dir).isoformat(timespec="seconds"), "by": email}
    _append(run_dir, s, out)
    return out


# --------------------------------------------------------------------------- RV-03
def summary(run_dir: Path) -> dict:
    """RV-03: share of decided AI suggestions accepted unchanged vs the threshold in the settings."""
    s = load_settings()
    recs = read_log(run_dir, s)
    sugg = [r for r in recs if r.get("type") == "suggestion" and r.get("ok")]
    outs = _outcomes(recs)
    counts = {k: 0 for k in OUTCOMES}
    for r in sugg:
        o = outs.get(r["suggestion_id"])
        if o and o.get("outcome") in counts:
            counts[o["outcome"]] += 1
    decided = sum(counts.values())
    thr = float(s["rv03_accept_unchanged_threshold_pct"])
    pct = round(100.0 * counts["accepted_unchanged"] / decided, 1) if decided else None
    return {"control_id": "RV-03", "suggestions": len(sugg),
            "failed_calls": sum(1 for r in recs if r.get("type") == "suggestion" and not r.get("ok")),
            "decided_after_suggestion": decided, **counts, "accepted_unchanged_pct": pct, "threshold_pct": thr,
            "status": "ALERT" if pct is not None and pct >= thr else "OK",
            "log_file": str(s["log_file"]) if log_path(run_dir, s).is_file() else None,
            "in_latest_evidence": _in_latest_evidence(run_dir, s)}


def _in_latest_evidence(run_dir: Path, s: dict) -> Optional[bool]:
    """Whether the latest evidence version lists the AI log with its current fingerprint (None: no log)."""
    from aegis import io_utils
    from aegis.pipeline import runs as aegis_runs

    p = log_path(run_dir, s)
    if not p.is_file():
        return None
    evs = aegis_runs.evidence_dirs(Path(run_dir))
    if not evs:
        return False
    man = evs[-1][1] / "manifest.json"
    try:
        files = json.loads(man.read_text(encoding="utf-8")).get("files") or []
    except (OSError, ValueError):
        return False
    entry = next((f for f in files if isinstance(f, dict) and f.get("path") == str(s["log_file"])), None)
    return bool(entry) and entry.get("sha256") == io_utils.sha256_file(p)


__all__ = ["AssistError", "load_settings", "status", "public_refusal", "build_prompt", "validate", "make_client",
           "suggest", "derive_outcome", "record_outcome_from_decision", "record_outcome", "summary", "read_log",
           "OUTCOMES"]
