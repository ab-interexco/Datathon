"""Stage 4 - Explain: plain-English summary per alert, EX-01 check, stage4_alerts.json / .csv.

SRS: FR-EXP-01 (every alert carries all mandatory fields; review_status = New), FR-EXP-02 (IDs from
models.make_alert_id / make_group_id), FR-EXP-03 (summary <= ``explanation.max_words`` words, from a
template per reason code, filled only with detection results; never states an "error" as a fact -
forbidden words come from the profile), FR-EXP-04 (supporting observations kept from the raw alert),
FR-EXP-05 (EX-01: mandatory fields present and the numbers quoted equal the alert's score and
threshold; otherwise explanation_status = INCOMPLETE), FR-EXP-06 (stage4_alerts.json + .csv),
FR-EVD-12. Technical design section 8.

An alert is a possible issue that needs review, never a confirmed error.
"""
from __future__ import annotations

import csv
import io
import json
import re
from typing import Any, Callable, Optional

from aegis.config import Profile, period_to_index
from aegis.context import RunContext
from aegis.io_utils import to_jsonable
from aegis.pipeline.quality import plain_number
from aegis.models import (
    METHOD_CODES,
    REASON_CODES,
    REASON_TO_ANOMALY,
    Alert,
    AlertGroup,
    make_alert_id,
    make_group_id,
)

STAGE_FILE = "stage4_alerts.json"
CSV_FILE = "stage4_alerts.csv"
NO_SCORE_METHODS = ("M0", "EV")  # rule checks without a numeric score (score/threshold null)
MANDATORY = ("alert_id", "group_id", "run_id", "series_id", "country", "series", "period", "method",
             "method_version", "control_id", "anomaly_code", "reason_code", "severity", "rank",
             "summary")
CSV_COLUMNS = (
    "rank", "group_id", "alert_id", "severity", "series_id", "country", "series", "period",
    "observed_value", "method", "method_version", "control_id", "anomaly_code", "reason_code",
    "score", "threshold", "expected_low", "expected_high", "comparison_group", "summary",
    "triggering_factors", "supporting_observations", "reference_values", "explanation_status",
    "review_status", "run_id",
)


# --------------------------------------------------------------------------- formatting
def fmt_score(x: Optional[float]) -> str:
    """How a score is quoted in a summary (EX-01 compares with this exact text)."""
    if x is None:
        return ""
    x = float(x)
    return str(int(x)) if x.is_integer() else f"{x:.2f}"


def fmt_threshold(x: Optional[float]) -> str:
    """How a threshold is quoted in a summary (EX-01 compares with this exact text)."""
    if x is None:
        return ""
    return f"{float(x):g}"


def _n(x: Any, spec: str = ".2f") -> str:
    return "n/a" if x is None else format(float(x), spec)


def _signed(x: Any) -> str:
    return "n/a" if x is None else f"{float(x):+.2f}"


def word_count(text: str) -> int:
    return len(text.split())


def forbidden_found(text: str, forbidden: list[str]) -> list[str]:
    """Forbidden words (or words starting with them, e.g. 'errors') present in the text."""
    out = []
    for w in forbidden:
        if re.search(r"\b" + re.escape(w.lower()), text.lower()):
            out.append(w)
    return out


class _Names:
    """Plain names from the profile (no hard-coded countries or series)."""

    def __init__(self, profile: Profile):
        self.profile = profile

    def country(self, code: str) -> str:
        return self.profile.countries.get(code, code)

    def label(self, series: str) -> str:
        spec = self.profile.series.get(series)
        return spec.label if spec is not None and spec.label else series

    def unit(self, series: str, rv: Optional[dict] = None) -> str:
        """Unit of a quarterly change: '%' for log changes, ' points' for differences."""
        kind = (rv or {}).get("change_kind")
        if kind is None:
            spec = self.profile.series.get(series)
            kind = spec.change if spec is not None else "diff"
        return "%" if kind == "log_pct" else " points"


# --------------------------------------------------------------------------- templates
class _RV:
    """Tolerant access to reference_values: a missing or empty key returns None and is recorded,
    so the template drops the clause (never prints 'None') and EX-01 marks the alert INCOMPLETE."""

    def __init__(self, rv: Optional[dict]):
        self.rv = rv if isinstance(rv, dict) else {}
        self.missing: list[str] = []

    def need(self, key: str) -> Any:
        v = self.rv.get(key)
        if v is None or v == "" or v == [] or v == {}:
            if key not in self.missing:
                self.missing.append(key)
            return None
        return v

    def num(self, key: str) -> Optional[float]:
        v = self.need(key)
        try:
            return None if v is None else float(v)
        except (TypeError, ValueError):
            if key not in self.missing:
                self.missing.append(key)
            return None

    def opt(self, key: str, default: Any = None) -> Any:
        v = self.rv.get(key)
        return default if v is None or v == "" else v


def _who(a: dict, nm: _Names) -> str:
    return f"{nm.label(a.get('series', ''))} for {nm.country(a.get('country', ''))}"


def _score_clause(a: dict, lead: str, tail: str = "") -> str:
    """' This change scores 5.43, above the alert limit of 3.5.' - only with both numbers."""
    if a.get("score") is None or a.get("threshold") is None:
        return ""
    return (f" {lead} {fmt_score(a['score'])}, above the alert limit of "
            f"{fmt_threshold(a['threshold'])}{tail}.")


def _t_missing_period(a: dict, rv: _RV, nm: _Names) -> str:
    latest = " It is the latest required quarter." if a.get("severity") == "High" else ""
    avail, exp = rv.need("available_periods_count"), rv.need("expected_periods_count")
    count = (f" ({plain_number(avail)} of {plain_number(exp)} expected quarters present)"
             if avail is not None and exp is not None else "")
    return (f"{_who(a, nm)} has no row for {a.get('period')}: the quarter is absent from the "
            f"file{count}.{latest} Detection could not check this quarter. This may be a gap in the "
            f"extract and needs review.")


def _t_missing_value(a: dict, rv: _RV, nm: _Names) -> str:
    latest = " It is the latest required quarter." if a.get("severity") == "High" else ""
    return (f"{_who(a, nm)} has a row for {a.get('period')} but its value is empty.{latest} The "
            f"empty value was set aside, so detection could not check this quarter. This may be a "
            f"gap in the source or the extract and needs review.")


def _t_duplicate(a: dict, rv: _RV, nm: _Names) -> str:
    rows = rv.opt("duplicate_rows", []) or []
    n = rv.need("duplicate_count")
    vals = ", ".join("empty" if (r or {}).get("value") is None else plain_number(r["value"])
                     for r in rows if isinstance(r, dict))
    if rv.opt("identical_values") is True:
        same = ", with the same value"
    elif vals:
        same = f", with different values ({vals})"
    else:
        same = ""
    count = f"{plain_number(n)} rows" if n is not None else "more than one row"
    return (f"{_who(a, nm)} has {count} for {a.get('period')} where one is expected{same}. The "
            f"first row was kept for detection and the others were set aside. This may be a "
            f"duplicated record and needs review.")


def _t_out_of_limits(a: dict, rv: _RV, nm: _Names) -> str:
    lim = rv.need("limits") or {}
    v = a.get("observed_value")
    lo, hi = lim.get("min"), lim.get("max")
    if v is not None and lo is not None and v < lo:
        side = f", below the minimum of {plain_number(lo)} set in the profile"
    elif v is not None and hi is not None and v > hi:
        side = f", above the maximum of {plain_number(hi)} set in the profile"
    else:
        side = ", outside the limits set in the profile"
    shown = plain_number(v) if v is not None else "a value"
    return (f"{_who(a, nm)} in {a.get('period')} is {shown}{side}. Such a value is outside the "
            f"plausible range, so it was set aside from detection. This may be a data issue and "
            f"needs review.")


def _t_point(a: dict, rv: _RV, nm: _Names) -> str:
    u = nm.unit(a.get("series", ""), rv.rv)
    change, median, spread = rv.num("change"), rv.num("median"), rv.num("spread")
    window = rv.opt("window_used")
    if change is not None:
        move = "rose" if change >= 0 else "fell"
        s1 = (f"{_who(a, nm)} {move} in {a.get('period')}: a change of {_signed(change)}{u} versus "
              f"the previous quarter.")
    else:
        s1 = f"{_who(a, nm)} changed unusually in {a.get('period')} versus the previous quarter."
    s2 = ""
    if median is not None:
        over = f"Over the last {plain_number(window)} quarters" if window is not None else "Recently"
        sp = f" (typical spread {_n(spread)})" if spread is not None else ""
        s2 = f" {over} changes were usually around {_signed(median)}{u}{sp}."
    return (s1 + s2 + _score_clause(a, "This change scores") +
            " It may be a data issue or a genuine movement and needs review.")


def _t_shift(a: dict, rv: _RV, nm: _Names) -> str:
    """PERSISTENT_SHIFT (M3, decision D-026). The shift is measured against the level expected from
    the series' usual trend (``expected_after_mean``): the % is quoted next to that expected level,
    signed by ``signed_relative_shift`` / ``direction``. For series whose level is near zero (GAP)
    detection gives no % but a standardised shift beyond the usual trend (``shift``)."""
    before, after = rv.num("before_mean"), rv.num("after_mean")
    expected = rv.opt("expected_after_mean")

    def _f(v: Any) -> Optional[float]:
        try:
            return None if v is None else float(v)
        except (TypeError, ValueError):
            return None

    expected = _f(expected)
    signed_rel = _f(rv.opt("signed_relative_shift"))
    rel = _f(rv.opt("relative_shift"))
    abs_shift = _f(rv.opt("shift"))
    direction = _f(rv.opt("direction"))
    if signed_rel is None and rel is not None:
        sign = (1 if direction > 0 else -1) if direction else \
            (1 if (abs_shift or 0) >= 0 else -1)
        signed_rel = abs(rel) * sign
    nb, na = rv.opt("before_periods"), rv.opt("after_periods")
    nb = len(nb) if isinstance(nb, list) else nb
    na = len(na) if isinstance(na, list) else na
    when = rv.opt("change_period") or a.get("period")
    nxt = f"the next {plain_number(na)} quarters" if na is not None else "the following quarters"
    s = f"From {when}, {_who(a, nm)} moved to a different level"
    if after is not None and expected is not None:
        s += f": average {_n(after)} over {nxt} versus about {_n(expected)} expected from its usual trend"
        if signed_rel is not None:
            s += f" ({100 * signed_rel:+.0f}%)"
        elif abs_shift is not None and rv.opt("shift_measure") == "standardised":
            s += f", a shift of {_signed(abs_shift)} beyond that trend"
        if before is not None:
            prv = f"the previous {plain_number(nb)} quarters" if nb is not None else "before"
            s += f"; it averaged {_n(before)} over {prv}"
    elif after is not None and before is not None:
        prv = f"the previous {plain_number(nb)}" if nb is not None else "the quarters before"
        s += f": average {_n(after)} over {nxt} versus {_n(before)} over {prv}"
    s += "."
    dur = rv.opt("duration_quarters")
    if dur is not None:
        s += f" The new level lasted {plain_number(dur)} quarters."
    if a.get("score") is not None and a.get("threshold") is not None:
        s += f" Score {fmt_score(a['score'])} against a limit of {fmt_threshold(a['threshold'])}."
    return s + " This may be a break, a revision or a data issue and needs review."


def _t_peer(a: dict, rv: _RV, nm: _Names) -> str:
    u = nm.unit(a.get("series", ""), rv.rv)
    change, peer_median, dev = rv.num("change"), rv.num("peer_median"), rv.num("deviation")
    peers = rv.opt("peer_values") or {}
    n = len(peers) if isinstance(peers, dict) and peers else len(a.get("comparison_group") or [])
    who = f"{n} peer countries" if n else "peer countries"
    if change is not None and peer_median is not None:
        s = (f"In {a.get('period')}, {_who(a, nm)} changed by {_signed(change)}{u}, while the median "
             f"of {who} changed by {_signed(peer_median)}{u}.")
    else:
        s = f"In {a.get('period')}, {_who(a, nm)} moved differently from {who}."
    window = rv.opt("window_used")
    if a.get("score") is not None and a.get("threshold") is not None:
        gap = f"The gap of {_signed(dev)}" if dev is not None else "The gap"
        usual = (f" against the usual gaps of the last {plain_number(window)} quarters"
                 if window is not None else "")
        s += (f" {gap} scores {fmt_score(a['score'])}{usual}, above the alert limit of "
              f"{fmt_threshold(a['threshold'])}.")
    return s + " This may be a country-specific data issue or a genuine local movement and needs review."


def _t_stale(a: dict, rv: _RV, nm: _Names) -> str:
    periods = rv.opt("repeated_periods") or [a.get("period")]
    v = rv.num("repeated_value")
    value = f" {plain_number(v)}" if v is not None else ""
    s = f"{_who(a, nm)} shows the same value{value}"
    if a.get("score") is not None:
        s += f" for {fmt_score(a['score'])} quarters in a row"
    s += f", from {periods[0]} to {periods[-1]}."
    if a.get("threshold") is not None:
        s += f" The alert limit is {fmt_threshold(a['threshold'])} identical quarters."
    return s + " A value that does not move may mean the series was not updated and needs review."


def _t_cross(a: dict, rv: _RV, nm: _Names) -> str:
    other = rv.opt("other_series_id") or "the ratio series"
    cp, cc = rv.num("credit_prev"), rv.num("credit_curr")
    rp, rc = rv.num("ratio_prev"), rv.num("ratio_curr")
    chg = rv.num("implied_gdp_change_pct")
    s = f"For {nm.country(a.get('country', ''))} in {a.get('period')},"
    if None not in (cp, cc, rp, rc):
        s += (f" {a.get('series_id')} moved from {_n(cp)} to {_n(cc)} and {other} from {_n(rp)} to "
              f"{_n(rc)}.")
    else:
        s += f" {a.get('series_id')} and {other} moved in different ways."
    if chg is not None:
        s += f" Together they imply that GDP changed by {_signed(chg)}% in one quarter."
    if a.get("score") is not None and a.get("threshold") is not None:
        s += (f" A change of {fmt_score(a['score'])}% is above the limit of "
              f"{fmt_threshold(a['threshold'])}%, so the two series may not be consistent.")
    return s + " This needs review."


def _t_evidence_gap(a: dict, rv: _RV, nm: _Names) -> str:
    missing = rv.opt("missing") or rv.opt("missing_items") or rv.need("missing") or []
    missing = missing if isinstance(missing, list) else [missing]
    shown = ", ".join(str(m) for m in missing[:3])
    more = f" and {len(missing) - 3} more" if len(missing) > 3 else ""
    return (f"The evidence pack of this run is missing {len(missing)} required item(s)"
            f"{': ' + shown + more if shown else ''}. The pack is marked incomplete until they are "
            f"provided. This needs review before the run results are relied on.")


def _t_combination(a: dict, rv: _RV, nm: _Names) -> str:
    """UNUSUAL_COMBINATION (M5 isolation forest, decision D-067): the country-quarter as a whole is
    unusual; the movement that stands out most is quoted with its usual range."""
    feats = rv.need("features")
    feats = feats if isinstance(feats, dict) else {}
    key = rv.need("standout_feature")
    f = feats.get(key) if isinstance(key, str) else None
    s = (f"In {a.get('period')}, {nm.country(a.get('country', ''))} shows an unusual combination of "
         f"quarterly movements ({len(feats) or 'several'} measures across its series and peers) "
         f"compared with its own usual quarters.")
    if isinstance(f, dict) and None not in (f.get("value"), f.get("usual_low"), f.get("usual_high")):
        u = "%" if f.get("unit_label") == "%" else " points"
        what = (f"the change in {nm.label(f.get('series', ''))} compared with the peer median"
                if f.get("kind") == "peer_deviation" else f"the change in {nm.label(f.get('series', ''))}")
        s += (f" Stands out most: {what}, {_signed(f['value'])}{u} (usually {_signed(f['usual_low'])}"
              f"{u} to {_signed(f['usual_high'])}{u}).")
    if a.get("score") is not None and a.get("threshold") is not None:
        s += (f" The combination scores {fmt_score(a['score'])}, above the alert limit of "
              f"{fmt_threshold(a['threshold'])}.")
    return s + " It may be a data issue or a genuine movement and needs review."


TEMPLATES: dict[str, Callable[[dict, _RV, _Names], str]] = {
    "UNUSUAL_COMBINATION": _t_combination,
    "MISSING_PERIOD": _t_missing_period,
    "MISSING_VALUE": _t_missing_value,
    "DUPLICATE": _t_duplicate,
    "OUT_OF_LIMITS": _t_out_of_limits,
    "POINT_SPIKE": _t_point,
    "POINT_DROP": _t_point,
    "PERSISTENT_SHIFT": _t_shift,
    "STALE_SERIES": _t_stale,
    "PEER_DIVERGENCE": _t_peer,
    "CROSS_SERIES_INCONSISTENCY": _t_cross,
    "EVIDENCE_GAP": _t_evidence_gap,
}


def _fallback(a: dict, nm: _Names) -> str:
    method = METHOD_CODES.get(a.get("method", ""), a.get("method", "a check"))
    factors = "; ".join(a.get("triggering_factors") or [])
    score = (f" Score {fmt_score(a['score'])}, limit {fmt_threshold(a['threshold'])}."
             if a.get("score") is not None and a.get("threshold") is not None else "")
    return (f"{nm.label(a.get('series', ''))} for {nm.country(a.get('country', ''))} in "
            f"{a.get('period')} was flagged by {method}.{score} {factors}. This needs review.")


def _extra_clause(rv: dict) -> str:
    """At most one short clause from the alert consolidation (decision D-027); no numbers, so the
    EX-01 number check is unaffected. Added only if the summary stays within max_words."""
    if rv.get("also_flagged"):
        return "Other checks also flagged this episode."
    if rv.get("moved_back_next_quarter"):
        return "The next quarter moved back, so this may be a one-off value."
    return ""


def _truncate_words(text: str, n: int) -> str:
    words = text.split()
    return text if len(words) <= n else " ".join(words[:n])


# --------------------------------------------------------------------------- EX-01
# A number token: optional sign, digits, optional decimals; not glued to a letter, digit or '.'
# before it (so '3' in '2023-Q3' or '50' in '13.50' is not a token), and not followed by more digits
# (a sentence-ending '3.5.' still gives 3.5). Templates never use thousands separators.
NUMBER_TOKEN_RE = re.compile(r"(?<![\w.])[+-]?\d+(?:\.\d+)?(?!\.?\d)")


def numbers_in(text: str) -> list[float]:
    """All number tokens quoted in a text, as floats (FR-EXP-05 exact number check)."""
    return [float(t) for t in NUMBER_TOKEN_RE.findall(text or "")]


def _quotes(quoted: list[float], formatted: str) -> bool:
    """True if one token equals the number exactly as the template formats it. Signs are ignored
    because templates quote a score/threshold as a magnitude (e.g. 'scores 5.43')."""
    if not formatted:
        return False
    target = abs(float(formatted))
    return any(abs(q) == target for q in quoted)


def ex01_problems(alert: dict, profile: Profile) -> list[str]:
    """FR-EXP-05: reasons why an explained alert is incomplete (empty list = complete)."""
    p: list[str] = []
    for f in MANDATORY:
        if alert.get(f) in (None, ""):
            p.append(f"missing {f}")
    if alert.get("reason_code") not in REASON_CODES:
        p.append(f"unknown reason code {alert.get('reason_code')}")
    if not alert.get("supporting_observations"):
        p.append("no supporting observations")
    if not alert.get("triggering_factors"):
        p.append("no triggering factors")
    summary = alert.get("summary") or ""
    max_words = int(profile.explanation.max_words)
    if word_count(summary) > max_words:
        p.append(f"summary has {word_count(summary)} words (maximum {max_words})")
    bad = forbidden_found(" ".join([summary, *(alert.get("triggering_factors") or [])]),
                          list(profile.explanation.forbidden_words))
    if bad:
        p.append(f"forbidden word(s) used: {', '.join(bad)}")
    if alert.get("method") not in NO_SCORE_METHODS:
        if alert.get("score") is None or alert.get("threshold") is None:
            p.append("score or threshold missing")
        else:
            quoted = numbers_in(summary)
            if not _quotes(quoted, fmt_score(alert["score"])):
                p.append(f"summary does not quote the alert score {fmt_score(alert['score'])}")
            if not _quotes(quoted, fmt_threshold(alert["threshold"])):
                p.append("summary does not quote the alert threshold "
                         f"{fmt_threshold(alert['threshold'])}")
    return p


# --------------------------------------------------------------------------- core (pure)
def _clean_range(r: Any) -> Optional[list[float]]:
    if not isinstance(r, (list, tuple)) or len(r) != 2 or any(v is None for v in r):
        return None
    try:
        lo, hi = float(r[0]), float(r[1])
    except (TypeError, ValueError):
        return None
    return [lo, hi] if lo == lo and hi == hi else None


def explain_alert(raw: dict, profile: Profile, run_id: str) -> tuple[Alert, list[str]]:
    """Build one Alert from a ranked raw alert: summary from its template, EX-01 problems."""
    nm = _Names(profile)
    a = dict(to_jsonable(raw))
    a["run_id"] = run_id
    a.setdefault("anomaly_code", REASON_TO_ANOMALY.get(a.get("reason_code", ""), ""))
    if not a.get("alert_id") and all(a.get(k) for k in ("anomaly_code", "country", "series",
                                                         "period", "method")):
        a["alert_id"] = make_alert_id(a["anomaly_code"], a["country"], a["series"], a["period"],
                                      a["method"])
    if not a.get("group_id") and all(a.get(k) for k in ("country", "series", "period")):
        a["group_id"] = make_group_id(a["country"], a["series"], a["period"])
    rv = a.get("reference_values") or {}
    if not isinstance(rv, dict):
        rv = {}
    template = TEMPLATES.get(a.get("reason_code", ""))
    acc = _RV(rv)
    template_ok = True
    try:
        summary = template(a, acc, nm) if template else _fallback(a, nm)
        template_ok = template is not None
    except Exception:  # noqa: BLE001 - never crash on unexpected detection output
        summary = _fallback(a, nm)
        template_ok = False
    max_words = int(profile.explanation.max_words)
    if template_ok:
        extra = _extra_clause(rv)
        if extra and word_count(summary) + word_count(extra) <= max_words:
            summary = f"{summary} {extra}"
    long_by = word_count(summary) - max_words
    if long_by > 0:
        summary = _truncate_words(summary, max_words)
    a["summary"] = summary
    problems = ex01_problems(a, profile)
    if long_by > 0:
        problems.insert(0, f"summary was {long_by} word(s) too long and was shortened")
    if template_ok and acc.missing:
        problems.insert(0, "reference value(s) missing, not quoted in the summary: "
                           + ", ".join(acc.missing))
    if not template_ok:
        problems.insert(0, "template could not be filled from the detection results")
    obs = a.get("supporting_observations") or []
    alert = Alert(
        alert_id=a.get("alert_id") or "",
        group_id=a.get("group_id") or "",
        run_id=run_id,
        series_id=a.get("series_id") or "",
        country=a.get("country") or "",
        series=a.get("series") or "",
        period=a.get("period") or "",
        observed_value=a.get("observed_value"),
        method=a.get("method") or "",
        method_version=a.get("method_version") or "",
        control_id=a.get("control_id") or "",
        anomaly_code=a.get("anomaly_code") or "",
        reason_code=a.get("reason_code") or "",
        score=a.get("score"),
        threshold=a.get("threshold"),
        severity=a.get("severity") if a.get("severity") in ("High", "Medium", "Low") else "High",
        rank=a.get("rank"),
        expected_range=_clean_range(a.get("expected_range")),
        comparison_group=a.get("comparison_group") or None,
        reference_values=rv or None,
        supporting_observations=[
            {"series_id": o.get("series_id", a.get("series_id")), "period": o.get("period"),
             "value": o.get("value")} for o in obs if isinstance(o, dict)
        ],
        triggering_factors=[str(f) for f in (a.get("triggering_factors") or [])],
        summary=summary,
        explanation_status="INCOMPLETE" if problems else "COMPLETE",
        review_status="New",
    )
    return alert, problems


def _sort_key(a: Alert) -> tuple:
    try:
        pidx = period_to_index(a.period)
    except ValueError:
        pidx = -1
    return (a.rank if a.rank is not None else 10**9, a.group_id, pidx, a.method, a.alert_id)


def explain_all(raw_alerts: list[dict], profile: Profile, run_id: str) -> tuple[list[Alert], dict]:
    """Pure part of stage 4: (alerts sorted by rank, EX-01 result dict)."""
    alerts: list[Alert] = []
    incomplete: list[dict] = []
    for raw in raw_alerts:
        alert, problems = explain_alert(raw, profile, run_id)
        alerts.append(alert)
        if problems:
            incomplete.append({"alert_id": alert.alert_id, "problems": problems})
    alerts.sort(key=_sort_key)
    n = len(alerts)
    ex01 = {
        "control_id": "EX-01",
        "result": "FAIL" if incomplete else "PASS",
        "alerts_checked": n,
        "complete": n - len(incomplete),
        "incomplete": len(incomplete),
        "incomplete_alerts": sorted(incomplete, key=lambda x: x["alert_id"]),
        "max_words": int(profile.explanation.max_words),
        "forbidden_words": list(profile.explanation.forbidden_words),
        "detail": (f"All {n} alert(s) have every mandatory field and a summary that quotes their "
                   f"score and threshold." if not incomplete else
                   f"{len(incomplete)} of {n} alert(s) have an incomplete explanation."),
    }
    return alerts, ex01


def _counts(alerts: list[Alert]) -> dict:
    def tally(key: Callable[[Alert], str], init: tuple = ()) -> dict:
        out = {k: 0 for k in init}
        for a in alerts:
            out[key(a)] = out.get(key(a), 0) + 1
        return dict(sorted(out.items()))

    return {
        "total": len(alerts),
        "by_severity": tally(lambda a: a.severity, ("High", "Medium", "Low")),
        "by_method": tally(lambda a: a.method),
        "by_reason": tally(lambda a: a.reason_code),
        "by_anomaly": tally(lambda a: a.anomaly_code),
        "explanation_incomplete": sum(1 for a in alerts if a.explanation_status == "INCOMPLETE"),
    }


def alerts_csv_text(alerts: list[Alert]) -> str:
    """stage4_alerts.csv content (one row per alert, lists/dicts as JSON text)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    for a in alerts:
        d = a.model_dump(mode="json")
        er = d.get("expected_range") or [None, None]
        row = {
            **d,
            "expected_low": er[0],
            "expected_high": er[1],
            "comparison_group": ";".join(d.get("comparison_group") or []),
            "triggering_factors": " | ".join(d.get("triggering_factors") or []),
            "supporting_observations": json.dumps(d.get("supporting_observations"),
                                                  ensure_ascii=False, sort_keys=True),
            "reference_values": json.dumps(d.get("reference_values"), ensure_ascii=False,
                                           sort_keys=True),
        }
        w.writerow(["" if row.get(c) is None else row.get(c) for c in CSV_COLUMNS])
    return buf.getvalue()


def stage_explain(ctx: RunContext, alerts: list[dict], groups: list[dict]) -> list[Alert]:
    """Stage 4: explain every ranked raw alert, run EX-01, write stage4_alerts.json and .csv."""
    explained, ex01 = explain_all(alerts, ctx.profile, ctx.run_id)
    try:
        ex01["name"] = ctx.catalogue.control("EX-01").name
    except KeyError:
        ex01["name"] = "EX-01"
    group_models = [AlertGroup.model_validate(to_jsonable(g)) for g in (groups or [])]
    group_models.sort(key=lambda g: (g.rank, g.group_id))
    if ex01["incomplete"]:
        ctx.warn("explain", f"EX-01: {ex01['detail']}",
                 alert_ids=[x["alert_id"] for x in ex01["incomplete_alerts"]])
    ctx.write_json(STAGE_FILE, {
        "run_id": ctx.run_id,
        "stage": "explain",
        "alerts": explained,
        "groups": group_models,
        "ex01": ex01,
        "counts": _counts(explained),
    })
    ctx.write_text(CSV_FILE, alerts_csv_text(explained))
    return explained


__all__ = ["stage_explain", "explain_all", "explain_alert", "ex01_problems", "numbers_in", "fmt_score",
           "fmt_threshold", "word_count", "forbidden_found", "TEMPLATES", "STAGE_FILE", "CSV_FILE"]
