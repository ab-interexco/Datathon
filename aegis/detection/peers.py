"""M4 – Peer divergence (control DT-04, FR-DET-05).

For each series type (CREDIT, RATIO, GAP) and quarter, a country's quarterly change is compared with
the median change of the other countries in the same quarter (the comparison group):
    d = change(country) - median(change of the other countries)
The usual size of d for that country is measured on its previous ``window`` quarters (at least
``min_history``): typical deviation = median of past d, spread = 1.4826 x MAD of past d.
    score = |d - typical deviation| / spread
An alert (AN06 PEER_DIVERGENCE) is raised when score > threshold. Because a common shock (for example
COVID in 2020) moves all countries together, it cancels out in d; M4 therefore flags a country that
moved unlike its peers, which M2 alone cannot tell apart from a common movement.

A peer median needs a majority of the other countries to have a change that quarter.
A one-off divergence followed by a move back the next quarter is reported once (base.reversal_merge).
All settings come from ``profile.detection.peers``.
"""
from __future__ import annotations

import numpy as np

from aegis.detection.base import (
    DetectionMethod, SeriesData, fmt_signed, make_raw_alert, obs, reversal_merge,
    robust_center_spread, skip, supporting_window, unit_label,
)
from aegis.detection.robust_z import change_to_value
from aegis.models import REASON_PEER_DIVERGENCE


class Peers(DetectionMethod):
    def __init__(self, profile, catalogue=None):
        cfg = profile.detection.peers
        super().__init__(
            profile=profile, catalogue=catalogue, name="Peer divergence (country vs peer median)",
            code="M4", control_id=cfg.control_id, version=str(cfg.version),
            parameters={
                "window": cfg.window, "min_history": cfg.min_history, "threshold": cfg.threshold,
                "severity": cfg.severity, "countries": list(profile.countries),
                "comparison_group": "the other countries of the profile, same series, same quarter",
                "spread": "1.4826 x MAD of the country's past peer deviations",
                "one_off_merge": "move back next quarter merged into the first alert",
            },
            history_window=(
                f"Previous {cfg.window} quarters of the country's deviation from the peer median (at "
                f"least {cfg.min_history}); data {profile.periods.first} to {profile.periods.last}"
            ),
        )
        self.cfg = cfg

    def deviations(self, group: list[SeriesData]) -> tuple[dict, dict]:
        """For each series in the group: array of d (NaN when no peer median) and the per-quarter peer
        medians and peer changes."""
        n = len(group[0].periods)
        changes = np.vstack([sd.changes for sd in group])  # countries x quarters
        need = (len(group) - 1) // 2 + 1  # a majority of the other countries
        dev, info = {}, {}
        for k, sd in enumerate(group):
            d = np.full(n, np.nan)
            meta = {}
            for i in range(n):
                c = changes[k, i]
                if np.isnan(c):
                    continue
                others = {g.country: changes[j, i] for j, g in enumerate(group) if j != k
                          and not np.isnan(changes[j, i])}
                if len(others) < max(need, 1):
                    continue
                pm = float(np.median(list(others.values())))
                d[i] = float(c) - pm
                meta[i] = {"peer_median": pm, "peer_values": {c2: float(v) for c2, v in sorted(others.items())}}
            dev[sd.series_id], info[sd.series_id] = d, meta
        return dev, info

    def _detect(self, panel: dict[str, SeriesData]):
        alerts, skipped = [], []
        thr = float(self.cfg.threshold)
        w, h = int(self.cfg.window), int(self.cfg.min_history)
        countries = list(self.profile.countries)
        for series in sorted(self.profile.series):
            group = [panel[sid] for sid in sorted(panel) if panel[sid].series == series
                     and panel[sid].country in countries]
            if len(group) < 3:
                for sd in group:
                    skipped.append(skip(self.code, sd.series_id, (
                        f"only {len(group)} {'country has' if len(group) == 1 else 'countries have'} {series}; at least 3 are needed for a peer median")))
                continue
            try:
                a, sk = self._detect_group(group, thr, w, h)
            except Exception as exc:  # FR-DET-09: one series type failing never stops the others
                a, sk = [], [skip(self.code, sd.series_id, f"{self.name} failed: {type(exc).__name__}: {exc}")
                             for sd in group]
            alerts += a
            skipped += sk
        return alerts, skipped

    def _detect_group(self, group: list[SeriesData], thr: float, w: int, h: int):
        alerts, skipped = [], []
        dev, info = self.deviations(group)
        for sd in group:
            d = dev[sd.series_id]
            if int(np.sum(~np.isnan(d))) < h + 1:
                skipped.append(skip(self.code, sd.series_id, (
                    f"only {int(np.sum(~np.isnan(d)))} quarters with a peer comparison; at least "
                    f"{h + 1} are needed (min_history + 1)")))
                continue
            scores: dict[int, dict] = {}
            for i in range(len(d)):
                if np.isnan(d[i]):
                    continue
                hist = d[max(0, i - w):i]
                hist = hist[~np.isnan(hist)]
                if hist.size < h:
                    continue
                center, spread, how = robust_center_spread(hist.tolist())
                if not spread:
                    skipped.append(skip(self.code, sd.series_id, (
                        f"{sd.periods[i]}: past peer deviations are all identical, no spread")))
                    continue
                scores[i] = {"d": float(d[i]), "center": center, "spread": spread, "how": how,
                             "window_used": int(hist.size), "score": abs(float(d[i]) - center) / spread}
            hits = {i: s for i, s in scores.items() if s["score"] > thr}
            kept, merged = reversal_merge(
                hits, changes_fn=lambda i: scores[i]["d"] if i in scores else None,
                spread_fn=lambda i: scores[i]["spread"] if i in scores else None, threshold=thr,
                center_fn=lambda i: scores[i]["center"] if i in scores else None)
            back = {k: m for m, k in merged.items()}
            for i in sorted(kept):
                back_i = back.get(i)
                alerts.append(self._alert(sd, group, i, kept[i], info[sd.series_id][i], thr,
                                          scores.get(back_i) if back_i is not None else None, back_i))
        return alerts, skipped

    def _alert(self, sd: SeriesData, group: list[SeriesData], i: int, s: dict, meta: dict, thr: float,
               back_s: dict | None, back_i: int | None) -> dict:
        u = unit_label(sd.change_kind)
        change = float(sd.changes[i])
        pm = meta["peer_median"]
        prev = sd.value_at(i - 1)
        lo = change_to_value(prev, pm + s["center"] - thr * s["spread"], sd.change_kind)
        hi = change_to_value(prev, pm + s["center"] + thr * s["spread"], sd.change_kind)
        peers = [g for g in group if g.series_id != sd.series_id]
        comparison = [g.series_id for g in peers]
        factors = [
            f"Change of {fmt_signed(change, u)} vs peer median {fmt_signed(pm, u)} "
            f"(difference {fmt_signed(s['d'], u)}, usual difference {fmt_signed(s['center'], u)})",
            f"Score {s['score']:.1f} is above the alert limit of {thr:g}",
            "Peers: " + ", ".join(f"{c} {v:+.2f}{u}" for c, v in meta["peer_values"].items()),
        ]
        ref = {
            "change": change, "peer_median": pm, "peer_values": meta["peer_values"],
            "deviation": s["d"], "typical_deviation": s["center"], "spread": s["spread"],
            "spread_method": s["how"], "window_used": s["window_used"], "change_kind": sd.change_kind,
            "unit_label": u.strip(), "previous_value": prev,
        }
        if back_s is not None and back_i is not None:
            ref["moved_back_next_quarter"] = {"period": sd.periods[back_i], "deviation": back_s["d"],
                                              "score": back_s["score"]}
            factors.append(f"The next quarter ({sd.periods[back_i]}) moved back in line with peers, "
                           "so this looks like a one-off divergence")
        support = supporting_window(sd, i, self.history_quarters, self.next_quarters)
        for g in peers:
            for j in (i - 1, i):
                if 0 <= j < len(g.periods):
                    support.append(obs(g.series_id, g.periods[j], g.value_at(j)))
        return make_raw_alert(
            sd=sd, period=sd.periods[i], observed_value=sd.value_at(i), method=self.code,
            method_version=self.version, control_id=self.control_id, reason_code=REASON_PEER_DIVERGENCE,
            score=s["score"], threshold=thr, severity=self.cfg.severity, expected_range=(lo, hi),
            comparison_group=comparison, reference_values=ref, supporting_observations=support,
            triggering_factors=factors,
        )


__all__ = ["Peers"]
