"""Shared building blocks for the detection methods (stage 3).

SRS: FR-DET-07 (version + parameters per method), FR-DET-09 (fallback, never crash),
FR-DET-10 (deterministic), FR-EXP-04 (supporting observations).

Every method is a class with ``name``, ``code`` (M1..M5), ``control_id``, ``version`` and
``parameters`` (all read from the profile) and a ``detect(clean_df, profile, catalogue)`` method that
returns ``(alerts, skipped)``:
- ``alerts``: list of raw alert dicts with all the keys of docs/INTERFACES.md section 2;
- ``skipped``: list of ``{"method", "series_id", "reason"}`` for series the method could not handle.

Nothing here reads files, uses random numbers or depends on dict/set ordering, so the same input and
profile always give the same alerts and scores.

Reminder: an alert is a possible issue that needs review, never a confirmed error.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

import numpy as np
import pandas as pd

from aegis.config import index_to_period, period_to_index
from aegis.models import REASON_TO_ANOMALY

# Scale factor that turns a median absolute deviation into a standard-deviation-like spread for
# normally distributed data (a mathematical constant, not a tunable setting).
MAD_TO_SD = 1.4826

ALERT_KEYS = (
    "series_id", "country", "series", "period", "observed_value", "method", "method_version",
    "control_id", "anomaly_code", "reason_code", "score", "threshold", "severity", "expected_range",
    "comparison_group", "reference_values", "supporting_observations", "triggering_factors",
)


# --------------------------------------------------------------------------- small helpers
def fnum(x: Any) -> Optional[float]:
    """JSON-safe float: numpy scalars -> float, NaN/inf -> None."""
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return v


def jsonable(obj: Any) -> Any:
    """Recursively convert numpy types / tuples into plain JSON-safe Python values."""
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        return fnum(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def robust_center_spread(values: Iterable[float]) -> tuple[Optional[float], Optional[float], str]:
    """Median and robust spread (1.4826 x MAD) of the values.

    If the MAD is zero (many identical changes), fall back to the mean absolute deviation around the
    median (technical design section 7). Returns (median, spread, how) with spread None when both are
    zero (the method then skips the point)."""
    arr = np.asarray([v for v in values if v is not None and not math.isnan(v)], dtype=float)
    if arr.size == 0:
        return None, None, "no data"
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med)))
    if mad > 0:
        return med, MAD_TO_SD * mad, "1.4826 x MAD"
    mean_abs = float(np.mean(np.abs(arr - med)))
    if mean_abs > 0:
        return med, mean_abs, "mean absolute deviation (MAD was zero)"
    return med, None, "all values identical"


def fmt_signed(x: float, unit: str, decimals: int = 2) -> str:
    return f"{x:+.{decimals}f}{unit}"


def unit_label(change_kind: str) -> str:
    """Unit of a quarterly change: % for log changes (CREDIT), percentage points for differences."""
    return "%" if change_kind == "log_pct" else " pp"


def severity_from(sev: str) -> str:
    return sev if sev in ("High", "Medium", "Low") else "Medium"


# --------------------------------------------------------------------------- series panel
@dataclass
class SeriesData:
    """One series (e.g. FR.CREDIT) on the profile's quarter grid.

    ``values[i]`` is the value of quarter ``periods[i]`` or NaN if absent from the clean data.
    ``changes[i]`` is the quarterly change into quarter i (NaN if quarter i or i-1 is absent)."""

    series_id: str
    country: str
    series: str
    change_kind: str
    decimals: int
    periods: list[str]
    values: np.ndarray
    changes: np.ndarray

    def index_of(self, period: str) -> Optional[int]:
        try:
            return self.periods.index(period)
        except ValueError:
            return None

    def value_at(self, i: int) -> Optional[float]:
        if 0 <= i < len(self.values):
            return fnum(self.values[i])
        return None

    def n_values(self) -> int:
        return int(np.sum(~np.isnan(self.values)))

    def n_changes(self) -> int:
        return int(np.sum(~np.isnan(self.changes)))


def compute_changes(values: np.ndarray, change_kind: str) -> np.ndarray:
    """Quarterly change: 100 x ln(x_t / x_t-1) for log_pct, x_t - x_t-1 for diff (FR-DET-03)."""
    ch = np.full(values.shape, np.nan)
    if values.size < 2:
        return ch
    prev, curr = values[:-1], values[1:]
    with np.errstate(divide="ignore", invalid="ignore"):
        if change_kind == "log_pct":
            ok = (prev > 0) & (curr > 0)
            out = np.where(ok, 100.0 * np.log(np.where(ok, curr, 1.0) / np.where(ok, prev, 1.0)), np.nan)
        else:
            out = curr - prev
    ch[1:] = out
    return ch


def period_grid(profile, clean_df: pd.DataFrame) -> list[str]:
    """Quarter grid: the profile's period range, widened if the data holds quarters outside it."""
    first = period_to_index(profile.periods.first)
    last = period_to_index(profile.periods.last)
    if clean_df is not None and len(clean_df):
        idx = [period_to_index(p) for p in clean_df["period"].astype(str).unique() if _is_period(p)]
        if idx:
            first, last = min(first, min(idx)), max(last, max(idx))
    return [index_to_period(i) for i in range(first, last + 1)]


def _is_period(p: str) -> bool:
    try:
        period_to_index(p)
        return True
    except ValueError:
        return False


def build_panel(clean_df: pd.DataFrame, profile) -> dict[str, SeriesData]:
    """Turn the clean tidy data into one SeriesData per series_id (sorted, deterministic).

    Only series whose ``series`` is defined in the profile are used. Empty values and duplicate
    (series_id, period) rows are ignored defensively (stage 2 already removes them, keeping the first)."""
    panel: dict[str, SeriesData] = {}
    if clean_df is None or len(clean_df) == 0:
        return panel
    df = clean_df.copy()
    df["period"] = df["period"].astype(str)
    df = df[df["period"].map(_is_period)]
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df[df["value"].notna()]
    df = df.drop_duplicates(subset=["series_id", "period"], keep="first")
    grid = period_grid(profile, df)
    pos = {p: i for i, p in enumerate(grid)}
    for sid in sorted(df["series_id"].astype(str).unique()):
        sub = df[df["series_id"] == sid]
        series = str(sub["series"].iloc[0])
        country = str(sub["country"].iloc[0])
        spec = profile.series.get(series)
        if spec is None:
            continue
        vals = np.full(len(grid), np.nan)
        for p, v in zip(sub["period"], sub["value"]):
            vals[pos[p]] = float(v)
        panel[sid] = SeriesData(
            series_id=sid, country=country, series=series, change_kind=spec.change,
            decimals=int(spec.decimals), periods=grid, values=vals,
            changes=compute_changes(vals, spec.change),
        )
    return panel


def supporting_window(sd: SeriesData, i: int, before: int, after: int) -> list[dict]:
    """FR-EXP-04: the ``before`` previous quarters, the quarter itself and the ``after`` next quarters
    of the series (only quarters on the grid; a quarter absent from the clean data has value None)."""
    out = []
    for j in range(i - before, i + after + 1):
        if 0 <= j < len(sd.periods):
            out.append({"series_id": sd.series_id, "period": sd.periods[j], "value": sd.value_at(j)})
    return out


def obs(series_id: str, period: str, value: Any) -> dict:
    return {"series_id": series_id, "period": period, "value": fnum(value)}


def make_raw_alert(
    *, sd: SeriesData, period: str, observed_value: Any, method: str, method_version: str,
    control_id: str, reason_code: str, score: Any, threshold: Any, severity: str,
    expected_range: Optional[tuple] = None, comparison_group: Optional[list[str]] = None,
    reference_values: Optional[dict] = None, supporting_observations: list[dict],
    triggering_factors: list[str],
) -> dict:
    """Build a raw alert dict with every key of INTERFACES section 2 (JSON-safe values)."""
    er = None
    if expected_range is not None:
        lo, hi = fnum(expected_range[0]), fnum(expected_range[1])
        if lo is not None and hi is not None:
            er = [min(lo, hi), max(lo, hi)]
    alert = {
        "series_id": sd.series_id,
        "country": sd.country,
        "series": sd.series,
        "period": period,
        "observed_value": fnum(observed_value),
        "method": method,
        "method_version": method_version,
        "control_id": control_id,
        "anomaly_code": REASON_TO_ANOMALY[reason_code],
        "reason_code": reason_code,
        "score": fnum(score),
        "threshold": fnum(threshold),
        "severity": severity_from(severity),
        "expected_range": er,
        "comparison_group": list(comparison_group) if comparison_group else None,
        "reference_values": jsonable(reference_values or {}),
        "supporting_observations": jsonable(supporting_observations),
        "triggering_factors": [str(t) for t in triggering_factors],
    }
    return alert


def skip(method: str, series_id: str, reason: str) -> dict:
    """A method_skipped record (FR-DET-09)."""
    return {"method": method, "series_id": series_id, "reason": reason}


# --------------------------------------------------------------------------- method base class
@dataclass
class DetectionMethod:
    """Base class of a detection method. Subclasses set the class attributes and implement
    ``_detect``. ``detect`` wraps it so that an unexpected failure becomes a skipped entry instead of
    crashing the run (FR-DET-09)."""

    profile: Any
    catalogue: Any = None
    name: str = ""
    code: str = ""
    control_id: str = ""
    version: str = ""
    parameters: dict = field(default_factory=dict)
    seed: Any = "not applicable"
    history_window: str = ""

    # -- display helpers
    @property
    def history_quarters(self) -> int:
        return int(self.profile.explanation.history_quarters_shown)

    @property
    def next_quarters(self) -> int:
        return int(self.profile.explanation.next_quarters_shown)

    def detect(self, clean_df: pd.DataFrame, panel: Optional[dict] = None) -> tuple[list[dict], list[dict]]:
        if panel is None:
            panel = build_panel(clean_df, self.profile)
        try:
            alerts, skipped = self._detect(panel)
        except Exception as exc:  # FR-DET-09: never crash the run
            return [], [skip(self.code, "ALL", f"{self.name} could not run: {type(exc).__name__}: {exc}")]
        return alerts, skipped

    def _detect(self, panel: dict[str, SeriesData]) -> tuple[list[dict], list[dict]]:
        """Default: run ``_detect_series`` on each series, isolating failures per series."""
        alerts, skipped = [], []
        for sid in sorted(panel):
            try:
                a, s = self._detect_series(panel[sid])
            except Exception as exc:  # FR-DET-09: one series failing never stops the others
                a, s = [], [skip(self.code, sid, f"{self.name} failed on this series: "
                                                 f"{type(exc).__name__}: {exc}")]
            alerts += a
            skipped += s
        return alerts, skipped

    def _detect_series(self, sd: SeriesData) -> tuple[list[dict], list[dict]]:  # pragma: no cover
        raise NotImplementedError

    def model_evidence(self) -> dict:
        return {
            "method": self.code,
            "name": self.name,
            "version": self.version,
            "parameters": jsonable(self.parameters),
            "history_window": self.history_window,
            "seed": self.seed,
        }


def catalogue_version(catalogue, control_id: str, default: str = "1.0") -> str:
    """Version of a control in the catalogue (used in M1 method_version, e.g. 'DT-03 v1.0')."""
    if catalogue is None:
        return default
    try:
        return str(catalogue.control(control_id).version)
    except Exception:
        return default


def reversal_merge(alerts_by_index: dict[int, dict], changes_fn, spread_fn, threshold: float,
                   center_fn=None) -> tuple[dict[int, dict], dict[int, int]]:
    """Merge a 'move back' alert into the alert of the quarter just before it.

    A single unusual value shows up twice in quarterly changes: once when it appears (quarter t) and
    once, with the opposite sign, when the series moves back (quarter t+1). When the alert at t+1 has
    the opposite direction of the alert at t and the combined two-quarter change is within the normal
    range (robust z of the two-quarter move, spread x sqrt(2), not above the method threshold), the
    t+1 alert is the same event: it is not reported separately; the kept alert records it.

    ``changes_fn(i)``: change at i; ``spread_fn(i)``: spread used at i; ``center_fn(i)``: typical change
    at i (default 0). Returns (kept alerts by index, {merged index: kept index})."""
    kept: dict[int, dict] = {}
    merged: dict[int, int] = {}
    for i in sorted(alerts_by_index):
        prev = i - 1
        if prev in kept and prev not in merged:
            c0, c1 = changes_fn(prev), changes_fn(i)
            s1 = spread_fn(i)
            m1 = center_fn(i) if center_fn else 0.0
            if (c0 is not None and c1 is not None and s1 and m1 is not None
                    and np.sign(c0 - m1) != np.sign(c1 - m1) and np.sign(c1 - m1) != 0):
                combined = abs((c0 + c1) - 2.0 * m1) / (s1 * math.sqrt(2.0))
                if combined <= threshold:
                    merged[i] = prev
                    continue
        kept[i] = alerts_by_index[i]
    return kept, merged
