"""Alerts of a saved run for the "Things to check" screen (FR-UI-02, FR-UI-03, FR-UI-12).

Read-only. Everything comes from the files the run wrote, exactly as stored:
- ``stage4_alerts.json`` (alerts with the backend summary text, rank, groups) via
  ``aegis.pipeline.runs.load_run``; the run-level evidence-gap alert AN08 of the latest evidence
  version (``evidence_v<k>/an08_alert.json``) is listed first, as in the classic interface;
- current review status = latest decision version (``reviews.jsonl``, FR-REV-03), history via
  ``aegis.pipeline.review.decision_history``;
- chart values from ``stage2_clean.csv`` (the cleaned dataset the methods used);
- ``model_evidence.json`` entries of the alert's method.
No detection statistic is recomputed: the "usual range" is the alert's stored ``expected_range``
(at the alert quarter only) and the before/after levels stored for a lasting shift (M3).
"""
from __future__ import annotations

import csv
import functools
import io
from pathlib import Path
from typing import Any, Optional

from aegis.pipeline import runs as aegis_runs

from api.views import json_safe, read_json

SEVERITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}
REVIEW_STATUSES = ("New", "Confirmed anomaly", "Expected movement", "False positive", "Deferred")
SORT_KEYS = ("rank", "severity", "score", "period", "country", "series", "status")


class BadFilter(ValueError):
    """A query parameter with a value the API cannot use (field, message)."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


# --------------------------------------------------------------------------- loading
def _run_profile(run_dir: Path) -> Any:
    try:
        from aegis.pipeline.review import run_profile

        return run_profile(run_dir)
    except Exception:  # noqa: BLE001 - names are a nicety; codes still work
        return None


def _country_names(run_dir: Path, profile: Any = None) -> dict[str, str]:
    try:
        profile = profile if profile is not None else _run_profile(run_dir)
        return dict(profile.countries) if profile is not None else {}
    except Exception:  # noqa: BLE001 - names are a nicety; codes still work
        return {}


def add_summary_fr(alerts: list[dict], profile: Any) -> list[dict]:
    """Copies of the alerts with ``summary_fr`` (French display text, decision D-086) computed on demand
    from the saved fields with the profile the run was made with. Display only: the saved English
    ``summary`` is unchanged and nothing is written. None when no French text can be made."""
    from aegis.pipeline.explain_fr import get_french_texts, summary_fr

    fr = get_french_texts()
    out = []
    for a in alerts:
        if isinstance(a, dict):
            a = dict(a)
            a["summary_fr"] = summary_fr(a, profile, fr) if fr and profile is not None else None
        out.append(a)
    return out


def _an08(run: dict) -> Optional[dict]:
    versions = run.get("evidence_versions") or []
    if not versions:
        return None
    latest = max(versions, key=lambda v: int(v.get("version") or 0))
    a = read_json(Path(latest["dir"]) / "an08_alert.json")
    return a if isinstance(a, dict) and a.get("alert_id") else None


def load_alerts(run_dir: Path) -> dict:
    """{run, alerts (stored dicts + current review_status + summary_fr for display, AN08 first),
    groups {group_id: group}, country_names}."""
    run = aegis_runs.load_run(run_dir)
    cur = run.get("current_status") or {}
    alerts: list[dict] = []
    for a in run.get("alerts") or []:
        if isinstance(a, dict):
            a = dict(a)
            a["review_status"] = cur.get(a.get("alert_id"), a.get("review_status") or "New")
            alerts.append(a)
    an08 = _an08(run)
    if an08 and an08["alert_id"] not in {a.get("alert_id") for a in alerts}:
        an08 = dict(an08)
        an08["review_status"] = cur.get(an08["alert_id"], an08.get("review_status") or "New")
        alerts.insert(0, an08)  # no rank: the audit trail has a gap, shown first
    groups = {g["group_id"]: g for g in (run.get("groups") or []) if isinstance(g, dict) and g.get("group_id")}
    profile = _run_profile(Path(run_dir))
    return {"run": run, "alerts": add_summary_fr(alerts, profile), "groups": groups,
            "country_names": _country_names(Path(run_dir), profile)}


def _also_flagged(a: dict) -> list[dict]:
    rv = a.get("reference_values") if isinstance(a.get("reference_values"), dict) else {}
    out = []
    for x in rv.get("also_flagged") or []:
        if isinstance(x, dict):
            out.append({"method": x.get("method"), "reason_code": x.get("reason_code"),
                        "anomaly_code": x.get("anomaly_code"), "series_id": x.get("series_id"),
                        "period": x.get("period"), "score": x.get("score"), "threshold": x.get("threshold")})
    return out


def _ways(a: dict, groups: dict) -> list[str]:
    """All methods that flagged this quarter of this series: the alert's group + also_flagged."""
    ms = set()
    if a.get("method"):
        ms.add(a["method"])
    g = groups.get(a.get("group_id"))
    if g:
        ms.update(m for m in g.get("methods") or [] if m)
    ms.update(x["method"] for x in _also_flagged(a) if x.get("method"))
    return sorted(ms)


def list_item(a: dict, groups: dict, names: dict) -> dict:
    """One row of the alert table (fields as stored; nothing recomputed)."""
    er = a.get("expected_range") if isinstance(a.get("expected_range"), list) else None
    rv = a.get("reference_values") if isinstance(a.get("reference_values"), dict) else {}
    g = groups.get(a.get("group_id")) or {}
    return {
        "alert_id": a.get("alert_id"),
        "rank": a.get("rank"),
        "severity": a.get("severity"),
        "country": a.get("country"),
        "country_name": names.get(a.get("country"), a.get("country")),
        "series": a.get("series"),
        "series_id": a.get("series_id"),
        "period": a.get("period"),
        "reason_code": a.get("reason_code"),
        "anomaly_code": a.get("anomaly_code"),
        "control_id": a.get("control_id"),
        "method": a.get("method"),
        "methods": _ways(a, groups),
        "also_flagged": _also_flagged(a),
        "score": a.get("score"),
        "threshold": a.get("threshold"),
        "value": a.get("observed_value"),
        "expected_low": er[0] if er and len(er) == 2 else None,
        "expected_high": er[1] if er and len(er) == 2 else None,
        "summary": a.get("summary"),
        "summary_fr": a.get("summary_fr"),
        "explanation_status": a.get("explanation_status"),
        "group_id": a.get("group_id"),
        "group_size": len(g.get("alert_ids") or []) or 1,
        "review_status": a.get("review_status") or "New",
        "moved_back_next_quarter": rv.get("moved_back_next_quarter"),
    }


# --------------------------------------------------------------------------- filtering
def _csv_param(v: Optional[str]) -> list[str]:
    return [x.strip() for x in (v or "").split(",") if x.strip()]


def _check_period(field: str, v: Optional[str]) -> Optional[str]:
    if not v:
        return None
    from aegis.config import period_to_index

    try:
        period_to_index(v)
    except Exception:  # noqa: BLE001
        raise BadFilter(field, "Please give a quarter like 2016-Q1.") from None
    return v


def filter_and_sort(items: list[dict], *, country=None, period_from=None, period_to=None, severity=None,
                    method=None, status=None, reason=None, series=None, q=None, sort=None) -> list[dict]:
    """Filters only filter (all optional, comma-separated lists allowed); default order = the run's
    ranking as stored. ``method`` matches any way the quarter was flagged, i.e. the ``methods``
    list shown as "ways" chips (decision D-045)."""
    countries = {c.upper() for c in _csv_param(country)}
    sevs = {s.capitalize() for s in _csv_param(severity)}
    bad = sevs - set(SEVERITY_ORDER)
    if bad:
        raise BadFilter("severity", "Importance must be High, Medium or Low.")
    methods = {m.upper() for m in _csv_param(method)}
    statuses = set(_csv_param(status))
    bad = statuses - set(REVIEW_STATUSES)
    if bad:
        raise BadFilter("status", "Decision must be one of: " + ", ".join(REVIEW_STATUSES) + ".")
    reasons = {r.upper() for r in _csv_param(reason)}
    seriess = {s.upper() for s in _csv_param(series)}
    p_from = _check_period("period_from", period_from)
    p_to = _check_period("period_to", period_to)
    text = (q or "").strip().lower()

    out = []
    for it in items:
        if countries and (it.get("country") or "").upper() not in countries:
            continue
        if sevs and it.get("severity") not in sevs:
            continue
        if methods and not methods & {m.upper() for m in it.get("methods") or [it.get("method") or ""]}:
            continue  # D-045: any way the quarter was flagged (method + group + also_flagged)
        if statuses and it.get("review_status") not in statuses:
            continue
        if reasons and (it.get("reason_code") or "").upper() not in reasons:
            continue
        if seriess and (it.get("series") or "").upper() not in seriess:
            continue
        per = it.get("period") or ""
        if (p_from or p_to) and not _is_quarter(per):
            continue
        if p_from and per < p_from:
            continue
        if p_to and per > p_to:
            continue
        if text:
            hay = " ".join(str(it.get(k) or "") for k in (
                "alert_id", "country", "country_name", "series", "series_id", "period", "reason_code",
                "summary", "summary_fr", "review_status", "severity")).lower()
            if text not in hay:
                continue
        out.append(it)

    key = (sort or "").strip()
    if key:
        desc = key.startswith("-")
        name = key.lstrip("-")
        if name not in SORT_KEYS:
            raise BadFilter("sort", "Sort by one of: " + ", ".join(SORT_KEYS) + " (add - for the reverse order).")
        if name != "rank" or desc:
            out = _sorted(out, name, desc)
    return out


def _is_quarter(p: str) -> bool:
    return len(p) == 7 and p[4:6] == "-Q"


def _sorted(items: list[dict], name: str, desc: bool) -> list[dict]:
    """Stable sort (ties keep the ranking order); items without a value always come last."""

    def k(it: dict) -> Any:
        if name == "rank":
            return it.get("rank")
        if name == "severity":
            return SEVERITY_ORDER.get(it.get("severity"))
        if name == "score":
            s = it.get("score")
            return s if isinstance(s, (int, float)) else None
        if name == "status":
            st = it.get("review_status")
            return REVIEW_STATUSES.index(st) if st in REVIEW_STATUSES else None
        return it.get(name) or None

    with_value = [it for it in items if k(it) is not None]
    without = [it for it in items if k(it) is None]
    return sorted(with_value, key=k, reverse=desc) + without


def summary_counts(items: list[dict]) -> dict:
    by_sev = {"High": 0, "Medium": 0, "Low": 0}
    by_status = {s: 0 for s in REVIEW_STATUSES}
    for it in items:
        if it.get("severity") in by_sev:
            by_sev[it["severity"]] += 1
        st = it.get("review_status") or "New"
        by_status[st] = by_status.get(st, 0) + 1
    return {"by_severity": by_sev, "by_status": by_status,
            "decided": len(items) - by_status.get("New", 0), "open": by_status.get("New", 0)}


def facets(items: list[dict], names: dict) -> dict:
    def uniq(key: str) -> list:
        return sorted({it.get(key) for it in items if it.get(key)})

    countries = uniq("country")
    return {
        "countries": [{"code": c, "name": names.get(c, c)} for c in countries],
        "periods": [p for p in uniq("period") if _is_quarter(p)],
        "methods": uniq("method"),
        "reasons": uniq("reason_code"),
        "series": uniq("series"),
        "severities": [s for s in SEVERITY_ORDER if any(it.get("severity") == s for it in items)],
        "statuses": list(REVIEW_STATUSES),
    }


def alerts_payload(run_dir: Path, params: dict) -> dict:
    data = load_alerts(run_dir)
    names = data["country_names"]
    items = [list_item(a, data["groups"], names) for a in data["alerts"]]
    shown = filter_and_sort(items, **params)
    run = data["run"]
    return json_safe({
        "run_id": run.get("run_id"),
        "total": len(items),
        "filtered": len(shown),
        "counts": summary_counts(items),
        "facets": facets(items, names),
        "alerts": shown,
    })


# --------------------------------------------------------------------------- one alert + chart
@functools.lru_cache(maxsize=16)
def _clean_rows(path_str: str, mtime: float) -> dict[str, list[dict]]:
    """{series_id: [{period, value}]} from stage2_clean.csv (cached per file version)."""
    out: dict[str, list[dict]] = {}
    with open(path_str, "r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            sid = row.get("series_id")
            if not sid:
                continue
            raw = (row.get("value") or "").strip()
            try:
                val: Optional[float] = float(raw) if raw else None
            except ValueError:
                val = None
            out.setdefault(sid, []).append({"period": row.get("period"), "value": val})
    for pts in out.values():
        pts.sort(key=lambda p: p["period"] or "")
    return out


def clean_series(run_dir: Path) -> dict[str, list[dict]]:
    p = Path(run_dir) / "stage2_clean.csv"
    try:
        return _clean_rows(str(p), p.stat().st_mtime)
    except OSError:
        return {}


# --------------------------------------------------------------------------- D-044 usual range (M2)
BAND_TOLERANCE = 1e-9


@functools.lru_cache(maxsize=8)
def _m2_scores(clean_str: str, clean_mtime: float, profile_str: str, profile_mtime: float,
               series_id: str) -> Optional[tuple]:
    """(SeriesData, scores) of one series, from the existing M2 code used read-only:
    aegis.detection.base.build_panel + aegis.detection.robust_z.RobustZ.score_series, with the
    profile saved with the run. Nothing is written; no aegis code is changed."""
    import pandas as pd

    from aegis.config import load_profile
    from aegis.detection.base import build_panel
    from aegis.detection.robust_z import RobustZ

    profile = load_profile(profile_str)
    df = pd.read_csv(clean_str, dtype=str, keep_default_na=False)
    sd = build_panel(df, profile).get(series_id)
    if sd is None:
        return None
    return sd, RobustZ(profile).score_series(sd), float(profile.detection.robust_z.threshold)


def rebuilt_m2_band(a: dict, run_dir: Path) -> Optional[list[dict]]:
    """Usual range of every scorable quarter of the series of an M2 alert (decision D-044):
    previous value moved by median +/- threshold x spread (same formula as the stored
    expected_range). Returned only if, at the alert quarter, it equals the stored expected_range
    within 1e-9; otherwise None (the caller keeps the stored point range)."""
    from aegis.detection.robust_z import change_to_value

    er = a.get("expected_range")
    if a.get("method") != "M2" or not (isinstance(er, list) and len(er) == 2):
        return None
    clean = Path(run_dir) / "stage2_clean.csv"
    snaps = sorted((Path(run_dir) / "config_snapshot").glob("profile_*.yaml"))
    if not clean.is_file() or not snaps:
        return None
    try:
        got = _m2_scores(str(clean), clean.stat().st_mtime, str(snaps[0]), snaps[0].stat().st_mtime,
                         a.get("series_id") or "")
    except Exception:  # noqa: BLE001 - fall back to the stored point range
        return None
    if got is None:
        return None
    sd, scores, thr = got
    band: list[dict] = []
    for i, s in sorted(scores.items()):
        prev = sd.value_at(i - 1)
        if s.get("spread") is None or s.get("median") is None or prev is None:
            continue
        lo = change_to_value(prev, s["median"] - thr * s["spread"], sd.change_kind)
        hi = change_to_value(prev, s["median"] + thr * s["spread"], sd.change_kind)
        band.append({"period": sd.periods[i], "low": min(lo, hi), "high": max(lo, hi)})
    at = next((b for b in band if b["period"] == a.get("period")), None)
    s_lo, s_hi = min(float(er[0]), float(er[1])), max(float(er[0]), float(er[1]))
    if at is None or abs(at["low"] - s_lo) > BAND_TOLERANCE or abs(at["high"] - s_hi) > BAND_TOLERANCE:
        return None
    return band


def _chart(a: dict, run_dir: Path, names: dict) -> Optional[dict]:
    sid = a.get("series_id") or ""
    if not sid or a.get("country") == "RUN":  # run-level alert (AN08): no series to draw
        return None
    data = clean_series(run_dir)
    source = "clean_dataset"
    points = data.get(sid)
    if points is None:  # e.g. a failed run without the cleaned file: the stored observations
        source = "supporting_observations"
        points = sorted(({"period": o.get("period"), "value": o.get("value")}
                         for o in a.get("supporting_observations") or [] if o.get("series_id") == sid),
                        key=lambda p: p["period"] or "")
    rv = a.get("reference_values") if isinstance(a.get("reference_values"), dict) else {}
    er = a.get("expected_range") if isinstance(a.get("expected_range"), list) else None
    usual = ([{"period": a.get("period"), "low": er[0], "high": er[1]}]
             if er and len(er) == 2 and a.get("period") else None)
    usual_source = "stored_point" if usual else None
    rebuilt = rebuilt_m2_band(a, Path(run_dir)) if usual else None
    if rebuilt:
        usual, usual_source = rebuilt, "rebuilt_series"
    levels = None
    if a.get("reason_code") == "PERSISTENT_SHIFT":
        levels = {
            "before": {"periods": rv.get("before_periods"), "mean": rv.get("before_mean")},
            "after": {"periods": rv.get("after_periods"), "mean": rv.get("after_mean")},
            "expected_after": {"periods": rv.get("after_periods"), "mean": rv.get("expected_after_mean")},
        }
    chart: dict[str, Any] = {
        "country": a.get("country"),
        "country_name": names.get(a.get("country"), a.get("country")),
        "series": a.get("series"),
        "series_id": sid,
        "source": source,
        "points": points,
        "alert_point": {"period": a.get("period"), "value": a.get("observed_value")},
        "usual_range": usual,
        "usual_range_source": usual_source,
        "levels": levels,
        "repeated_periods": rv.get("repeated_periods") if a.get("reason_code") == "STALE_SERIES" else None,
        "peers": None,
        "other_series": None,
    }
    if a.get("reason_code") == "PEER_DIVERGENCE":
        peers = []
        for psid in a.get("comparison_group") or []:
            cc = psid.split(".", 1)[0]
            peers.append({"country": cc, "country_name": names.get(cc, cc), "series_id": psid,
                          "points": data.get(psid, [])})
        chart["peers"] = peers
        chart["peer_changes"] = {"values": rv.get("peer_values"), "median": rv.get("peer_median"),
                                 "own_change": rv.get("change"), "unit_label": rv.get("unit_label")}
    if a.get("reason_code") == "CROSS_SERIES_INCONSISTENCY":
        osid = rv.get("other_series_id")
        if osid:
            chart["other_series"] = {"series": osid.split(".", 1)[-1], "series_id": osid,
                                     "points": data.get(osid, [])}
    return chart


def alert_detail(run_dir: Path, alert_id: str) -> Optional[dict]:
    """Body of GET /api/runs/{run_id}/alerts/{alert_id}, or None if the alert is not in the run."""
    data = load_alerts(run_dir)
    names = data["country_names"]
    alert = next((a for a in data["alerts"] if a.get("alert_id") == alert_id), None)
    if alert is None:
        return None
    groups = data["groups"]
    g = groups.get(alert.get("group_id"))
    others = [list_item(x, groups, names) for x in data["alerts"]
              if g and x.get("group_id") == g.get("group_id") and x.get("alert_id") != alert_id]
    try:
        from aegis.pipeline.review import decision_history

        history = decision_history(run_dir, alert_id)
    except Exception:  # noqa: BLE001 - unreadable reviews file: show no history, never fail
        history = []
    me = data["run"].get("model_evidence")
    me_list = me.get("methods") if isinstance(me, dict) else me if isinstance(me, list) else []
    ways = _ways(alert, groups)
    full = dict(alert)
    full["country_name"] = names.get(alert.get("country"), alert.get("country"))
    full["methods"] = ways
    return json_safe({
        "run_id": data["run"].get("run_id"),
        "alert": full,
        "item": list_item(alert, groups, names),
        "group": None if not g else {
            "group_id": g.get("group_id"), "rank": g.get("rank"), "severity": g.get("severity"),
            "methods": g.get("methods"), "alert_ids": g.get("alert_ids"),
            "max_norm_score": g.get("max_norm_score"), "other_alerts": others,
        },
        "model_evidence": [m for m in me_list or [] if isinstance(m, dict) and m.get("method") in ways],
        "review": {
            "current_status": alert.get("review_status") or "New",
            "latest": history[-1] if history else None,
            "history": history,
        },
        "chart": _chart(alert, Path(run_dir), names),
    })


def alerts_csv_with_decisions(run_dir: Path, only_ids: Optional[set] = None) -> Optional[str]:
    """The stored alerts CSV with one column appended: ``current_decision`` = latest review status
    of the alert, New if none (decision D-046). The stored file is only read, never changed.
    ``only_ids``: keep only these alerts (filtered download, parity with the classic Alerts page),
    in the stored order."""
    path = alerts_csv_path(run_dir)
    if path is None:
        return None
    run = aegis_runs.load_run(run_dir)
    cur = run.get("current_status") or {}
    with open(path, "r", encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        return ""
    header = rows[0]
    idx = header.index("alert_id") if "alert_id" in header else None
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header + ["current_decision"])
    for r in rows[1:]:
        aid = r[idx] if idx is not None and idx < len(r) else None
        if only_ids is not None and aid not in only_ids:
            continue
        w.writerow(r + [cur.get(aid, "New") if aid else "New"])
    return buf.getvalue()


def alerts_csv_path(run_dir: Path) -> Optional[Path]:
    """The run's alerts CSV (stage4_alerts.csv), else alerts_dataset.csv of the latest evidence."""
    p = Path(run_dir) / "stage4_alerts.csv"
    if p.is_file():
        return p
    for _k, d in reversed(aegis_runs.evidence_dirs(Path(run_dir))):
        q = d / "alerts_dataset.csv"
        if q.is_file():
            return q
    return None


__all__ = ["BadFilter", "alerts_payload", "alert_detail", "alerts_csv_path", "alerts_csv_with_decisions",
           "add_summary_fr",
           "rebuilt_m2_band", "SORT_KEYS",
           "REVIEW_STATUSES"]
