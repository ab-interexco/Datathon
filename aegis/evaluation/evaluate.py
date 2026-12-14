"""Compare a FROZEN test run with the sealed error register (the only code that reads it).

SRS: FR-EVAL-01 (refuses unfrozen runs or runs whose alerts changed since freezing),
FR-EVAL-02 (matching rule read from config/matching_rule_v1.0.yaml, fixed before the first
comparison), FR-EVAL-03 (evaluation.json + evaluation.md: per error found/missed and by which
method, recall, precision, unmatched alerts listed separately with a note).
Decision D-008: the register path is written only in the matching rule file.

Register structure (docs/DATA_DICTIONARY.md section 8.1): top-level ``error_count`` and ``errors``;
each error has ``error_id``, ``error_type``, ``expected_anomaly_code``, ``series_id``, ``periods``
(every modified quarter), ``first_period``, ``last_period``, ``action`` ... The register's own
``match_window`` is informative only: FR-EVAL-02 is applied here from the matching rule file.
Older names (``id``, ``period``, ``type``, ``anomaly_code``) are accepted as fallbacks.
The comparison is refused when the number of errors read differs from ``error_count``.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from aegis import io_utils
from aegis.config import ConfigError, load_app_settings, period_to_index, resolve_path
from aegis.evaluation.freeze import ALERTS_FILE, read_frozen, resolve_run_dir
from aegis.evidence.runstate import read_yaml_file

EVALUATION_JSON = "evaluation.json"
EVALUATION_MD = "evaluation.md"
_HEX64 = re.compile(r"\b[0-9a-fA-F]{64}\b")


class EvaluationRefused(Exception):
    """The comparison is not allowed (not frozen, alerts changed, wrong dataset)."""


# --------------------------------------------------------------------------- matching rule
def load_matching_rule(run_dir: Path, path: Optional[str | Path] = None) -> tuple[dict, Path]:
    """The run's own copy (config_snapshot/), else the default from app settings."""
    if path is not None:
        p = resolve_path(path)
    else:
        hits = sorted((run_dir / "config_snapshot").glob("matching_rule_*.yaml"))
        p = hits[-1] if hits else load_app_settings().matching_rule_path
    if not p.is_file():
        raise ConfigError(f"The matching rule file was not found: {p}")
    data = read_yaml_file(p)
    for key in ("matching_rule", "register", "rule"):
        if not isinstance(data.get(key), dict):
            raise ConfigError(f"The matching rule file {p} has no '{key}' section.")
    if not data["register"].get("path"):
        raise ConfigError(f"The matching rule file {p} has no 'register.path'.")
    return data, p


# --------------------------------------------------------------------------- register parsing
def _first(d: dict, *keys: str) -> Any:
    for k in keys:
        if k in d and d[k] not in (None, "", []):
            return d[k]
    return None


def _periods(e: dict) -> list[str]:
    raw = _first(e, "periods", "modified_periods", "period")
    out: list[str] = []
    if isinstance(raw, str):
        out = [raw]
    elif isinstance(raw, list):
        out = [str(x) for x in raw if x]
    fp, lp = _first(e, "first_period"), _first(e, "last_period")
    if fp:
        out.append(str(fp))
    if lp:
        out.append(str(lp))
    valid = []
    for p in out:
        try:
            period_to_index(p)
            valid.append(p)
        except ValueError:
            continue
    return sorted(set(valid), key=period_to_index)


def parse_register(data: Any) -> list[dict]:
    """Normalise register entries to {id, error_type, series_id, country, series, periods,
    expected_code, action, raw_ok}."""
    entries = data
    if isinstance(data, dict):
        entries = _first(data, "errors", "entries", "register") or []
    out = []
    for i, e in enumerate(entries if isinstance(entries, list) else []):
        if not isinstance(e, dict):
            continue
        country = _first(e, "country")
        series = _first(e, "series")
        sid = _first(e, "series_id") or (f"{country}.{series}" if country and series else None)
        if sid and (not country or not series) and "." in str(sid):
            country, series = str(sid).split(".", 1)
        out.append({
            "id": str(_first(e, "error_id", "id") or f"E{i + 1:02d}"),
            "error_type": str(_first(e, "error_type", "type") or "unknown"),
            "error_type_label": _first(e, "error_type_label"),
            "expected_reason_code": _first(e, "expected_reason_code"),
            "other_series_id": _first(e, "other_series_id"),
            "series_id": sid,
            "country": country,
            "series": series,
            "periods": _periods(e),
            "expected_code": _first(e, "expected_anomaly_code", "anomaly_code", "expected_code"),
            "action": str(_first(e, "action", "new_value_or_action") or ""),
        })
    return out


# --------------------------------------------------------------------------- matching (FR-EVAL-02)
def _alert_series(a: dict, rule: dict) -> set[str]:
    out = {str(a.get("series_id"))}
    if a.get("anomaly_code") in set(rule.get("cross_series_alert_codes") or []):
        other = (a.get("reference_values") or {}).get("other_series_id")
        if other:
            out.add(str(other))
        cty = a.get("country")
        for s in rule.get("cross_series_pair") or []:
            out.add(f"{cty}.{s}")
    return out


def _is_deleted_row(err: dict, rule: dict) -> bool:
    types = {t.lower() for t in rule.get("deleted_row_error_types") or []}
    return err["error_type"].lower() in types or "delete" in err["action"].lower()


def error_window(err: dict, rule: dict) -> Optional[tuple[int, int]]:
    """(first, last) quarter index an alert period must fall in to match the error."""
    if not err["periods"]:
        return None
    first = period_to_index(err["periods"][0])
    last = period_to_index(err["periods"][-1])
    after = int(rule.get("deleted_row_quarters_after", 0)) if _is_deleted_row(err, rule) else int(
        rule.get("quarters_after_last_modified", 1))
    return first, last + after


def alert_matches(a: dict, err: dict, rule: dict) -> bool:
    if not err["series_id"] or err["series_id"] not in _alert_series(a, rule):
        return False
    win = error_window(err, rule)
    if win is None:
        return False
    try:
        p = period_to_index(str(a.get("period")))
    except ValueError:
        return False
    return win[0] <= p <= win[1]


def compare(alerts: list[dict], errors: list[dict], rule: dict, counting: dict) -> dict:
    """Apply the matching rule and compute recall and precision (FR-EVAL-02/03)."""
    if not counting.get("include_run_level_alerts", False):
        alerts = [a for a in alerts if a.get("country") != "RUN" and a.get("anomaly_code") != "AN08"]
    min_match = int(rule.get("min_matching_alerts", 1))
    matched_alert_ids: set[str] = set()
    per_error = []
    for err in errors:
        hits = [a for a in alerts if alert_matches(a, err, rule)]
        matched_alert_ids.update(str(a.get("alert_id")) for a in hits)
        win = error_window(err, rule)
        from aegis.config import index_to_period

        per_error.append({
            **err,
            "match_window": [index_to_period(win[0]), index_to_period(win[1])] if win else None,
            "found": len(hits) >= min_match,
            "matching_alert_ids": sorted(str(a.get("alert_id")) for a in hits),
            "methods": sorted({str(a.get("method")) for a in hits}),
            "anomaly_codes_found": sorted({str(a.get("anomaly_code")) for a in hits}),
            "expected_code_found": bool(err.get("expected_code")) and err.get("expected_code") in {
                a.get("anomaly_code") for a in hits},
        })
    n_err = len(errors)
    n_found = sum(1 for e in per_error if e["found"])
    n_alerts = len(alerts)
    n_match = len(matched_alert_ids)
    groups = {str(a.get("group_id")) for a in alerts}
    groups_matched = {str(a.get("group_id")) for a in alerts if str(a.get("alert_id")) in matched_alert_ids}
    by_type: dict[str, dict] = {}
    for e in per_error:
        t = by_type.setdefault(e["error_type"], {"errors": 0, "found": 0, "missed": 0, "methods": Counter()})
        t["errors"] += 1
        t["found" if e["found"] else "missed"] += 1
        t["methods"].update(e["methods"])
    by_type = {k: {**v, "methods": dict(sorted(v["methods"].items()))} for k, v in sorted(by_type.items())}
    unmatched = [{
        "alert_id": a.get("alert_id"), "series_id": a.get("series_id"), "period": a.get("period"),
        "method": a.get("method"), "anomaly_code": a.get("anomaly_code"),
        "reason_code": a.get("reason_code"), "severity": a.get("severity"), "rank": a.get("rank"),
        "note": counting.get("unmatched_alert_note", "May be a genuine movement; still needs review."),
    } for a in sorted(alerts, key=lambda x: (x.get("rank") or 10**9, str(x.get("alert_id"))))
        if str(a.get("alert_id")) not in matched_alert_ids]
    return {
        "errors": per_error,
        "counts": {
            "errors_total": n_err, "errors_found": n_found, "errors_missed": n_err - n_found,
            "alerts_total": n_alerts, "alerts_matching": n_match, "alerts_unmatched": n_alerts - n_match,
            "groups_total": len(groups), "groups_matching": len(groups_matched),
        },
        "recall": round(n_found / n_err, 4) if n_err else 0.0,
        "precision": round(n_match / n_alerts, 4) if n_alerts else 0.0,
        "group_precision": round(len(groups_matched) / len(groups), 4) if groups else 0.0,
        "by_error_type": by_type,
        "unmatched_alerts": unmatched,
    }


# --------------------------------------------------------------------------- report text
def evaluation_markdown(res: dict) -> str:
    c = res["counts"]
    lines = [
        f"# Evaluation of run {res['run_id']}",
        "",
        f"Evaluated {res['evaluated_at']} with matching rule {res['matching_rule']['id']} "
        f"v{res['matching_rule']['version']} (fixed before the first comparison). Alerts frozen "
        f"{res['frozen']['frozen_at']} (SHA-256 {res['frozen']['sha256'][:16]}...).",
        "",
        f"> Matching rule: {res['matching_rule']['text']}",
        "",
        "## Results",
        "",
        f"- Deliberate changes found: **{c['errors_found']} of {c['errors_total']}** "
        f"(recall {res['recall']:.0%}).",
        f"- Alerts linked to a deliberate change: **{c['alerts_matching']} of {c['alerts_total']}** "
        f"(precision {res['precision']:.0%}; by alert group {c['groups_matching']} of {c['groups_total']}, "
        f"{res['group_precision']:.0%}).",
        f"- Alerts not linked to a deliberate change: {c['alerts_unmatched']} (listed below; they may be "
        "genuine movements in the original data and still need review).",
        f"- Register file hash check: {res['register']['hash_check']}.",
        "",
        "## Per deliberate change",
        "",
        "| Id | Type | Series | Period(s) | Expected code | Found | Methods | Matching alerts |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for e in res["errors"]:
        lines.append(
            f"| {e['id']} | {e['error_type']} | {e['series_id']} | {', '.join(e['periods'])} | "
            f"{e.get('expected_code') or '–'} | {'Found' if e['found'] else 'Missed'} | "
            f"{', '.join(e['methods']) or '–'} | {', '.join(e['matching_alert_ids']) or '–'} |")
    lines += ["", "## By type of change", "", "| Type | Changes | Found | Missed | Methods |",
              "|---|---|---|---|---|"]
    for t, v in res["by_error_type"].items():
        meth = ", ".join(f"{m} ({n})" for m, n in v["methods"].items()) or "–"
        lines.append(f"| {t} | {v['errors']} | {v['found']} | {v['missed']} | {meth} |")
    lines += ["", f"## Alerts not linked to a deliberate change ({c['alerts_unmatched']})", "",
              "These are possible issues on the original BIS data or effects of a nearby change. They are",
              "not counted as found changes and are not assumed to be false alarms.", "",
              "| Rank | Alert | Series | Period | Method | Reason | Severity |", "|---|---|---|---|---|---|---|"]
    for u in res["unmatched_alerts"]:
        lines.append(f"| {u['rank']} | {u['alert_id']} | {u['series_id']} | {u['period']} | {u['method']} | "
                     f"{u['reason_code']} | {u['severity']} |")
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- entry point
def evaluate(run_id: str | Path, *, matching_rule_path: Optional[str | Path] = None) -> dict:
    """Compare a frozen run with the error register (FR-EVAL-03). Writes evaluation.json and
    evaluation.md once; if they exist, the saved result is returned unchanged (NFR-06).
    Raises EvaluationRefused when the run is not frozen, its alerts changed since freezing, or the
    run is not on the dataset the register describes."""
    run_dir = resolve_run_dir(run_id)
    frozen = read_frozen(run_dir)
    if frozen is None:
        raise EvaluationRefused(f"Run {run_dir.name} is not frozen. Freeze it first "
                                f"(python -m aegis freeze {run_dir.name}); the register stays sealed until then.")
    alerts_path = run_dir / ALERTS_FILE
    if not alerts_path.is_file() or io_utils.sha256_file(alerts_path) != frozen.get("sha256"):
        raise EvaluationRefused(f"The alerts of run {run_dir.name} changed since they were frozen; "
                                "comparison refused.")
    existing = run_dir / EVALUATION_JSON
    if existing.is_file():
        res = io_utils.read_json(existing)
        return {**res, "already_evaluated": True, "ok": True,
                "message": "This run was already evaluated; the saved result is shown."}

    rule_doc, rule_path = load_matching_rule(run_dir, matching_rule_path)
    meta, rule, counting = rule_doc["matching_rule"], rule_doc["rule"], rule_doc.get("counting") or {}
    ident = io_utils.read_json(run_dir / "run.json") if (run_dir / "run.json").is_file() else {}
    want = meta.get("applies_to_dataset")
    if want and ident.get("dataset") != want:
        raise EvaluationRefused(f"Run {run_dir.name} is on the '{ident.get('dataset')}' dataset; the "
                                f"error register describes the '{want}' dataset.")

    reg_path = resolve_path(rule_doc["register"]["path"])
    if not reg_path.is_file():
        raise FileNotFoundError(f"The error register was not found at the path given in {rule_path.name}.")
    reg_hash = io_utils.sha256_file(reg_path)
    hash_check = "no hash file configured"
    hf = rule_doc["register"].get("hash_file")
    if hf:
        hfp = resolve_path(hf)
        if hfp.is_file():
            m = _HEX64.search(hfp.read_text(encoding="utf-8"))
            hash_check = ("matches the recorded hash" if m and m.group(0).lower() == reg_hash
                          else "DOES NOT match the recorded hash")
        else:
            hash_check = "hash file not found"
    reg_data = io_utils.read_json(reg_path)
    errors = parse_register(reg_data)
    declared = reg_data.get("error_count") if isinstance(reg_data, dict) else None
    if declared is not None and int(declared) != len(errors):
        raise EvaluationRefused(f"The error register declares {declared} errors but {len(errors)} "
                                "could be read; comparison refused.")
    unreadable = [e["id"] for e in errors if not e["series_id"] or not e["periods"]]
    if unreadable:
        raise EvaluationRefused("Series or periods could not be read for register entries "
                                f"{', '.join(unreadable)}; comparison refused.")
    alerts = io_utils.read_json(alerts_path).get("alerts", [])

    tz = None
    try:
        from zoneinfo import ZoneInfo

        from aegis.evidence.runstate import load_run_state

        st = load_run_state(run_dir)
        tz = ZoneInfo(st.profile.review.timezone) if st.profile is not None else None
    except Exception:  # noqa: BLE001
        tz = None
    now = datetime.now(tz) if tz else datetime.now().astimezone()
    res = {
        "run_id": ident.get("run_id", run_dir.name),
        "evaluated_at": now.isoformat(timespec="seconds"),
        "matching_rule": {"id": meta.get("id"), "version": str(meta.get("version")),
                          "effective_date": str(meta.get("effective_date")),
                          "text": " ".join(str(meta.get("text", "")).split()),
                          "file": rule_path.name, "sha256": io_utils.sha256_file(rule_path)},
        "register": {"file": reg_path.name, "sha256": reg_hash, "hash_check": hash_check,
                     "errors_read": len(errors),
                     "error_count_declared": declared},
        "frozen": {"frozen_at": frozen.get("frozen_at"), "sha256": frozen.get("sha256"),
                   "alert_count": frozen.get("alert_count")},
        **compare(alerts, errors, rule, counting),
    }
    io_utils.write_json_new(run_dir / EVALUATION_JSON, res)
    io_utils.write_text_new(run_dir / EVALUATION_MD, evaluation_markdown(res))
    return {**res, "already_evaluated": False, "ok": True,
            "message": (f"{res['counts']['errors_found']} of {res['counts']['errors_total']} deliberate "
                        f"changes found; precision {res['precision']:.0%}.")}


__all__ = ["evaluate", "EvaluationRefused", "compare", "parse_register", "load_matching_rule",
           "alert_matches", "evaluation_markdown"]
