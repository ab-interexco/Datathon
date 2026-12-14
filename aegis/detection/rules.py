"""M1 – Predefined rule checks (FR-DET-01, FR-DET-02).

DT-02 Stale series (AN05 STALE_SERIES): a run of ``min_identical`` or more consecutive quarters with the
same value (compared after rounding to the series' published decimals). One alert per run, placed on
the first quarter that repeats the previous value; all periods of the run are listed.

DT-03 Cross-series consistency (AN07 CROSS_SERIES_INCONSISTENCY): for each country and quarter,
implied GDP = CREDIT / RATIO x 100. If its quarter-on-quarter change (%) is larger than
``max_implied_gdp_change_pct`` in absolute value, credit and ratio do not move together. The alert is
attached to the country's CREDIT series (decision D-015) and names the RATIO series in
``reference_values.other_series_id``. A one-off jump followed by a move back the next quarter is
reported once (on the first quarter) when the two-quarter change is within the limit.

Settings from ``profile.detection.rules``. The two series used by DT-03 default to CREDIT and RATIO and
can be changed with ``rules.cross_series.credit_series`` / ``ratio_series`` in a new profile version.
"""
from __future__ import annotations

import numpy as np

from aegis.detection.base import (
    DetectionMethod, SeriesData, catalogue_version, fnum, make_raw_alert, obs, skip,
    supporting_window,
)
from aegis.models import REASON_CROSS_SERIES, REASON_STALE_SERIES

DEFAULT_CREDIT_SERIES = "CREDIT"
DEFAULT_RATIO_SERIES = "RATIO"


class Rules(DetectionMethod):
    def __init__(self, profile, catalogue=None):
        st, cs = profile.detection.rules.stale, profile.detection.rules.cross_series
        self.credit_series = str(getattr(cs, "credit_series", None) or DEFAULT_CREDIT_SERIES)
        self.ratio_series = str(getattr(cs, "ratio_series", None) or DEFAULT_RATIO_SERIES)
        self.v_stale = f"{st.control_id} v{catalogue_version(catalogue, st.control_id)}"
        self.v_cross = f"{cs.control_id} v{catalogue_version(catalogue, cs.control_id)}"
        super().__init__(
            profile=profile, catalogue=catalogue, name="Rule checks (stale series, cross-series)",
            code="M1", control_id=f"{st.control_id}, {cs.control_id}",
            version=f"M1_RULES ({self.v_stale}; {self.v_cross})",
            parameters={
                "stale": {"control_id": st.control_id, "min_identical": st.min_identical,
                          "severity": st.severity, "comparison": "equal after rounding to series decimals",
                          "decimals": {n: s.decimals for n, s in sorted(profile.series.items())}},
                "cross_series": {"control_id": cs.control_id,
                                 "max_implied_gdp_change_pct": cs.max_implied_gdp_change_pct,
                                 "severity": cs.severity, "credit_series": self.credit_series,
                                 "ratio_series": self.ratio_series,
                                 "formula": "implied GDP = credit / ratio x 100; change % quarter on quarter"},
            },
            history_window="Not applicable (rules look only at consecutive quarters)",
        )
        self.st, self.cs = st, cs

    def _detect(self, panel: dict[str, SeriesData]):
        a1, s1 = self._stale(panel)
        a2, s2 = self._cross(panel)
        return a1 + a2, s1 + s2

    # ------------------------------------------------------------------ DT-02
    def _stale(self, panel):
        alerts, skipped = [], []
        k = int(self.st.min_identical)
        for sid in sorted(panel):
            sd = panel[sid]
            vals = np.round(sd.values, sd.decimals)
            n = len(vals)
            i = 0
            while i < n:
                if np.isnan(vals[i]):
                    i += 1
                    continue
                j = i
                while j + 1 < n and not np.isnan(vals[j + 1]) and vals[j + 1] == vals[i]:
                    j += 1
                length = j - i + 1
                if length >= k:
                    try:
                        alerts.append(self._stale_alert(sd, i, j, float(vals[i])))
                    except Exception as exc:  # FR-DET-09: never crash the run
                        skipped.append(skip(self.code, sid, (
                            f"{self.st.control_id} {sd.periods[i]}: could not build the alert "
                            f"({type(exc).__name__}: {exc})")))
                i = j + 1
        return alerts, skipped

    def _stale_alert(self, sd: SeriesData, i: int, j: int, value: float) -> dict:
        k = int(self.st.min_identical)
        a = i + 1  # first quarter that repeats the previous value
        periods = sd.periods[i:j + 1]
        length = j - i + 1
        dec = sd.decimals
        factors = [
            f"The value {value:.{dec}f} appears in {length} consecutive quarters ({periods[0]} to {periods[-1]})",
            f"Run length {length} reaches the limit of {k} identical values",
        ]
        ref = {"run_length": length, "repeated_periods": periods, "repeated_value": value,
               "min_identical": k, "first_period": periods[0], "first_repeated_period": sd.periods[a],
               "last_period": periods[-1], "decimals_compared": dec}
        support = supporting_window(sd, a, self.history_quarters, max(self.next_quarters, j + 1 - a))
        return make_raw_alert(
            sd=sd, period=sd.periods[a], observed_value=sd.value_at(a), method=self.code,
            method_version=self.v_stale, control_id=self.st.control_id,
            reason_code=REASON_STALE_SERIES, score=length, threshold=k, severity=self.st.severity,
            expected_range=None, comparison_group=None, reference_values=ref,
            supporting_observations=support, triggering_factors=factors,
        )

    # ------------------------------------------------------------------ DT-03
    def _cross(self, panel):
        alerts, skipped = [], []
        lim = float(self.cs.max_implied_gdp_change_pct)
        countries = sorted({sd.country for sd in panel.values()})
        for cty in countries:
            cid, rid = f"{cty}.{self.credit_series}", f"{cty}.{self.ratio_series}"
            cr, ra = panel.get(cid), panel.get(rid)
            if cr is None or ra is None:
                present = cid if cr is not None else rid if ra is not None else None
                if present:
                    missing = rid if cr is not None else cid
                    skipped.append(skip(self.code, present, (
                        f"{self.cs.control_id}: {missing} is not in the data, implied GDP cannot be computed")))
                continue
            with np.errstate(divide="ignore", invalid="ignore"):
                gdp = np.where(ra.values > 0, cr.values / ra.values * 100.0, np.nan)
            chg = np.full(gdp.shape, np.nan)
            with np.errstate(divide="ignore", invalid="ignore"):
                ok = (gdp[:-1] > 0) & (cr.values[:-1] > 0) & ~np.isnan(gdp[1:])
                chg[1:] = np.where(ok, 100.0 * (gdp[1:] / np.where(ok, gdp[:-1], 1.0) - 1.0), np.nan)
            hits = [i for i in range(len(chg)) if not np.isnan(chg[i]) and abs(chg[i]) > lim]
            merged: dict[int, int] = {}
            kept: list[int] = []
            for i in hits:
                if kept and kept[-1] == i - 1 and (i - 1) not in merged.values() \
                        and np.sign(chg[i]) == -np.sign(chg[i - 1]) and not np.isnan(gdp[i - 2] if i >= 2 else np.nan):
                    two_q = 100.0 * (gdp[i] / gdp[i - 2] - 1.0)
                    if abs(two_q) <= lim:
                        merged[i] = i - 1
                        continue
                kept.append(i)
            back = {k: m for m, k in merged.items()}
            for i in kept:
                try:
                    alerts.append(self._cross_alert(cr, ra, gdp, chg, i, lim, back.get(i)))
                except Exception as exc:  # FR-DET-09: never crash the run
                    skipped.append(skip(self.code, cid, (
                        f"{self.cs.control_id} {cr.periods[i]}: could not build the alert "
                        f"({type(exc).__name__}: {exc})")))
        return alerts, skipped

    def _cross_alert(self, cr: SeriesData, ra: SeriesData, gdp, chg, i: int, lim: float,
                     back_i: int | None) -> dict:
        cty = cr.country
        gid = f"{cty}.IMPLIED_GDP"
        c_prev, c_curr = cr.value_at(i - 1), cr.value_at(i)
        r_prev, r_curr = ra.value_at(i - 1), ra.value_at(i)
        g_prev, g_curr = fnum(gdp[i - 1]), fnum(gdp[i])
        change = float(chg[i])
        credit_pct = 100.0 * (c_curr / c_prev - 1.0) if c_prev else None
        ratio_pct = 100.0 * (r_curr / r_prev - 1.0) if r_prev else None
        # credit values consistent with the reported ratio and a GDP move within the limit
        lo = r_curr / 100.0 * g_prev * (1.0 - lim / 100.0)
        hi = r_curr / 100.0 * g_prev * (1.0 + lim / 100.0)
        factors = [
            f"Implied GDP (credit / ratio x 100) changed by {change:+.2f}% in one quarter, "
            f"above the limit of {lim:g}%",
            f"{cr.series_id} changed by {credit_pct:+.2f}% while {ra.series_id} changed by {ratio_pct:+.2f}%",
        ]
        ref = {
            "credit_prev": c_prev, "credit_curr": c_curr, "ratio_prev": r_prev, "ratio_curr": r_curr,
            "implied_gdp_prev": g_prev, "implied_gdp_curr": g_curr, "implied_gdp_change_pct": change,
            "other_series_id": ra.series_id, "credit_change_pct": credit_pct,
            "ratio_change_pct": ratio_pct, "previous_period": cr.periods[i - 1],
            "max_implied_gdp_change_pct": lim,
        }
        if back_i is not None:
            ref["moved_back_next_quarter"] = {"period": cr.periods[back_i],
                                              "implied_gdp_change_pct": float(chg[back_i])}
            factors.append(f"Implied GDP moved back in {cr.periods[back_i]} ({float(chg[back_i]):+.2f}%), "
                           "so this looks like a one-off value in one of the two series")
        support = supporting_window(cr, i, self.history_quarters, self.next_quarters)
        for j in range(i - 1, i + self.next_quarters + 1):
            if 0 <= j < len(cr.periods):
                support.append(obs(ra.series_id, ra.periods[j], ra.value_at(j)))
        for j in range(i - 1, i + self.next_quarters + 1):
            if 0 <= j < len(cr.periods):
                support.append(obs(gid, cr.periods[j], gdp[j]))
        return make_raw_alert(
            sd=cr, period=cr.periods[i], observed_value=c_curr, method=self.code,
            method_version=self.v_cross, control_id=self.cs.control_id,
            reason_code=REASON_CROSS_SERIES, score=abs(change), threshold=lim,
            severity=self.cs.severity, expected_range=(lo, hi),
            comparison_group=[cr.series_id, ra.series_id], reference_values=ref,
            supporting_observations=support, triggering_factors=factors,
        )


__all__ = ["Rules"]
