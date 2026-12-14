"""Stage 2 - Data quality: controls DQ-01..DQ-05, M0 alerts and the cleaned dataset.

SRS: FR-DQ-01 (DQ-01 completeness: AN01 MISSING_PERIOD when the row is absent, AN01 MISSING_VALUE when
the row is present but empty; High if the latest required period is concerned, else Medium),
FR-DQ-02 (DQ-02 uniqueness: AN02 DUPLICATE, High, keep the first row), FR-DQ-03 (DQ-03 validity:
value within the profile limits; breach -> AN03 OUT_OF_LIMITS, High, value excluded - decision D-012),
FR-DQ-04 (DQ-04 timeliness), FR-DQ-05 (DQ-05 reconciliation rows_in = rows_excluded + rows_passed),
FR-DQ-06 (stage2_quality.json + stage2_clean.csv; stop only if excluded share >
``quality.stop_if_excluded_pct_above``), FR-EXP-04 (supporting observations), FR-EVD-12.

Alerts are possible issues for a person to review, never confirmed errors. Every alert is a raw alert
dict with all keys of docs/INTERFACES.md section 2 (method ``M0``).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import pandas as pd

from aegis.config import period_to_index
from aegis.context import RunContext
from aegis.models import (
    REASON_DUPLICATE,
    REASON_MISSING_PERIOD,
    REASON_MISSING_VALUE,
    REASON_OUT_OF_LIMITS,
    REASON_TO_ANOMALY,
    CheckResult,
)

STAGE_FILE = "stage2_quality.json"
CLEAN_FILE = "stage2_clean.csv"
METHOD = "M0"
COLUMNS = ["series_id", "country", "series", "source_dataset", "unit", "period", "value"]

EXCLUDE_DUPLICATE = "duplicate"
EXCLUDE_EMPTY = "empty_value"
EXCLUDE_LIMITS = "out_of_limits"
EXCLUDE_SCOPE = "out_of_scope"


@dataclass
class QualityOutput:
    """Result of stage 2. ``clean_df`` is what detection receives (columns of SRS 7.1, value float)."""

    clean_df: pd.DataFrame
    checks: list[CheckResult]
    alerts: list[dict]
    counts: dict
    ok: bool = True
    failure_reason: str = ""
    series_summary: list[dict] = field(default_factory=list)


def _num(v: Any) -> Optional[float]:
    """float or None (NaN -> None) for JSON-safe output."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else f


def plain_number(v: float) -> str:
    """Number as people write it: 0.000001 (not 1e-06), 150 (not 150.0), -9.166."""
    if float(v).is_integer():
        return str(int(v))
    return f"{float(v):.10f}".rstrip("0").rstrip(".")


def _fmt(v: Optional[float]) -> str:
    return "empty" if v is None else plain_number(v)


class _Ctx:
    """Helpers shared by the checks: names, control versions, supporting observations."""

    def __init__(self, ctx: RunContext, available: dict[str, list[tuple[int, str, float]]]):
        self.ctx = ctx
        self.profile = ctx.profile
        self.available = available  # series_id -> sorted [(period index, period, value)]
        self.n_prev = int(ctx.profile.explanation.history_quarters_shown)
        self.n_next = int(ctx.profile.explanation.next_quarters_shown)

    def control_name(self, cid: str) -> str:
        try:
            return self.ctx.catalogue.control(cid).name
        except KeyError:
            return cid

    def method_version(self, cid: str) -> str:
        try:
            return f"{cid} v{self.ctx.catalogue.control(cid).version}"
        except KeyError:
            return f"{cid} v?"

    def support(self, series_id: str, period: str, own: Optional[list[dict]] = None) -> list[dict]:
        """FR-EXP-04: the ``history_quarters_shown`` previous and ``next_quarters_shown`` next
        available quarters of the series, plus the alert's own observation(s). Never empty."""
        idx = period_to_index(period)
        pts = self.available.get(series_id, [])
        prev = [p for p in pts if p[0] < idx][-self.n_prev:] if self.n_prev else []
        nxt = [p for p in pts if p[0] > idx][: self.n_next] if self.n_next else []
        out = [{"series_id": series_id, "period": p[1], "value": p[2]} for p in prev]
        out += own if own else [{"series_id": series_id, "period": period, "value": None}]
        out += [{"series_id": series_id, "period": p[1], "value": p[2]} for p in nxt]
        return out

    def alert(self, *, control_id: str, reason: str, severity: str, series_id: str, country: str,
              series: str, period: str, observed: Optional[float], reference_values: dict,
              factors: list[str], own: Optional[list[dict]] = None,
              expected_range: Optional[list[float]] = None) -> dict:
        """A raw alert dict with all keys of INTERFACES section 2."""
        return {
            "series_id": series_id,
            "country": country,
            "series": series,
            "period": period,
            "observed_value": observed,
            "method": METHOD,
            "method_version": self.method_version(control_id),
            "control_id": control_id,
            "anomaly_code": REASON_TO_ANOMALY[reason],
            "reason_code": reason,
            "score": None,
            "threshold": None,
            "severity": severity,
            "expected_range": expected_range,
            "comparison_group": None,
            "reference_values": reference_values,
            "supporting_observations": self.support(series_id, period, own),
            "triggering_factors": factors,
        }


def _expected_series(ctx: RunContext) -> dict[str, tuple[str, str]]:
    """series_id -> (country, series) for every country x series of the profile."""
    return {f"{c}.{s}": (c, s) for c in ctx.profile.countries for s in ctx.profile.series}


def stage_quality(ctx: RunContext, df: pd.DataFrame) -> QualityOutput:
    """Run DQ-01..DQ-05 on the loaded dataset, write stage2_quality.json and stage2_clean.csv.

    ``ok`` is False (run stops with FAILED_QUALITY) only when the share of excluded rows is above
    ``profile.quality.stop_if_excluded_pct_above`` (FR-DQ-06).
    """
    profile = ctx.profile
    expected_periods = profile.expected_periods()
    exp_idx = {p: i for i, p in enumerate(expected_periods)}
    last_period = profile.periods.last
    expected = _expected_series(ctx)
    rows_in = int(len(df))

    work = df[COLUMNS].copy().reset_index(drop=True)
    work["row_no"] = range(1, len(work) + 1)  # data row number in the file (1 = first data row)
    excluded: dict[int, str] = {}  # _row -> reason (first reason wins)

    # ---- scope: series and periods described by the profile
    scope_rows = work[~work["series_id"].isin(expected.keys()) | ~work["period"].isin(exp_idx.keys())]
    for r in scope_rows.itertuples(index=False):
        excluded.setdefault(int(r.row_no), EXCLUDE_SCOPE)
    in_scope = work[~work["row_no"].isin(scope_rows["row_no"])]

    # ---- DQ-02 uniqueness (keep first)
    key = ["series_id", "period"]
    dup_mask = in_scope.duplicated(key, keep=False)
    dup_rows = in_scope[dup_mask]
    first = in_scope.drop_duplicates(key, keep="first")
    for r in in_scope[in_scope.duplicated(key, keep="first")].itertuples(index=False):
        excluded.setdefault(int(r.row_no), EXCLUDE_DUPLICATE)

    # available values of each series (deduplicated, non-empty) for supporting observations
    available: dict[str, list[tuple[int, str, float]]] = {}
    for r in first.dropna(subset=["value"]).itertuples(index=False):
        available.setdefault(r.series_id, []).append((period_to_index(r.period), r.period, float(r.value)))
    for v in available.values():
        v.sort()
    h = _Ctx(ctx, available)

    dq01_alerts: list[dict] = []
    dq02_alerts: list[dict] = []
    dq03_alerts: list[dict] = []

    for (sid, period), grp in dup_rows.groupby(key, sort=True):
        grp = grp.sort_values("row_no")
        vals = [_num(v) for v in grp["value"]]
        same = len({_fmt(v) for v in vals}) == 1
        rows_list = [{"row": int(r.row_no), "series_id": sid, "period": period, "value": _num(r.value)}
                     for r in grp.itertuples(index=False)]
        country, series = str(grp["country"].iloc[0]), str(grp["series"].iloc[0])
        dq02_alerts.append(h.alert(
            control_id="DQ-02", reason=REASON_DUPLICATE, severity="High", series_id=sid,
            country=country, series=series, period=period, observed=vals[0],
            reference_values={"duplicate_count": len(grp), "duplicate_rows": rows_list,
                              "identical_values": same},
            factors=[f"{len(grp)} rows for {sid} in {period} where one is expected (file rows "
                     f"{', '.join(str(x['row']) for x in rows_list)})",
                     "The rows carry the same value" if same else
                     f"The rows carry different values: {', '.join(_fmt(v) for v in vals)}",
                     "The first row is kept for detection; the others are set aside"],
            own=[{"series_id": sid, "period": period, "value": v} for v in vals]))

    # ---- DQ-01 completeness (on deduplicated rows)
    present: dict[str, dict[str, Optional[float]]] = {}
    for r in first.itertuples(index=False):
        present.setdefault(r.series_id, {})[r.period] = _num(r.value)
    series_summary: list[dict] = []
    for sid in sorted(expected):
        country, series = expected[sid]
        got = present.get(sid, {})
        missing_periods = [p for p in expected_periods if p not in got]
        empty_periods = [p for p in expected_periods if p in got and got[p] is None]
        last_avail = max(got, key=period_to_index) if got else None
        series_summary.append({
            "series_id": sid, "expected_periods": len(expected_periods),
            "available_periods": len(got), "missing_periods": missing_periods,
            "empty_value_periods": empty_periods, "last_period": last_avail,
            "reaches_last_period": last_avail == last_period,
        })
        n_avail = len(got)
        for p in missing_periods:
            sev = "High" if p == last_period else "Medium"
            dq01_alerts.append(h.alert(
                control_id="DQ-01", reason=REASON_MISSING_PERIOD, severity=sev, series_id=sid,
                country=country, series=series, period=p, observed=None,
                reference_values={"expected_periods_count": len(expected_periods),
                                  "available_periods_count": n_avail,
                                  "latest_required_period": last_period},
                factors=[f"No row for {sid} in {p}: the quarter is absent from the file",
                         f"{n_avail} of {len(expected_periods)} expected quarters are present",
                         *(["This is the latest required quarter"] if p == last_period else [])]))
        for p in empty_periods:
            sev = "High" if p == last_period else "Medium"
            dq01_alerts.append(h.alert(
                control_id="DQ-01", reason=REASON_MISSING_VALUE, severity=sev, series_id=sid,
                country=country, series=series, period=p, observed=None,
                reference_values={"expected_periods_count": len(expected_periods),
                                  "available_periods_count": n_avail - len(empty_periods),
                                  "latest_required_period": last_period},
                factors=[f"The row for {sid} in {p} is present but its value is empty",
                         "The empty value is set aside from detection",
                         *(["This is the latest required quarter"] if p == last_period else [])]))
    for r in first[first["value"].isna()].itertuples(index=False):
        excluded.setdefault(int(r.row_no), EXCLUDE_EMPTY)

    # ---- DQ-03 validity (limits from the profile)
    for r in first.dropna(subset=["value"]).sort_values(["series_id", "period"]).itertuples(index=False):
        spec = profile.series.get(r.series)
        if spec is None:
            continue
        lo, hi = spec.limits.min, spec.limits.max
        v = float(r.value)
        below = lo is not None and v < lo
        above = hi is not None and v > hi
        if not (below or above):
            continue
        excluded.setdefault(int(r.row_no), EXCLUDE_LIMITS)
        side = (f"below the minimum limit {plain_number(lo)}" if below
                else f"above the maximum limit {plain_number(hi)}")
        dq03_alerts.append(h.alert(
            control_id="DQ-03", reason=REASON_OUT_OF_LIMITS, severity="High",
            series_id=r.series_id, country=r.country, series=r.series, period=r.period,
            observed=v, reference_values={"limits": {"min": lo, "max": hi}, "value": v},
            factors=[f"Value {plain_number(v)} is {side} set for {r.series} in the profile",
                     "The value is set aside from detection"],
            own=[{"series_id": r.series_id, "period": r.period, "value": v}],
            expected_range=[lo, hi] if (lo is not None and hi is not None) else None))

    # ---- counts and DQ-05 reconciliation
    rows_excluded = len(excluded)
    rows_passed = rows_in - rows_excluded
    by_reason = {k: 0 for k in (EXCLUDE_DUPLICATE, EXCLUDE_EMPTY, EXCLUDE_LIMITS, EXCLUDE_SCOPE)}
    for reason in excluded.values():
        by_reason[reason] += 1
    excluded_pct = (100.0 * rows_excluded / rows_in) if rows_in else 0.0
    stop_pct = float(profile.quality.stop_if_excluded_pct_above)
    clean = work[~work["row_no"].isin(excluded.keys())]
    clean = clean.sort_values(["series_id", "period", "row_no"], kind="mergesort")[COLUMNS]
    clean = clean.reset_index(drop=True)
    reconciled = (rows_excluded + len(clean) == rows_in) and rows_passed == len(clean)
    counts = {
        "rows_in": rows_in,
        "rows_excluded": rows_excluded,
        "rows_passed": int(len(clean)),
        "excluded_pct": round(excluded_pct, 4),
        "excluded_by_reason": by_reason,
        "stop_if_excluded_pct_above": stop_pct,
        "reconciled": reconciled,
        "alerts": {"DQ-01": len(dq01_alerts), "DQ-02": len(dq02_alerts), "DQ-03": len(dq03_alerts)},
        "series_expected": len(expected),
        "series_found": int(work["series_id"].nunique()),
        "expected_periods_per_series": len(expected_periods),
    }

    # ---- check results
    checks: list[CheckResult] = []
    n_missing = sum(1 for a in dq01_alerts if a["reason_code"] == REASON_MISSING_PERIOD)
    n_empty = len(dq01_alerts) - n_missing
    high01 = any(a["severity"] == "High" for a in dq01_alerts)
    scope_note = (f" {by_reason[EXCLUDE_SCOPE]} row(s) outside the countries, series or periods of "
                  f"the profile were set aside." if by_reason[EXCLUDE_SCOPE] else "")
    checks.append(CheckResult(
        control_id="DQ-01", name=h.control_name("DQ-01"),
        result=("FAIL" if high01 else "WARN") if dq01_alerts else ("WARN" if scope_note else "PASS"),
        detail=(f"{len(expected)} series x {len(expected_periods)} quarters expected: "
                f"{n_missing} missing quarter(s) (row absent), {n_empty} empty value(s) (row "
                f"present).{scope_note}"),
        affected=[{"series_id": a["series_id"], "period": a["period"], "reason_code": a["reason_code"],
                   "severity": a["severity"]} for a in dq01_alerts]
                 + [{"row": int(r.row_no), "series_id": r.series_id, "period": r.period,
                     "reason_code": "OUT_OF_SCOPE"} for r in scope_rows.itertuples(index=False)]))
    checks.append(CheckResult(
        control_id="DQ-02", name=h.control_name("DQ-02"),
        result="FAIL" if dq02_alerts else "PASS",
        detail=(f"{len(dq02_alerts)} series-quarter(s) with more than one row; "
                f"{by_reason[EXCLUDE_DUPLICATE]} extra row(s) set aside (first row kept)."
                if dq02_alerts else "Exactly one row per series and quarter."),
        affected=[row for a in dq02_alerts for row in a["reference_values"]["duplicate_rows"]]))
    checks.append(CheckResult(
        control_id="DQ-03", name=h.control_name("DQ-03"),
        result="FAIL" if dq03_alerts else "PASS",
        detail=(f"{len(dq03_alerts)} value(s) outside the profile limits, set aside from detection."
                if dq03_alerts else "All values are within the profile limits."),
        affected=[{"series_id": a["series_id"], "period": a["period"], "value": a["observed_value"],
                   "limits": a["reference_values"]["limits"]} for a in dq03_alerts]))
    late = [s for s in series_summary if not s["reaches_last_period"]]
    checks.append(CheckResult(
        control_id="DQ-04", name=h.control_name("DQ-04"),
        result="WARN" if late else "PASS",
        detail=(f"{len(late)} series do not reach the expected last quarter {last_period}."
                if late else f"Every series reaches the expected last quarter {last_period}."),
        affected=[{"series_id": s["series_id"], "last_period": s["last_period"]} for s in late]))
    stop = excluded_pct > stop_pct
    checks.append(CheckResult(
        control_id="DQ-05", name=h.control_name("DQ-05"),
        result="FAIL" if (stop or not reconciled) else "PASS",
        detail=(f"Rows in {rows_in} = rows set aside {rows_excluded} + rows passed "
                f"{len(clean)}{'' if reconciled else ' (DOES NOT RECONCILE)'}. Set aside "
                f"{excluded_pct:.2f}% (the run stops above {stop_pct:g}%)."),
        affected=[{"rows_in": rows_in, "rows_excluded": rows_excluded,
                   "rows_passed": int(len(clean)), **{f"excluded_{k}": n for k, n in by_reason.items()}}]))

    ok = not stop and reconciled
    failure_reason = ""
    if stop:
        failure_reason = (f"{excluded_pct:.2f}% of rows were set aside, above the limit of "
                          f"{stop_pct:g}% (DQ-05).")
    elif not reconciled:
        failure_reason = "Row counts do not reconcile (DQ-05)."
    for c in checks:
        if c.result in ("WARN", "FAIL"):
            ctx.warn("quality", f"{c.control_id} {c.name}: {c.detail}", control_id=c.control_id)

    alerts = dq01_alerts + dq02_alerts + dq03_alerts
    alerts.sort(key=lambda a: (a["series_id"], period_to_index(a["period"]), a["control_id"],
                               a["reason_code"]))

    # ---- outputs (FR-DQ-06, FR-EVD-12)
    ctx.write_csv(CLEAN_FILE, clean)
    ctx.write_json(STAGE_FILE, {
        "run_id": ctx.run_id,
        "stage": "quality",
        "checks": checks,
        "counts": counts,
        "excluded_rows": [{"row": k, "reason": v} for k, v in sorted(excluded.items())],
        "series_summary": series_summary,
        "alerts": alerts,
        "clean_file": CLEAN_FILE,
        "ok": ok,
        "failure_reason": failure_reason,
    })
    return QualityOutput(clean_df=clean, checks=checks, alerts=alerts, counts=counts, ok=ok,
                         failure_reason=failure_reason, series_summary=series_summary)


__all__ = ["QualityOutput", "stage_quality", "STAGE_FILE", "CLEAN_FILE"]
