"""M3 – Change-point detection for persistent level shifts (control DT-01, FR-DET-04).

Steps for each series (settings from ``profile.detection.changepoint``):
1. Quarterly changes (log-change x 100 for CREDIT, difference otherwise) are standardised with the
   whole-series median and 1.4826 x MAD.
2. PELT (ruptures, cost ``model``, ``min_size``, ``penalty``) finds the quarters where the behaviour
   of the changes moves (candidate change points).
3. Each candidate is refined within +/- (min_size - 1) quarters to the split with the largest shift.
   The average level of the ``compare_quarters`` quarters from the change ("after") is compared with
   the level expected without a break: the average of the ``compare_quarters`` quarters before,
   moved forward by the series' usual quarterly change around that date (median of the changes inside
   the two windows, leaving out the change at the split itself). This keeps a steady upward or
   downward trend from looking like a shift.
   Size of the shift:
   - series that are always positive (CREDIT, RATIO): relative shift = |after - expected| / expected
     (for CREDIT computed on log levels, so it is a % of the level), must be >= ``min_relative_shift``;
   - series that cross zero (GAP, a gap around a trend): a percentage of a level close to zero is
     meaningless, so the shift is compared with the series' own usual 4-quarter level moves:
     standardised shift = |shift - median move| / (1.4826 x MAD of all moves), must be >=
     ``robust_z.threshold`` (the same "unusual" limit as M2).
4. The new level must hold: counting from the change quarter, each quarter must stay beyond the
   expected path plus half the shift (HOLD_FRACTION, technical design section 7); duration = number
   of consecutive quarters that hold, must be >= ``min_duration_quarters``. Alert AN04 PERSISTENT_SHIFT.
5. When a shifted level moves back (an opposite change point at the end of the holding period), the
   move back is recorded in the first alert instead of being a second alert.

Score for ranking: relative shift / min_relative_shift x robust_z.threshold (positive series) or the
standardised shift (zero-crossing series); threshold = robust_z.threshold in both cases, so
score >= threshold exactly when the shift passes its limit.
"""
from __future__ import annotations

import math

import numpy as np

from aegis.detection.base import (
    DetectionMethod, SeriesData, make_raw_alert, robust_center_spread, skip, supporting_window,
)
from aegis.models import REASON_PERSISTENT_SHIFT

# Part of the M3 v1.0 method definition (technical design section 7): a quarter "holds" the new level
# when it is beyond the expected level plus half of the measured shift. A new profile version may
# override it with detection.changepoint.hold_fraction.
HOLD_FRACTION = 0.5

MODE_RELATIVE = "relative"
MODE_STANDARDISED = "standardised"


class ChangePoint(DetectionMethod):
    def __init__(self, profile, catalogue=None):
        cfg = profile.detection.changepoint
        self.hold_fraction = float(getattr(cfg, "hold_fraction", None) or HOLD_FRACTION)
        rz = profile.detection.robust_z
        super().__init__(
            profile=profile, catalogue=catalogue, name="Change-point (PELT) with level comparison",
            code="M3", control_id=cfg.control_id, version=str(cfg.version),
            parameters={
                "algorithm": cfg.algorithm, "model": cfg.model, "penalty": cfg.penalty,
                "min_size": cfg.min_size, "compare_quarters": cfg.compare_quarters,
                "min_relative_shift": cfg.min_relative_shift,
                "min_duration_quarters": cfg.min_duration_quarters, "severity": cfg.severity,
                "hold_fraction": self.hold_fraction,
                "score_scale_threshold": rz.threshold,
                "standardisation": "quarterly changes minus series median, divided by 1.4826 x MAD",
                "expected_level": ("average of the previous quarters moved forward by the median "
                                   "quarterly change inside both windows (change at the split left out)"),
                "zero_crossing_series": ("shift compared with the series' usual 4-quarter level moves "
                                         "(robust z >= robust_z.threshold) instead of a relative shift"),
            },
            history_window=(
                f"Whole series {profile.periods.first} to {profile.periods.last} for the change points; "
                f"levels compared over {cfg.compare_quarters} quarters before and after each change "
                f"point; usual trend from the changes inside those windows"
            ),
        )
        self.cfg = cfg
        self.scale_thr = float(rz.threshold)

    # ------------------------------------------------------------------ helpers
    def _breakpoints(self, z: np.ndarray) -> list[int]:
        import ruptures as rpt  # local import: only M3 needs it

        algo = rpt.Pelt(model=str(self.cfg.model), min_size=int(self.cfg.min_size), jump=1)
        bks = algo.fit(z.reshape(-1, 1)).predict(pen=float(self.cfg.penalty))
        return [int(b) for b in bks if 0 < int(b) < len(z)]

    @staticmethod
    def _y(sd: SeriesData) -> np.ndarray:
        """Working scale: 100 x ln(level) for log-change series (so a trend is a straight line and
        differences are %), the level itself otherwise."""
        if sd.change_kind == "log_pct":
            with np.errstate(divide="ignore", invalid="ignore"):
                return np.where(sd.values > 0, 100.0 * np.log(sd.values), np.nan)
        return sd.values.astype(float)

    @staticmethod
    def _to_level(sd: SeriesData, y: float) -> float:
        return math.exp(y / 100.0) if sd.change_kind == "log_pct" else y

    def _typical_change(self, sd: SeriesData, p: int, fallback: float) -> float:
        """Usual quarterly change around the split: median of the changes inside the two comparison
        windows, leaving out the change into quarter p (the possible step itself). Falls back to the
        whole-series median change when fewer than min_size changes are available."""
        q = int(self.cfg.compare_quarters)
        idx = list(range(p - q + 1, p)) + list(range(p + 1, p + q))
        vals = [sd.changes[j] for j in idx if 0 <= j < len(sd.changes) and not np.isnan(sd.changes[j])]
        if len(vals) >= int(self.cfg.min_size):
            return float(np.median(vals))
        return fallback

    def _measure(self, sd: SeriesData, y: np.ndarray, p: int, fallback: float):
        """Before/after averages and the shift versus the expected level at split quarter p."""
        q = int(self.cfg.compare_quarters)
        need = int(self.cfg.min_size)
        if p - q < 0 or p + q > len(y):
            return None
        bi = [j for j in range(p - q, p) if not np.isnan(y[j])]
        ai = [j for j in range(p, p + q) if not np.isnan(y[j])]
        if len(bi) < need or len(ai) < need:
            return None
        trend = self._typical_change(sd, p, fallback)
        yb, ya = float(np.mean(y[bi])), float(np.mean(y[ai]))
        tb, ta = float(np.mean(bi)), float(np.mean(ai))  # centres of the two windows (quarter index)
        expected = yb + trend * (ta - tb)
        return {"p": p, "bi": bi, "ai": ai, "trend": trend, "yb": yb, "ya": ya, "tb": tb,
                "expected": expected, "shift_y": ya - expected,
                "before": float(np.mean(sd.values[bi])), "after": float(np.mean(sd.values[ai]))}

    def _duration(self, y: np.ndarray, c: dict) -> int:
        """Consecutive quarters from p that stay beyond the expected path + hold_fraction x shift."""
        s = c["shift_y"]
        d = 0
        for j in range(c["p"], len(y)):
            if np.isnan(y[j]):  # an absent quarter neither breaks nor counts
                continue
            path = c["yb"] + c["trend"] * (j - c["tb"])
            if (y[j] - path - self.hold_fraction * s) * np.sign(s) >= 0:
                d += 1
            else:
                break
        return d

    def _candidate(self, sd, y, p, mode, moves, fallback):
        c = self._measure(sd, y, p, fallback)
        if c is None or c["shift_y"] == 0:
            return None
        c["dir"] = float(np.sign(c["shift_y"]))
        c["rel"] = c["z"] = None
        if mode == MODE_RELATIVE:
            if sd.change_kind == "log_pct":
                c["rel"] = abs(math.exp(c["shift_y"] / 100.0) - 1.0)
            else:
                if c["expected"] <= 0:
                    return None
                c["rel"] = abs(c["shift_y"]) / c["expected"]
            c["size"] = c["rel"]
        else:
            med, spread = moves
            c["z"] = abs(c["shift_y"] - med) / spread
            c["size"] = c["z"]
        return c

    def _passes(self, c: dict, mode: str) -> bool:
        if c["duration"] < int(self.cfg.min_duration_quarters):
            return False
        if mode == MODE_RELATIVE:
            return c["rel"] >= float(self.cfg.min_relative_shift)
        return c["z"] >= self.scale_thr

    # ------------------------------------------------------------------ main
    def _detect(self, panel: dict[str, SeriesData]):
        if self.cfg.algorithm != "pelt":
            return [], [skip(self.code, sid, (
                f"algorithm '{self.cfg.algorithm}' is not available in {self.version}; use 'pelt'"))
                for sid in sorted(panel)]
        return super()._detect(panel)

    def _detect_series(self, sd: SeriesData):
        alerts: list[dict] = []
        sid = sd.series_id
        q = int(self.cfg.compare_quarters)
        ms = int(self.cfg.min_size)
        min_points = 2 * q + ms
        valid = np.where(~np.isnan(sd.changes))[0]
        if valid.size < min_points:
            return [], [skip(self.code, sid, (
                f"only {valid.size} quarterly changes; at least {min_points} are needed "
                "(2 x compare_quarters + min_size)"))]
        med, spread, _ = robust_center_spread(sd.changes[valid].tolist())
        if not spread:
            return [], [skip(self.code, sid, "all quarterly changes are identical; nothing to standardise")]
        y = self._y(sd)

        present = sd.values[~np.isnan(sd.values)]
        mode = MODE_RELATIVE if bool(np.all(present > 0)) else MODE_STANDARDISED
        moves = (None, None)
        if mode == MODE_STANDARDISED:
            all_moves = [m["shift_y"] for p in range(len(y))
                         if (m := self._measure(sd, y, p, med)) is not None]
            m_med, m_spread, _ = robust_center_spread(all_moves)
            if not m_spread:
                return [], [skip(self.code, sid, "level moves cannot be measured (no spread)")]
            moves = (m_med, m_spread)

        z = (sd.changes[valid] - med) / spread
        try:
            bks = self._breakpoints(z)
        except Exception as exc:  # FR-DET-09 solver failure
            return [], [skip(self.code, sid, f"PELT solver failed: {type(exc).__name__}: {exc}")]

        # candidate change quarters (grid index of the first quarter of the new level), refined
        cands: dict[int, dict] = {}
        for b in bks:
            p0 = int(valid[b])
            best = None
            for p in range(p0 - (ms - 1), p0 + ms):
                c = self._candidate(sd, y, p, mode, moves, med)
                if c is not None and (best is None or c["size"] > best["size"] + 1e-12):
                    best = c
            if best is not None:
                best["pelt_quarter"] = sd.periods[p0]
                cands.setdefault(best["p"], best)
        passing = []
        for p in sorted(cands):
            c = cands[p]
            c["duration"] = self._duration(y, c)
            if self._passes(c, mode):
                passing.append(c)
        # merge "move back" change points into the shift they end; same-direction candidates closer
        # than compare_quarters describe one move: keep the larger one
        kept: list[dict] = []
        for c in passing:
            prev = kept[-1] if kept else None
            if prev is not None and c["dir"] == -prev["dir"]:
                mb = prev.get("moved_back")
                if mb is None and abs(c["p"] - (prev["p"] + prev["duration"])) < q:
                    prev["moved_back"] = c
                    continue
                if mb is not None and abs(c["p"] - mb["p"]) < q:
                    if c["size"] > mb["size"]:  # same move back seen twice: keep the larger
                        prev["moved_back"] = c
                    continue
            if prev is not None and c["dir"] == prev["dir"] and c["p"] - prev["p"] < q:
                if c["size"] > prev["size"]:
                    kept[-1] = c
                continue
            kept.append(c)
        for c in kept:
            alerts.append(self._alert(sd, c, mode, moves))
        return alerts, []

    def _alert(self, sd: SeriesData, c: dict, mode: str, moves: tuple) -> dict:
        p = c["p"]
        dec = sd.decimals
        q = int(self.cfg.compare_quarters)
        min_rel = float(self.cfg.min_relative_shift)
        expected_level = self._to_level(sd, c["expected"])
        ch_unit = "%" if sd.change_kind == "log_pct" else " pp"
        lvl_unit = " pp" if sd.change_kind == "diff" else ""
        factors = [
            f"Average level {c['after']:.{dec}f} from {sd.periods[p]} vs {c['before']:.{dec}f} over the "
            f"previous {q} quarters; about {expected_level:.{dec}f} was expected from the usual trend "
            f"({c['trend']:+.2f}{ch_unit} per quarter)",
        ]
        if mode == MODE_RELATIVE:
            score = c["rel"] / min_rel * self.scale_thr
            signed = c["dir"] * c["rel"]
            factors.append(f"Shift of {signed:+.1%} versus the expected level is at or above the "
                           f"minimum of {min_rel:.0%}")
        else:
            score = c["z"]
            signed = None
            factors.append(
                f"Shift of {c['shift_y']:+.2f}{lvl_unit} is {c['z']:.1f} times the usual spread of "
                f"{q}-quarter level moves ({moves[1]:.2f}{lvl_unit}), at or above the alert limit of "
                f"{self.scale_thr:g}")
        factors.append(f"The new level held for {c['duration']} quarters "
                       f"(minimum {int(self.cfg.min_duration_quarters)})")
        ref = {
            "change_period": sd.periods[p], "before_mean": c["before"], "after_mean": c["after"],
            "expected_after_mean": expected_level, "typical_change": c["trend"],
            "shift": (c["after"] - expected_level), "relative_shift": c["rel"],
            "signed_relative_shift": signed, "shift_measure": mode, "standardised_shift": c["z"],
            "direction": int(c["dir"]),
            "typical_level_move": moves[0], "level_move_spread": moves[1],
            "before_periods": [sd.periods[j] for j in c["bi"]],
            "after_periods": [sd.periods[j] for j in c["ai"]],
            "duration_quarters": c["duration"], "pelt_quarter": c.get("pelt_quarter"),
            "min_relative_shift": min_rel, "min_duration_quarters": int(self.cfg.min_duration_quarters),
            "change_kind": sd.change_kind,
        }
        mb = c.get("moved_back")
        if mb is not None:
            ref["moved_back"] = {"period": sd.periods[mb["p"]], "before_mean": mb["before"],
                                 "after_mean": mb["after"], "relative_shift": mb["rel"],
                                 "standardised_shift": mb["z"]}
            factors.append(f"The level moved back from {sd.periods[mb['p']]} "
                           f"(average {mb['after']:.{dec}f}), so the shift was temporary")
        support = supporting_window(sd, p, self.history_quarters, max(self.next_quarters, q - 1))
        return make_raw_alert(
            sd=sd, period=sd.periods[p], observed_value=sd.value_at(p), method=self.code,
            method_version=self.version, control_id=self.control_id,
            reason_code=REASON_PERSISTENT_SHIFT, score=score, threshold=self.scale_thr,
            severity=self.cfg.severity, expected_range=None, comparison_group=None,
            reference_values=ref, supporting_observations=support, triggering_factors=factors,
        )


__all__ = ["ChangePoint", "HOLD_FRACTION"]
