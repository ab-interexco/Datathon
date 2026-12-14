"""M2 – Robust z-score on quarterly changes (control DT-01, FR-DET-03).

For every quarter, the quarterly change (log-change x 100 for CREDIT, difference for RATIO and GAP) is
compared with the previous ``window`` quarters of changes of the same series:
    spread = 1.4826 x MAD (mean absolute deviation if the MAD is zero)
    score  = |change - median| / spread
An alert (AN03, POINT_SPIKE or POINT_DROP by sign) is raised when score > threshold; severity High when
score >= high_if_score_at_least, else Medium. Expected range = previous value moved by
median +/- threshold x spread, converted back to a value.

A one-off value also produces an opposite move the next quarter; that "move back" is merged into the
first alert (see base.reversal_merge) instead of being reported twice.
All settings come from ``profile.detection.robust_z``.
"""
from __future__ import annotations

import math

import numpy as np

from aegis.detection.base import (
    DetectionMethod, SeriesData, fmt_signed, fnum, make_raw_alert, reversal_merge,
    robust_center_spread, skip, supporting_window, unit_label,
)
from aegis.models import REASON_POINT_DROP, REASON_POINT_SPIKE


def change_to_value(prev: float, change: float, change_kind: str) -> float:
    """Value implied by applying a quarterly change to the previous value."""
    if change_kind == "log_pct":
        return prev * math.exp(change / 100.0)
    return prev + change


class RobustZ(DetectionMethod):
    def __init__(self, profile, catalogue=None):
        cfg = profile.detection.robust_z
        super().__init__(
            profile=profile, catalogue=catalogue, name="Robust z-score (median and MAD)", code="M2",
            control_id=cfg.control_id, version=str(cfg.version),
            parameters={
                "window": cfg.window, "min_history": cfg.min_history, "threshold": cfg.threshold,
                "high_if_score_at_least": cfg.high_if_score_at_least,
                "change": {name: spec.change for name, spec in sorted(profile.series.items())},
                "spread": "1.4826 x MAD (mean absolute deviation if MAD = 0)",
                "one_off_merge": "move back next quarter merged into the first alert",
            },
            history_window=(
                f"Previous {cfg.window} quarterly changes of the same series (at least "
                f"{cfg.min_history}); data {profile.periods.first} to {profile.periods.last}"
            ),
        )
        self.cfg = cfg

    def score_series(self, sd: SeriesData) -> dict[int, dict]:
        """Per quarter index: change, median, spread, window_used, score (only scorable quarters)."""
        w, h = int(self.cfg.window), int(self.cfg.min_history)
        out: dict[int, dict] = {}
        ch = sd.changes
        for i in range(len(ch)):
            c = ch[i]
            if np.isnan(c):
                continue
            hist = ch[max(0, i - w):i]
            hist = hist[~np.isnan(hist)]
            if hist.size < h:
                continue
            med, spread, how = robust_center_spread(hist.tolist())
            out[i] = {"change": float(c), "median": med, "spread": spread, "how": how,
                      "window_used": int(hist.size),
                      "score": (abs(float(c) - med) / spread) if spread else None}
        return out

    def _detect_series(self, sd: SeriesData):
        alerts, skipped = [], []
        sid = sd.series_id
        thr = float(self.cfg.threshold)
        high = float(self.cfg.high_if_score_at_least)
        if sd.n_changes() < int(self.cfg.min_history) + 1:
            skipped.append(skip(self.code, sid, (
                f"only {sd.n_changes()} quarterly changes; at least {int(self.cfg.min_history) + 1} "
                "are needed (min_history + 1)")))
            return alerts, skipped
        scores = self.score_series(sd)
        for i, s in sorted(scores.items()):
            if s["spread"] is None:
                skipped.append(skip(self.code, sid, (
                    f"{sd.periods[i]}: all {s['window_used']} previous changes are identical, "
                    "so no spread can be measured")))
        hits = {i: s for i, s in scores.items() if s["score"] is not None and s["score"] > thr}
        kept, merged = reversal_merge(
            hits, changes_fn=lambda i: scores[i]["change"] if i in scores else None,
            spread_fn=lambda i: scores[i]["spread"] if i in scores else None, threshold=thr,
            center_fn=lambda i: scores[i]["median"] if i in scores else None)
        back = {k: m for m, k in merged.items()}
        for i in sorted(kept):
            back_i = back.get(i)
            back_s = scores.get(back_i) if back_i is not None else None
            alerts.append(self._alert(sd, i, kept[i], thr, high, back_s, back_i))
        return alerts, skipped

    def _alert(self, sd: SeriesData, i: int, s: dict, thr: float, high: float,
               back_s: dict | None, back_i: int | None) -> dict:
        u = unit_label(sd.change_kind)
        prev = sd.value_at(i - 1)
        change, med, spread, score = s["change"], s["median"], s["spread"], s["score"]
        lo = change_to_value(prev, med - thr * spread, sd.change_kind)
        hi = change_to_value(prev, med + thr * spread, sd.change_kind)
        reason = REASON_POINT_SPIKE if change - med > 0 else REASON_POINT_DROP
        dec = sd.decimals
        factors = [
            f"Change of {fmt_signed(change, u)} vs typical {fmt_signed(med, u)} "
            f"(typical spread {spread:.2f}{u})",
            f"Score {score:.1f} is above the alert limit of {thr:g}",
            f"Value {sd.value_at(i):.{dec}f} is outside the expected range "
            f"{min(lo, hi):.{dec}f} to {max(lo, hi):.{dec}f}",
        ]
        ref = {
            "change": change, "median": med, "spread": spread, "spread_method": s["how"],
            "window_used": s["window_used"], "change_kind": sd.change_kind, "unit_label": u.strip(),
            "previous_value": prev, "previous_period": sd.periods[i - 1],
        }
        if back_s is not None and back_i is not None:
            ref["moved_back_next_quarter"] = {
                "period": sd.periods[back_i], "change": back_s["change"], "score": back_s["score"]}
            factors.append(
                f"The next quarter ({sd.periods[back_i]}) moved back by {fmt_signed(back_s['change'], u)}, "
                "so this looks like a one-off value")
        return make_raw_alert(
            sd=sd, period=sd.periods[i], observed_value=sd.value_at(i), method=self.code,
            method_version=self.version, control_id=self.control_id, reason_code=reason,
            score=score, threshold=thr, severity="High" if score >= high else "Medium",
            expected_range=(lo, hi), comparison_group=None, reference_values=ref,
            supporting_observations=supporting_window(sd, i, self.history_quarters, self.next_quarters),
            triggering_factors=factors,
        )


__all__ = ["RobustZ", "change_to_value", "fnum"]
