"""AEGIS stage 3 Detect (owner: detection-scientist).

``run_detection(clean_df, profile, catalogue) -> dict`` runs the enabled methods on the clean data
from stage 2 and returns (docs/INTERFACES.md section 3):
    {"alerts": [raw alert dicts], "skipped": [{method, series_id, reason}],
     "model_evidence": [{method, name, version, parameters, history_window, seed}],
     "methods_run": ["M1", "M2", "M3", "M4"]}
Pure function: no file I/O, no randomness (M5, when enabled, uses the seed from the profile), so the
same input and profile give identical alerts and scores (FR-DET-10).

Methods: M1 rules (DT-02 stale, DT-03 cross-series), M2 robust z (DT-01), M3 change-point (DT-01),
M4 peer divergence (DT-04), then follow-on alerts of an episode are folded into the episode
alert (``consolidate``), optional M5 isolation forest (only when ``detection.iforest.enabled``;
scikit-learn is imported only then, decision D-014).
Ranking/grouping: ``aegis.detection.ranking.rank_and_group``.

Every alert is a possible issue that needs review, never a confirmed error.
"""
from __future__ import annotations

from aegis.detection.base import build_panel, skip
from aegis.detection.changepoint import ChangePoint
from aegis.detection.consolidate import consolidate
from aegis.detection.peers import Peers
from aegis.detection.ranking import rank_and_group
from aegis.detection.robust_z import RobustZ
from aegis.detection.rules import Rules

METHOD_CLASSES = (Rules, RobustZ, ChangePoint, Peers)


def build_methods(profile, catalogue=None) -> list:
    """Instantiate the enabled methods in a fixed order (M1, M2, M3, M4[, M5])."""
    methods = [cls(profile, catalogue) for cls in METHOD_CLASSES]
    if bool(getattr(profile.detection.iforest, "enabled", False)):
        try:
            from aegis.detection.iforest import IForest  # optional, imports scikit-learn
            methods.append(IForest(profile, catalogue))
        except Exception as exc:  # pragma: no cover - M5 optional
            methods.append(_Unavailable("M5", str(profile.detection.iforest.version), exc))
    return methods


class _Unavailable:
    """Placeholder for an enabled method that cannot be loaded (logged as skipped, FR-DET-09)."""

    def __init__(self, code, version, exc):
        self.code, self.version, self.exc = code, version, exc

    def detect(self, clean_df, panel=None):
        return [], [skip(self.code, "ALL", f"method could not be loaded: {type(self.exc).__name__}: {self.exc}")]

    def model_evidence(self):
        return {"method": self.code, "name": "unavailable", "version": self.version, "parameters": {},
                "history_window": "not applicable", "seed": "not applicable"}


def run_detection(clean_df, profile, catalogue=None) -> dict:
    """Run every enabled detection method on the clean data (stage 3). Never raises for a method or
    series problem: those become ``skipped`` entries (FR-DET-09)."""
    panel = build_panel(clean_df, profile)
    alerts, skipped, evidence, methods_run = [], [], [], []
    methods = build_methods(profile, catalogue)
    for m in methods:
        a, s = m.detect(clean_df, panel)
        alerts += a
        skipped += s
        evidence.append(m.model_evidence())
        methods_run.append(m.code)
    if not panel:
        skipped.append(skip("ALL", "ALL", "no usable rows in the clean data"))
    rules = next((m for m in methods if isinstance(m, Rules)), None)
    if rules is not None:  # fold follow-on alerts into their episode (temporary shift, stale run)
        alerts = consolidate(alerts, rules.credit_series, rules.ratio_series)
    alerts.sort(key=lambda a: (a["series_id"], a["period"], a["method"], a["anomaly_code"]))
    return {"alerts": alerts, "skipped": skipped, "model_evidence": evidence, "methods_run": methods_run}


__all__ = ["run_detection", "rank_and_group", "build_methods"]
