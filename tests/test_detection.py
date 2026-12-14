"""Stage 3 detection (FR-DET-01..05, 07..10) on SYNTHETIC panels (tests/synthetic_panel.py) plus
light checks on the real reference dataset. Never uses data/test or the sealed register."""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
import pytest

from conftest import PROJECT_ROOT
from synthetic_panel import base_series, period, to_frame

RAW_KEYS = {"series_id", "country", "series", "period", "observed_value", "method", "method_version",
            "control_id", "anomaly_code", "reason_code", "score", "threshold", "severity",
            "expected_range", "comparison_group", "reference_values", "supporting_observations",
            "triggering_factors"}

# injection positions (quarter indexes) – chosen by QA, not taken from any test data
STALE3, STALE2, CROSS, SPIKE, DROP, SHIFT, STEP = 30, 30, 40, 45, 50, 35, 55


@pytest.fixture(scope="module")
def cfg():
    from aegis.config import load_all
    return load_all()


def _injected_frame() -> pd.DataFrame:
    s = base_series()
    s["FR.GAP"][STALE3 + 1:STALE3 + 3] = s["FR.GAP"][STALE3]       # 3 identical values
    s["DE.GAP"][STALE2 + 1] = s["DE.GAP"][STALE2]                  # only 2 identical
    s["GB.CREDIT"][SHIFT:] *= 1.20                                   # sustained +20% (ratio follows)
    s["FR.CREDIT"][STEP:] *= 1.06                                    # FR diverges from peers
    s["US.GAP"][DROP] -= 12.0                                        # one-off drop
    es_ratio = s["ES.CREDIT"] / s["ES.GDP"] * 100.0
    es_ratio[SPIKE] += 15.0                                          # one-off spike on a ratio
    it_ratio = s["IT.CREDIT"] / s["IT.GDP"] * 100.0                  # ratio kept unchanged ...
    s["IT.CREDIT"] = s["IT.CREDIT"].copy()
    s["IT.CREDIT"][CROSS] *= 1.10                                    # ... while credit jumps 10%
    return to_frame(s, ratio_overrides={"ES.RATIO": es_ratio, "IT.RATIO": it_ratio})


@pytest.fixture(scope="module")
def injected(cfg):
    from aegis.detection import run_detection
    prof, cat = cfg
    return run_detection(_injected_frame(), prof, cat)


@pytest.fixture(scope="module")
def reference(cfg):
    from aegis.detection import run_detection
    prof, cat = cfg
    df = pd.read_csv(PROJECT_ROOT / "data" / "reference" / "reference_v1.csv")
    return run_detection(df, prof, cat)


def _find(res, sid=None, per=None, method=None, reason=None):
    return [a for a in res["alerts"] if (sid is None or a["series_id"] == sid)
            and (per is None or a["period"] == per) and (method is None or a["method"] == method)
            and (reason is None or a["reason_code"] == reason)]


# ------------------------------------------------------------------ FR-DET-01 stale (DT-02)

def test_FR_DET_01_stale_three_identical_values(injected) -> None:
    a = _find(injected, "FR.GAP", reason="STALE_SERIES")
    assert len(a) == 1, a
    a = a[0]
    assert a["anomaly_code"] == "AN05" and a["severity"] == "Medium" and a["method"] == "M1"
    assert a["control_id"] == "DT-02" and a["period"] == period(STALE3 + 1)
    assert a["score"] == 3 and a["threshold"] == 3
    assert a["reference_values"]["run_length"] == 3


def test_FR_DET_01_two_identical_values_no_alert(injected) -> None:
    assert not _find(injected, "DE.GAP", reason="STALE_SERIES")


def test_FR_DET_01_no_stale_alert_on_reference(reference) -> None:
    assert not _find(reference, reason="STALE_SERIES")


# ------------------------------------------------------------------ FR-DET-02 cross-series (DT-03)

def test_FR_DET_02_cross_series(injected, cfg) -> None:
    prof, _ = cfg
    a = _find(injected, "IT.CREDIT", period(CROSS), reason="CROSS_SERIES_INCONSISTENCY")
    assert len(a) == 1
    a = a[0]
    assert a["anomaly_code"] == "AN07" and a["severity"] == "High" and a["control_id"] == "DT-03"
    rv = a["reference_values"]
    assert rv["other_series_id"] == "IT.RATIO"
    assert abs(rv["implied_gdp_change_pct"]) > prof.detection.rules.cross_series.max_implied_gdp_change_pct
    assert a["threshold"] == prof.detection.rules.cross_series.max_implied_gdp_change_pct
    sids = {o["series_id"] for o in a["supporting_observations"]}
    assert {"IT.CREDIT", "IT.RATIO", "IT.IMPLIED_GDP"} <= sids
    assert not _find(injected, "IT.CREDIT", period(CROSS + 1), reason="CROSS_SERIES_INCONSISTENCY"), \
        "the move back must be merged into the first alert"


def test_FR_DET_02_no_cross_series_alert_on_reference(reference) -> None:
    assert not _find(reference, reason="CROSS_SERIES_INCONSISTENCY")


# ------------------------------------------------------------------ FR-DET-03 robust z (M2)

def test_FR_DET_03_spike_and_drop(injected, cfg) -> None:
    prof, _ = cfg
    rz = prof.detection.robust_z
    spike = _find(injected, "ES.RATIO", period(SPIKE), "M2")
    drop = _find(injected, "US.GAP", period(DROP), "M2")
    assert len(spike) == 1 and spike[0]["reason_code"] == "POINT_SPIKE"
    assert len(drop) == 1 and drop[0]["reason_code"] == "POINT_DROP"
    for a in spike + drop:
        assert a["anomaly_code"] == "AN03" and a["control_id"] == "DT-01"
        assert a["score"] > rz.threshold and a["threshold"] == rz.threshold
        lo, hi = a["expected_range"]
        assert lo < hi and not (lo <= a["observed_value"] <= hi)
        rv = a["reference_values"]
        assert {"change", "median", "spread", "window_used", "change_kind", "previous_value"} <= set(rv)
        assert rv["window_used"] <= rz.window
    assert not _find(injected, "ES.RATIO", period(SPIKE + 1), "M2"), "move back reported twice"


def test_FR_DET_03_severity_follows_score(injected, reference, cfg) -> None:
    prof, _ = cfg
    high = prof.detection.robust_z.high_if_score_at_least
    for res in (injected, reference):
        for a in _find(res, method="M2"):
            assert a["severity"] == ("High" if a["score"] >= high else "Medium"), a["series_id"]


def test_FR_DET_03_short_series_skipped_not_crash(cfg) -> None:
    from aegis.detection import run_detection

    prof, cat = cfg
    df = _injected_frame()
    short = df[(df.series_id != "DE.CREDIT") | (df.period < period(10))]  # DE.CREDIT: 10 quarters
    res = run_detection(short.reset_index(drop=True), prof, cat)
    sk = [s for s in res["skipped"] if s["method"] == "M2" and s["series_id"] == "DE.CREDIT"]
    assert sk and sk[0]["reason"], res["skipped"]
    assert not _find(res, "DE.CREDIT", method="M2")


def test_FR_DET_03_window_from_profile(cfg) -> None:
    """Changing robust_z.window in the profile changes the history used (no hard-coded window)."""
    from aegis.detection import run_detection

    prof, cat = cfg
    p2 = prof.model_copy(deep=True)
    p2.detection.robust_z.window = 14
    res = run_detection(_injected_frame(), p2, cat)
    a = _find(res, "ES.RATIO", period(SPIKE), "M2")
    assert a and a[0]["reference_values"]["window_used"] == 14
    m2 = next(m for m in res["model_evidence"] if m["method"] == "M2")
    assert m2["parameters"]["window"] == 14


# ------------------------------------------------------------------ FR-DET-04 change point (M3)

def test_FR_DET_04_persistent_shift(injected, cfg) -> None:
    prof, _ = cfg
    a = _find(injected, "GB.CREDIT", method="M3")
    assert len(a) == 1, a
    a = a[0]
    assert a["reason_code"] == "PERSISTENT_SHIFT" and a["anomaly_code"] == "AN04" and a["severity"] == "High"
    from synthetic_panel import pidx
    assert abs(pidx(a["period"]) - SHIFT) <= 1
    rv = a["reference_values"]
    assert {"change_period", "before_mean", "after_mean", "relative_shift", "duration_quarters",
            "before_periods", "after_periods"} <= set(rv)
    assert rv["after_mean"] > rv["before_mean"]
    assert rv["relative_shift"] >= prof.detection.changepoint.min_relative_shift
    assert rv["duration_quarters"] >= prof.detection.changepoint.min_duration_quarters
    assert a["score"] >= a["threshold"] == prof.detection.robust_z.threshold


def test_FR_DET_04_one_off_spike_is_not_a_shift(injected) -> None:
    assert not _find(injected, "ES.RATIO", method="M3")
    assert not _find(injected, "US.GAP", method="M3")
    assert not _find(injected, "IT.CREDIT", method="M3")


# ------------------------------------------------------------------ FR-DET-05 peers (M4)

def test_FR_DET_05_peer_divergence(injected, cfg) -> None:
    prof, _ = cfg
    a = _find(injected, "FR.CREDIT", period(STEP), "M4")
    assert len(a) == 1
    a = a[0]
    assert a["anomaly_code"] == "AN06" and a["reason_code"] == "PEER_DIVERGENCE"
    assert a["control_id"] == "DT-04" and a["severity"] == prof.detection.peers.severity
    assert sorted(a["comparison_group"]) == sorted(f"{c}.CREDIT" for c in ("DE", "IT", "ES", "GB", "US"))
    rv = a["reference_values"]
    assert "peer_median" in rv and set(rv["peer_values"]) == {"DE", "IT", "ES", "GB", "US"}
    assert a["score"] > prof.detection.peers.threshold
    obs_countries = {o["series_id"].split(".")[0] for o in a["supporting_observations"]}
    assert len(obs_countries) >= 6, "peer values must be in the supporting observations"


# ------------------------------------------------------------------ FR-DET-07 evidence and contract

def test_FR_DET_07_model_evidence_and_method_version(injected) -> None:
    for m in injected["model_evidence"]:
        for k in ("method", "name", "version", "parameters", "history_window", "seed"):
            assert k in m, f"{m.get('method')} lacks {k}"
    assert [m["method"] for m in injected["model_evidence"]] == injected["methods_run"]
    assert injected["methods_run"][:4] == ["M1", "M2", "M3", "M4"]
    for a in injected["alerts"]:
        assert a["method_version"], a


@pytest.mark.parametrize("which", ["injected", "reference"])
def test_FR_DET_raw_alert_contract(which, request) -> None:
    res = request.getfixturevalue(which)
    assert set(res) >= {"alerts", "skipped", "model_evidence", "methods_run"}
    for a in res["alerts"]:
        missing = RAW_KEYS - set(a)
        assert not missing, f"missing keys {missing}"
        assert a["supporting_observations"]
        assert all({"series_id", "period", "value"} <= set(o) for o in a["supporting_observations"])
        assert a["triggering_factors"] and all(isinstance(f, str) for f in a["triggering_factors"])
        assert a["method"] in ("M1", "M2", "M3", "M4", "M5")


def test_FR_DET_no_sklearn_import(cfg) -> None:
    import subprocess

    code = ("import sys, pandas as pd; sys.path.insert(0, r'%s');"
            "from aegis.config import load_all; from aegis.detection import run_detection;"
            "p, c = load_all(); run_detection(pd.read_csv(r'%s'), p, c);"
            "print('sklearn' in sys.modules)") % (PROJECT_ROOT, PROJECT_ROOT / "data" / "reference" / "reference_v1.csv")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "False", "scikit-learn must not be imported (D-014)"


def test_FR_DET_run_detection_is_pure(cfg) -> None:
    from aegis.detection import run_detection

    prof, cat = cfg
    df = _injected_frame()
    before = df.copy()
    run_detection(df, prof, cat)
    pd.testing.assert_frame_equal(df, before)


# ------------------------------------------------------------------ FR-DET-08 ranking

def test_FR_DET_08_ranking_without_gaps(injected, cfg) -> None:
    from aegis.detection.ranking import normalised_score, rank_and_group

    prof, _ = cfg
    alerts, groups = rank_and_group(injected["alerts"], prof)
    assert [g["rank"] for g in groups] == list(range(1, len(groups) + 1))
    w = prof.ranking.severity_weight
    keys = [(-w[g["severity"]], -g["max_norm_score"], -len(g["methods"])) for g in groups]
    assert keys == sorted(keys), "groups not ordered by severity, then score, then methods"
    by_gid = {g["group_id"]: g for g in groups}
    for a in alerts:
        g = by_gid[a["group_id"]]
        assert a["group_id"] == f"G-{a['country']}-{a['series']}-{a['period'].replace('-', '')}"
        assert a["rank"] == g["rank"] and a["alert_id"] in g["alert_ids"]
    for g in groups:
        mem = [a for a in alerts if a["group_id"] == g["group_id"]]
        assert g["max_norm_score"] == pytest.approx(max(normalised_score(a) for a in mem))
        assert g["methods"] == sorted({a["method"] for a in mem})
    # alerts of one series + period share one group
    gb = [a for a in alerts if a["series_id"] == "GB.CREDIT" and a["period"] == period(SHIFT)]
    assert len(gb) >= 2 and len({a["group_id"] for a in gb}) == 1


def test_FR_DET_08_ranking_tie_breaks(cfg) -> None:
    from aegis.detection.ranking import rank_and_group

    prof, _ = cfg

    def al(sid, per, method, sev, score, thr):
        c, s = sid.split(".")
        return {"series_id": sid, "country": c, "series": s, "period": per, "method": method,
                "anomaly_code": "AN03", "severity": sev, "score": score, "threshold": thr}

    raw = [al("FR.CREDIT", "2020-Q1", "M2", "Medium", 10.0, 3.5),
           al("DE.CREDIT", "2020-Q1", "M2", "High", 4.0, 3.5),
           al("IT.CREDIT", "2020-Q1", "M2", "Medium", 7.0, 3.5),
           al("IT.CREDIT", "2020-Q1", "M4", "Medium", 4.0, 3.5),
           al("ES.CREDIT", "2020-Q1", "M2", "Medium", 7.0, 3.5)]
    _, groups = rank_and_group(raw, prof)
    order = [g["group_id"] for g in groups]
    assert order == ["G-DE-CREDIT-2020Q1",   # High first
                     "G-FR-CREDIT-2020Q1",   # then highest normalised score
                     "G-IT-CREDIT-2020Q1",   # same score as ES, but 2 methods
                     "G-ES-CREDIT-2020Q1"]


# ------------------------------------------------------------------ FR-DET-09 fallback

def test_FR_DET_09_solver_failure_is_skipped(cfg, monkeypatch) -> None:
    import ruptures

    from aegis.detection import run_detection

    class Boom:
        def __init__(self, *a, **k):
            raise RuntimeError("solver exploded")

    monkeypatch.setattr(ruptures, "Pelt", Boom)
    prof, cat = cfg
    res = run_detection(_injected_frame(), prof, cat)
    sk = [s for s in res["skipped"] if s["method"] == "M3"]
    assert len(sk) == 18 and all("solver" in s["reason"].lower() for s in sk)
    assert not _find(res, method="M3")
    assert _find(res, method="M2") and "M3" in res["methods_run"]


def test_FR_DET_09_empty_input_no_crash(cfg) -> None:
    from aegis.detection import run_detection

    prof, cat = cfg
    res = run_detection(_injected_frame().iloc[0:0], prof, cat)
    assert res["alerts"] == [] and res["skipped"]


# ------------------------------------------------------------------ FR-DET-10 determinism

def test_FR_DET_10_two_calls_identical(cfg) -> None:
    import json

    from aegis.detection import run_detection

    prof, cat = cfg
    r1 = run_detection(_injected_frame(), prof, cat)
    r2 = run_detection(_injected_frame(), prof, cat)
    assert json.dumps(r1, sort_keys=True, default=str) == json.dumps(r2, sort_keys=True, default=str)


def test_FR_DET_10_row_order_does_not_matter(cfg) -> None:
    from aegis.detection import run_detection

    prof, cat = cfg
    df = _injected_frame()
    shuffled = df.sample(frac=1.0, random_state=3).reset_index(drop=True)
    a1 = {(a["series_id"], a["period"], a["method"]): a["score"] for a in run_detection(df, prof, cat)["alerts"]}
    a2 = {(a["series_id"], a["period"], a["method"]): a["score"] for a in run_detection(shuffled, prof, cat)["alerts"]}
    assert a1.keys() == a2.keys()
    assert all(abs(a1[k] - a2[k]) <= 1e-9 for k in a1)


# ------------------------------------------------------------------ real reference (non-regression)

def test_FR_DET_reference_counts_stable(reference) -> None:
    from collections import Counter

    c = Counter((a["method"], a["series"]) for a in reference["alerts"])
    # M2 per series (detection-scientist calibration on the reference: 7 / 15 / 13)
    assert 4 <= c[("M2", "CREDIT")] <= 10
    assert 10 <= c[("M2", "RATIO")] <= 20
    assert 9 <= c[("M2", "GAP")] <= 17
    total = len(reference["alerts"])
    assert 40 <= total <= 80, f"reference alert volume changed a lot: {total}"
    assert reference["skipped"] == [] or all(s["reason"] for s in reference["skipped"])
