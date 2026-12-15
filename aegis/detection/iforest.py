"""M5 – Isolation forest on a country's quarterly movements (optional, FR-DET-06, decision D-067).

Pure numpy (no scikit-learn: decision D-014). Method of Liu, Ting and Zhou (2008):

1. Features per country and quarter (all definitions from the profile):
   - the quarterly change of each series in ``iforest.feature_series`` (CREDIT, RATIO, GAP), computed
     exactly as the profile's ``series.<name>.change`` says (log change x 100 or difference);
   - ``peer_dev``: the change of ``iforest.peer_series`` (CREDIT) minus the median change of the other
     countries in the same quarter (as M4; a majority of the other countries must have a change).
   Each feature is standardised robustly with the country's own history:
   z = (x - median) / (1.4826 x MAD) (mean absolute deviation if the MAD is zero, as M2).
   A quarter with a missing feature is not scored and is recorded as skipped (FR-DET-09).
2. One forest of ``n_estimators`` random trees is grown on the standardised points of all countries.
   Each tree uses a random subsample of ``max_samples`` points (psi) and is cut off at depth
   ceil(log2(psi)). At each node a feature is drawn at random and a split value is drawn uniformly
   between the smallest and the largest value of that feature in the node.
3. Path length h(x) = depth of the leaf reached + c(size of the leaf), with
   c(n) = 2 H(n-1) - 2 (n-1) / n, H(i) = ln(i) + Euler's constant (the average path length of an
   unsuccessful search in a binary search tree; c(2) = 1, c(1) = 0).
   Score s(x) = 2 ^ (-mean h(x) / c(psi)), between 0 and 1. Points that are isolated in few cuts
   (an unusual combination) score close to 1; ordinary points score around 0.5 or less.
4. An alert (AN03, reason UNUSUAL_COMBINATION, control DT-01) is raised when s > ``score_threshold``
   (or, if that is not set, above the (1 - ``contamination``) quantile of the scores). The alert sits
   on the series whose feature stands out most (largest |z|; peer_dev belongs to ``peer_series``).

Randomness only through ``numpy.random.default_rng(iforest.random_seed)`` with a fixed order of
draws, so the same input and profile give bit-for-bit identical scores (FR-DET-10).
M5 is extra evidence: an unusual combination of movements for a person to look at, never a
confirmed error.
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

from aegis.detection.base import (
    DetectionMethod, SeriesData, fmt_signed, make_raw_alert, obs, robust_center_spread, skip,
    supporting_window, unit_label,
)
from aegis.detection.robust_z import change_to_value
from aegis.models import REASON_UNUSUAL_COMBINATION

# Euler–Mascheroni constant: a mathematical constant of the c(n) formula (not a tunable setting).
EULER_GAMMA = 0.5772156649015329
PEER_FEATURE = "peer_dev"


def c_factor(n: int) -> float:
    """Average path length of an unsuccessful search in a binary search tree of n points."""
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2.0 * (math.log(n - 1) + EULER_GAMMA) - 2.0 * (n - 1) / n


# --------------------------------------------------------------------------- the forest (pure numpy)
class _Tree:
    """One isolation tree stored as flat arrays (feature, split, left, right, size, depth)."""

    def __init__(self, X: np.ndarray, rng: np.random.Generator, max_depth: int):
        self.feature: list[int] = []
        self.split: list[float] = []
        self.left: list[int] = []
        self.right: list[int] = []
        self.size: list[int] = []
        self._grow(X, rng, max_depth)

    def _new(self, size: int) -> int:
        self.feature.append(-1)
        self.split.append(0.0)
        self.left.append(-1)
        self.right.append(-1)
        self.size.append(int(size))
        return len(self.size) - 1

    def _grow(self, X: np.ndarray, rng: np.random.Generator, max_depth: int) -> None:
        root = self._new(X.shape[0])
        stack = [(root, np.arange(X.shape[0]), 0)]
        while stack:  # depth-first, left before right: fixed order of random draws
            node, idx, depth = stack.pop()
            if depth >= max_depth or idx.size <= 1:
                continue
            sub = X[idx]
            lo, hi = sub.min(axis=0), sub.max(axis=0)
            usable = np.flatnonzero(hi > lo)
            if usable.size == 0:  # all points identical: leaf
                continue
            q = int(usable[rng.integers(0, usable.size)])
            p = float(rng.uniform(lo[q], hi[q]))
            go_left = sub[:, q] < p
            li, ri = idx[go_left], idx[~go_left]
            if li.size == 0 or ri.size == 0:  # split value equal to the minimum (measure zero)
                continue
            ln, rn = self._new(li.size), self._new(ri.size)
            self.feature[node], self.split[node] = q, p
            self.left[node], self.right[node] = ln, rn
            stack.append((rn, ri, depth + 1))
            stack.append((ln, li, depth + 1))

    def path_length(self, x: np.ndarray) -> float:
        node, depth = 0, 0
        while self.feature[node] >= 0:
            node = self.left[node] if x[self.feature[node]] < self.split[node] else self.right[node]
            depth += 1
        return depth + c_factor(self.size[node])


def isolation_scores(X: np.ndarray, n_estimators: int, max_samples: int, seed: int) -> tuple[np.ndarray, dict]:
    """Isolation forest scores s(x) = 2^(-E[h(x)] / c(psi)) for every row of X (trained on X)."""
    n = X.shape[0]
    psi = int(min(max_samples, n))
    max_depth = int(math.ceil(math.log2(psi))) if psi > 1 else 0
    rng = np.random.default_rng(seed)
    total = np.zeros(n)
    for _ in range(int(n_estimators)):
        rows = np.sort(rng.choice(n, size=psi, replace=False))
        tree = _Tree(X[rows], rng, max_depth)
        total += np.array([tree.path_length(X[i]) for i in range(n)])
    mean_h = total / float(n_estimators)
    cpsi = c_factor(psi)
    scores = np.power(2.0, -mean_h / cpsi) if cpsi > 0 else np.full(n, 0.5)
    return scores, {"subsample_used": psi, "max_depth": max_depth, "c_psi": cpsi, "mean_path": mean_h}


# --------------------------------------------------------------------------- the method
class IForest(DetectionMethod):
    def __init__(self, profile, catalogue=None):
        cfg = profile.detection.iforest
        feats = [str(s) for s in cfg.feature_series]
        super().__init__(
            profile=profile, catalogue=catalogue, name="Isolation forest (unusual combination of movements)",
            code="M5", control_id=str(cfg.control_id), version=str(cfg.version),
            parameters={
                "n_estimators": cfg.n_estimators, "max_samples": cfg.max_samples,
                "max_depth": "ceil(log2(subsample size))",
                "score_threshold": cfg.score_threshold, "contamination": cfg.contamination,
                "threshold_rule": ("score > score_threshold" if cfg.score_threshold is not None
                                   else "score above the (1 - contamination) quantile of all scores"),
                "random_seed": cfg.random_seed, "severity": cfg.severity, "min_history": cfg.min_history,
                "feature_series": feats, "peer_series": cfg.peer_series,
                "features": [f"change_{s.lower()}" for s in feats] + ([PEER_FEATURE] if cfg.peer_series else []),
                "change": {s: profile.series[s].change for s in feats if s in profile.series},
                "standardisation": "per country and feature: (x - median) / (1.4826 x MAD) of the "
                                   "country's whole history (mean absolute deviation if MAD = 0)",
                "usual_range_spreads": cfg.usual_range_spreads,
                "score": "2^(-mean path length / c(subsample size)), Liu et al. 2008, pure numpy",
                "countries": list(profile.countries),
            },
            history_window=(
                f"Whole history of each country's features ({profile.periods.first} to "
                f"{profile.periods.last}) for the standardisation; one forest on all country-quarters "
                f"with complete features (at least {cfg.min_history} per country)"
            ),
        )
        self.cfg = cfg
        self.seed = int(cfg.random_seed)
        self.feature_series = feats

    # -- features
    def _feature_names(self) -> list[str]:
        names = [f"change_{s.lower()}" for s in self.feature_series]
        if self.cfg.peer_series:
            names.append(PEER_FEATURE)
        return names

    def _peer_dev(self, panel: dict[str, SeriesData], countries: list[str]) -> tuple[dict, dict]:
        """Per country: array of change(peer_series) - median change of the other countries, and the
        per-quarter peer median and peer changes (as M4)."""
        ps = str(self.cfg.peer_series)
        group = {c: panel.get(f"{c}.{ps}") for c in countries}
        group = {c: sd for c, sd in group.items() if sd is not None and sd.series == ps}
        if len(group) < 3:
            return {}, {}
        n = len(next(iter(group.values())).periods)
        need = (len(group) - 1) // 2 + 1
        dev, meta = {}, {}
        for c, sd in group.items():
            d = np.full(n, np.nan)
            m = {}
            for i in range(n):
                if np.isnan(sd.changes[i]):
                    continue
                others = {c2: float(g.changes[i]) for c2, g in sorted(group.items())
                          if c2 != c and not np.isnan(g.changes[i])}
                if len(others) < need:
                    continue
                pm = float(np.median(list(others.values())))
                d[i] = float(sd.changes[i]) - pm
                m[i] = {"peer_median": pm, "peer_values": others}
            dev[c], meta[c] = d, m
        return dev, meta

    def _detect(self, panel: dict[str, SeriesData]):
        alerts, skipped = [], []
        countries = [c for c in self.profile.countries
                     if any(sd.country == c for sd in panel.values())]
        names = self._feature_names()
        missing_series = [s for s in self.feature_series if s not in self.profile.series]
        if missing_series:
            return [], [skip(self.code, "ALL", "feature series not defined in the profile: "
                                               + ", ".join(missing_series))]
        peer_dev, peer_meta = ({}, {})
        if self.cfg.peer_series:
            peer_dev, peer_meta = self._peer_dev(panel, countries)
            if not peer_dev:
                return [], [skip(self.code, "ALL", (
                    f"fewer than 3 countries have {self.cfg.peer_series}; the peer feature cannot be "
                    "computed"))]
        if not countries:
            return [], [skip(self.code, "ALL", "no country of the profile in the data")]
        n_q = len(next(iter(panel.values())).periods)

        rows, zrows, meta_rows = [], [], []  # raw features, standardised features, (country, i, stats)
        for c in countries:
            sds = [panel.get(f"{c}.{s}") for s in self.feature_series]
            if any(sd is None for sd in sds):
                absent = [s for s, sd in zip(self.feature_series, sds) if sd is None]
                skipped.append(skip(self.code, f"{c}.ALL", f"country not scored: series {', '.join(absent)} "
                                                           "absent from the clean data"))
                continue
            cols = [sd.changes for sd in sds]
            if self.cfg.peer_series:
                cols.append(peer_dev.get(c, np.full(n_q, np.nan)))
            F = np.column_stack(cols)  # quarters x features
            complete = ~np.isnan(F).any(axis=1)
            # quarters with a missing feature (inside the country's data range) -> skipped
            present = np.flatnonzero(~np.isnan(np.column_stack([sd.values for sd in sds])).all(axis=1))
            first = int(present.min()) if present.size else n_q
            last = int(present.max()) if present.size else -1
            for i in range(first, last + 1):
                if not complete[i]:
                    miss = [names[k] for k in range(len(names)) if np.isnan(F[i, k])]
                    why = ("no previous quarter, so no change" if i == first else
                           "a value is absent in this or the previous quarter, or too few peers")
                    skipped.append(skip(self.code, f"{c}.ALL",
                                        f"quarter not scored, feature(s) missing ({why}): "
                                        + ", ".join(miss)) | {"period": sds[0].periods[i]})
            idx = np.flatnonzero(complete)
            if idx.size < int(self.cfg.min_history):
                skipped.append(skip(self.code, f"{c}.ALL", (
                    f"country not scored: only {idx.size} quarters with all features; at least "
                    f"{int(self.cfg.min_history)} are needed (min_history)")))
                continue
            stats = []
            for k in range(F.shape[1]):
                med, spread, how = robust_center_spread(F[idx, k].tolist())
                stats.append({"median": med, "spread": spread, "how": how})
            flat = [names[k] for k, s in enumerate(stats) if not s["spread"]]
            if flat:
                skipped.append(skip(self.code, f"{c}.ALL", (
                    "country not scored: no spread can be measured for " + ", ".join(flat))))
                continue
            for i in idx:
                x = F[i]
                z = np.array([(x[k] - stats[k]["median"]) / stats[k]["spread"] for k in range(len(x))])
                rows.append(x)
                zrows.append(z)
                meta_rows.append((c, int(i), stats))
        if len(zrows) < int(self.cfg.min_history):
            skipped.append(skip(self.code, "ALL", (
                f"only {len(zrows)} country-quarters with all features; at least "
                f"{int(self.cfg.min_history)} are needed")))
            return [], skipped

        Z = np.vstack(zrows)
        scores, info = isolation_scores(Z, int(self.cfg.n_estimators), int(self.cfg.max_samples), self.seed)
        if self.cfg.score_threshold is not None:
            thr = float(self.cfg.score_threshold)
        else:
            thr = float(np.quantile(scores, 1.0 - float(self.cfg.contamination)))
        self.last_fit = {"n_points": int(Z.shape[0]), "threshold": thr, **{k: v for k, v in info.items()
                                                                        if k != "mean_path"}}
        for r in range(Z.shape[0]):
            if scores[r] > thr:
                c, i, stats = meta_rows[r]
                alerts.append(self._alert(panel, c, i, rows[r], zrows[r], stats, float(scores[r]), thr,
                                          float(info["mean_path"][r]), info, int(Z.shape[0]),
                                          peer_meta.get(c, {}).get(i)))
        return alerts, skipped

    # -- alert
    def _alert(self, panel, c: str, i: int, x: np.ndarray, z: np.ndarray, stats: list[dict], score: float,
               thr: float, mean_path: float, info: dict, n_points: int, pmeta: Optional[dict]) -> dict:
        names = self._feature_names()
        k_out = int(np.argmax(np.abs(z)))  # first feature wins a tie (fixed order)
        standout = names[k_out]
        series_of = list(self.feature_series) + ([str(self.cfg.peer_series)] if self.cfg.peer_series else [])
        sd = panel[f"{c}.{series_of[k_out]}"]
        k_spreads = float(self.cfg.usual_range_spreads)
        feats, factors, plain = {}, [], {}
        for k, nm in enumerate(names):
            s_name = series_of[k]
            u = unit_label(self.profile.series[s_name].change)
            lo = stats[k]["median"] - k_spreads * stats[k]["spread"]
            hi = stats[k]["median"] + k_spreads * stats[k]["spread"]
            feats[nm] = {
                "series_id": f"{c}.{s_name}", "series": s_name, "label": self.profile.series[s_name].label,
                "kind": "peer_deviation" if nm == PEER_FEATURE else "change",
                "value": float(x[k]), "median": stats[k]["median"], "spread": stats[k]["spread"],
                "spread_method": stats[k]["how"], "z": float(z[k]), "usual_low": lo, "usual_high": hi,
                "outside_usual_range": bool(x[k] < lo or x[k] > hi), "unit_label": u.strip(),
            }
            what = (f"{s_name} change vs peer median" if nm == PEER_FEATURE else f"{s_name} change")
            plain[nm] = what
            factors.append(f"{what}: {fmt_signed(float(x[k]), u)} (usual range {fmt_signed(lo, u)} to "
                           f"{fmt_signed(hi, u)}, {float(z[k]):+.1f} spreads)")
        n_out = sum(1 for f in feats.values() if f["outside_usual_range"])
        factors.insert(0, f"Unusual combination score {score:.2f} is above the alert limit of {thr:g} "
                          f"({int(self.cfg.n_estimators)} random trees)")
        factors.insert(1, f"Stands out most: {plain[standout]} ({float(z[k_out]):+.1f} spreads from its usual value); "
                          f"{n_out} of {len(names)} movements outside their usual range")
        u_sd = unit_label(sd.change_kind)
        prev = sd.value_at(i - 1)
        own = stats[self.feature_series.index(sd.series)] if sd.series in self.feature_series else stats[k_out]
        er = None
        if prev is not None:
            er = (change_to_value(prev, own["median"] - k_spreads * own["spread"], sd.change_kind),
                  change_to_value(prev, own["median"] + k_spreads * own["spread"], sd.change_kind))
        ref = {
            "features": feats, "standout_feature": standout, "standout_series_id": sd.series_id,
            "standout_z": float(z[k_out]), "n_outside_usual_range": n_out,
            "usual_range_spreads": k_spreads, "mean_path_length": mean_path,
            "c_subsample": info["c_psi"], "subsample_used": info["subsample_used"],
            "max_depth": info["max_depth"], "n_estimators": int(self.cfg.n_estimators),
            "n_points": n_points, "random_seed": self.seed,
            "threshold_rule": ("score_threshold" if self.cfg.score_threshold is not None else "contamination"),
            "change": float(sd.changes[i]), "change_kind": sd.change_kind, "unit_label": u_sd.strip(),
            "previous_value": prev, "previous_period": sd.periods[i - 1] if i > 0 else None,
        }
        comparison = None
        if pmeta is not None:
            ref["peer_median"] = pmeta["peer_median"]
            ref["peer_values"] = pmeta["peer_values"]
            comparison = [f"{c2}.{self.cfg.peer_series}" for c2 in pmeta["peer_values"]]
        support = supporting_window(sd, i, self.history_quarters, self.next_quarters)
        seen = {(o["series_id"], o["period"]) for o in support}
        extra_ids = [f"{c}.{s}" for s in series_of] + (comparison or [])
        for sid in extra_ids:
            g = panel.get(sid)
            if g is None:
                continue
            for j in (i - 1, i):
                if 0 <= j < len(g.periods) and (sid, g.periods[j]) not in seen:
                    support.append(obs(sid, g.periods[j], g.value_at(j)))
                    seen.add((sid, g.periods[j]))
        return make_raw_alert(
            sd=sd, period=sd.periods[i], observed_value=sd.value_at(i), method=self.code,
            method_version=self.version, control_id=self.control_id,
            reason_code=REASON_UNUSUAL_COMBINATION, score=score, threshold=thr,
            severity=str(self.cfg.severity), expected_range=er, comparison_group=comparison,
            reference_values=ref, supporting_observations=support, triggering_factors=factors,
        )


__all__ = ["IForest", "isolation_scores", "c_factor"]
