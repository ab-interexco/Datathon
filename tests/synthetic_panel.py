"""Synthetic tidy panels for detection tests (qa-tester). Built from smooth trends + seeded noise;
never derived from data/test or the sealed register."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

COUNTRIES = ["FR", "DE", "IT", "ES", "GB", "US"]
FIRST_YEAR, N_Q = 2010, 66
UNITS = {"CREDIT": ("WS_TC", "XDC_BN", 3), "RATIO": ("WS_TC", "PCT_GDP", 1), "GAP": ("WS_CREDIT_GAP", "PP_GDP", 4)}


def period(i: int) -> str:
    return f"{FIRST_YEAR + i // 4}-Q{i % 4 + 1}"


def pidx(p: str) -> int:
    return (int(p[:4]) - FIRST_YEAR) * 4 + int(p[-1]) - 1


def base_series(seed: int = 7) -> dict[str, np.ndarray]:
    """{series_id: values} for 6 countries x CREDIT/RATIO/GAP (credit and GDP smooth with noise)."""
    rng = np.random.default_rng(seed)
    out: dict[str, np.ndarray] = {}
    for k, c in enumerate(COUNTRIES):
        t = np.arange(N_Q)
        credit = 1000.0 * (k + 1) * np.exp(np.cumsum(0.012 + 0.002 * k / 5 + rng.normal(0, 0.003, N_Q)))
        gdp = 900.0 * (k + 1) * np.exp(np.cumsum(0.006 + rng.normal(0, 0.002, N_Q)))
        out[f"{c}.CREDIT"] = credit
        out[f"{c}.GDP"] = gdp  # helper, not written
        out[f"{c}.GAP"] = 6.0 * np.sin(2 * math.pi * t / 28.0 + k) + rng.normal(0, 0.4, N_Q)
    return out


def to_frame(series: dict[str, np.ndarray], ratio_from_credit: bool = True,
             ratio_overrides: dict[str, np.ndarray] | None = None) -> pd.DataFrame:
    rows = []
    for c in COUNTRIES:
        credit = series[f"{c}.CREDIT"]
        ratio = credit / series[f"{c}.GDP"] * 100.0
        if ratio_overrides and f"{c}.RATIO" in ratio_overrides:
            ratio = ratio_overrides[f"{c}.RATIO"]
        vals = {"CREDIT": credit, "RATIO": ratio, "GAP": series[f"{c}.GAP"]}
        for s, v in vals.items():
            ds, unit, dec = UNITS[s]
            for i in range(N_Q):
                x = v[i]
                rows.append({"series_id": f"{c}.{s}", "country": c, "series": s, "source_dataset": ds,
                             "unit": unit, "period": period(i),
                             "value": float("nan") if x is None or np.isnan(x) else round(float(x), dec)})
    df = pd.DataFrame(rows).sort_values(["series_id", "period"]).reset_index(drop=True)
    return df
