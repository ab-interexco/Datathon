"""M5 isolation forest (FR-DET-06, FR-DET-09, FR-DET-10, decision D-067).

Pure-numpy isolation forest switched on in profile v1.1. Uses the reference dataset and synthetic
panels (tests/synthetic_panel.py) only; never data/test or the sealed register."""
from __future__ import annotations

import json
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from conftest import PROJECT_ROOT
from synthetic_panel import COUNTRIES, base_series, period, to_frame

V10 = PROJECT_ROOT / "config" / "profile_bis_credit_v1.0.yaml"
V11 = PROJECT_ROOT / "config" / "profile_bis_credit_v1.1.yaml"
CAT = PROJECT_ROOT / "config" / "control_catalogue_v1.1.yaml"
REF = PROJECT_ROOT / "data" / "reference" / "reference_v1.csv"
RAW_KEYS = {"series_id", "country", "series", "period", "observed_value", "method", "method_version",
            "control_id", "anomaly_code", "reason_code", "score", "threshold", "severity",
            "expected_range", "comparison_group", "reference_values", "supporting_observations",
            "triggering_factors"}


@pytest.fixture(scope="module")
def p10():
    from aegis.config import load_catalogue, load_profile
    return load_profile(V10), load_catalogue(CAT)


@pytest.fixture(scope="module")
def p11():
    from aegis.config import load_catalogue, load_profile
    return load_profile(V11), load_catalogue(CAT)


@pytest.fixture(scope="module")
def ref_df():
    return pd.read_csv(REF)


@pytest.fixture(scope="module")
def ref11(p11, ref_df):
    from aegis.detection import run_detection
    return run_detection(ref_df.copy(), *p11)


@pytest.fixture(scope="module")
def ref10(p10, ref_df):
    from aegis.detection import run_detection
    return run_detection(ref_df.copy(), *p10)


def _m5(res):
    return [a for a in res["alerts"] if a["method"] == "M5"]


# --------------------------------------------------------------------------- profiles
def test_FR_DET_06_profile_versions(p10, p11) -> None:
    prof10, prof11 = p10[0], p11[0]
    assert prof10.version == "1.0" and prof10.detection.iforest.enabled is False
    assert prof11.version == "1.1" and prof11.detection.iforest.enabled is True
    cfg = prof11.detection.iforest
    assert cfg.version == "M5_IFOREST v1.0" and cfg.random_seed == 42
    assert cfg.score_threshold == pytest.approx(0.70) and cfg.max_samples == 256
    assert cfg.severity == "Low" and cfg.control_id == "DT-01"


def test_v1_0_unchanged_m5_off(ref10) -> None:
    """Profile v1.0: M5 does not run; the reference alerts are those of METHODS.md section 8."""
    assert "M5" not in ref10["methods_run"]
    by = {}
    for a in ref10["alerts"]:
        by[a["method"]] = by.get(a["method"], 0) + 1
    assert by == {"M2": 35, "M3": 4, "M4": 22}
    assert not ref10["skipped"]


def test_v1_1_leaves_m1_to_m4_identical(ref10, ref11) -> None:
    """Switching M5 on changes nothing else: same M1-M4 alerts, byte for byte."""
    others = [a for a in ref11["alerts"] if a["method"] != "M5"]
    dump = lambda xs: json.dumps(xs, sort_keys=True)  # noqa: E731
    assert dump(others) == dump(ref10["alerts"])
    assert ref11["methods_run"] == ["M1", "M2", "M3", "M4", "M5"]


# --------------------------------------------------------------------------- determinism
def test_FR_DET_10_two_runs_identical(p11, ref_df, ref11) -> None:
    from aegis.detection import run_detection
    again = run_detection(ref_df.copy(), *p11)
    assert json.dumps(again, sort_keys=True) == json.dumps(ref11, sort_keys=True)


def test_scores_bit_identical_and_seed_matters() -> None:
    from aegis.detection.iforest import isolation_scores
    X = np.random.default_rng(1).normal(size=(120, 4))
    a, _ = isolation_scores(X, 50, 64, 42)
    b, _ = isolation_scores(X, 50, 64, 42)
    c, _ = isolation_scores(X, 50, 64, 43)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c)


def test_replay_identical(tmp_path, monkeypatch) -> None:
    """End to end with profile v1.1: run, then replay from the saved input and settings."""
    from pathlib import Path
    from aegis.models import RunRequest
    from aegis.pipeline.runner import run
    from aegis.evidence.replay import replay
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(tmp_path / "runs"))
    res = run(RunRequest(dataset="reference", profile_path=str(V11), run_by="pytest"))
    assert res.status == "COMPLETED"
    assert Path(res.run_dir).resolve().parent == (tmp_path / "runs").resolve()
    rep = replay(res.run_id)
    assert rep["identical"] is True and rep["ok"] is True
    assert rep["max_score_diff"] <= 1e-9
    alerts = json.loads((Path(res.run_dir) / "stage4_alerts.json").read_text(encoding="utf-8"))
    assert any(a["method"] == "M5" for a in alerts["alerts"])


def test_no_sklearn_imported() -> None:
    code = (
        "import sys, pandas as pd\n"
        f"sys.path.insert(0, {str(PROJECT_ROOT)!r})\n"
        "from aegis.config import load_profile, load_catalogue\n"
        "from aegis.detection import run_detection\n"
        f"r = run_detection(pd.read_csv({str(REF)!r}), load_profile({str(V11)!r}), load_catalogue({str(CAT)!r}))\n"
        "assert any(a['method'] == 'M5' for a in r['alerts'])\n"
        "bad = sorted(m for m in sys.modules if m == 'sklearn' or m.startswith('sklearn.'))\n"
        "print('SKLEARN' if bad else 'CLEAN')\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().endswith("CLEAN")


# --------------------------------------------------------------------------- alerts
def test_reference_has_a_handful_of_alerts(ref11) -> None:
    m5 = _m5(ref11)
    assert 1 <= len(m5) <= 6
    assert {a["severity"] for a in m5} == {"Low"}


def test_alert_dict_complete(ref11, p11) -> None:
    from aegis.models import REASON_CODES
    prof = p11[0]
    names = ["change_credit", "change_ratio", "change_gap", "peer_dev"]
    for a in _m5(ref11):
        assert set(a) == RAW_KEYS
        assert a["method"] == "M5" and a["method_version"] == "M5_IFOREST v1.0"
        assert a["control_id"] == "DT-01" and a["anomaly_code"] == "AN03"
        assert a["reason_code"] == "UNUSUAL_COMBINATION" and a["reason_code"] in REASON_CODES
        assert a["score"] > a["threshold"] == pytest.approx(prof.detection.iforest.score_threshold)
        assert 0 < a["score"] < 1
        rv = a["reference_values"]
        assert list(rv["features"]) == names
        for f in rv["features"].values():
            for k in ("value", "median", "spread", "z", "usual_low", "usual_high"):
                assert isinstance(f[k], float)
            assert f["usual_low"] < f["median"] < f["usual_high"]
        assert rv["standout_feature"] in names
        assert rv["random_seed"] == 42 and rv["n_estimators"] == 200
        assert a["supporting_observations"] and a["triggering_factors"]
        assert a["expected_range"][0] < a["expected_range"][1]
        assert len(a["comparison_group"]) == len(COUNTRIES) - 1
        # the alert sits on the series whose feature stands out most
        assert a["series_id"] == rv["standout_series_id"]


def test_summaries_80_words_no_forbidden_words(ref11, p11) -> None:
    from aegis.detection.ranking import rank_and_group
    from aegis.pipeline.explain import explain_alert, forbidden_found, word_count
    prof = p11[0]
    ranked, _ = rank_and_group(ref11["alerts"], prof)
    m5 = [a for a in ranked if a["method"] == "M5"]
    assert m5
    for raw in m5:
        alert, problems = explain_alert(raw, prof, "RUN-TEST")
        assert problems == [], problems
        assert alert.explanation_status == "COMPLETE"
        assert word_count(alert.summary) <= prof.explanation.max_words
        text = " ".join([alert.summary, *alert.triggering_factors])
        assert forbidden_found(text, list(prof.explanation.forbidden_words)) == []
        assert "unusual combination" in alert.summary


def test_model_evidence_records_seed_and_parameters(ref11) -> None:
    me = [m for m in ref11["model_evidence"] if m["method"] == "M5"]
    assert len(me) == 1
    me = me[0]
    assert me["version"] == "M5_IFOREST v1.0" and me["seed"] == 42
    for k in ("n_estimators", "max_samples", "score_threshold", "contamination", "random_seed",
              "min_history", "feature_series", "peer_series", "severity"):
        assert k in me["parameters"]


# --------------------------------------------------------------------------- fallback (FR-DET-09)
def test_skips_quarters_with_missing_features(p11) -> None:
    from aegis.detection import run_detection
    df = to_frame(base_series())
    df = df[~((df["series_id"] == "DE.RATIO") & (df["period"] == period(30)))]  # one value absent
    res = run_detection(df, *p11)
    sk = [s for s in res["skipped"] if s["method"] == "M5"]
    de = [s for s in sk if s["series_id"] == "DE.ALL"]
    periods = {s.get("period") for s in de}
    assert {period(0), period(30), period(31)} <= periods  # first quarter + both changes touching the gap
    assert all("change_ratio" in s["reason"] for s in de if s.get("period") in (period(30), period(31)))
    assert not any(a["method"] == "M5" and a["country"] == "DE" and a["period"] in (period(30), period(31))
                   for a in res["alerts"])


def test_short_history_and_too_few_countries_never_crash(p11) -> None:
    from aegis.detection import run_detection
    df = to_frame(base_series())
    short = df[df["period"].map(lambda p: p <= period(8))]
    res = run_detection(short, *p11)
    assert any(s["method"] == "M5" and "min_history" in s["reason"] for s in res["skipped"])
    assert not any(a["method"] == "M5" for a in res["alerts"])
    two = df[df["country"].isin(["FR", "DE"])]
    res2 = run_detection(two, *p11)
    assert any(s["method"] == "M5" and s["series_id"] == "ALL" for s in res2["skipped"])
    assert "M5" in res2["methods_run"]


def test_reacts_to_an_unusual_combination(p11) -> None:
    """Own synthetic check: credit jumps while the ratio and gap stay put (positions chosen here)."""
    from aegis.detection import run_detection
    s = base_series()
    ratio = s["IT.CREDIT"] / s["IT.GDP"] * 100.0
    s["IT.CREDIT"] = s["IT.CREDIT"].copy()
    s["IT.CREDIT"][40:] *= 1.12  # credit +12% from quarter 40, ratio kept as it was
    res = run_detection(to_frame(s, ratio_overrides={"IT.RATIO": ratio}), *p11)
    hits = [a for a in _m5(res) if a["country"] == "IT" and a["period"] == period(40)]
    assert hits and hits[0]["series"] == "CREDIT"


def test_c_factor_values() -> None:
    from aegis.detection.iforest import c_factor
    assert c_factor(1) == 0.0 and c_factor(2) == 1.0
    assert c_factor(256) == pytest.approx(10.2448, abs=1e-3)


def test_summary_worst_case_length(p11, ref11) -> None:
    """Longest wording: two-word country, longest series label, peer feature standing out."""
    from aegis.pipeline.explain import explain_alert, word_count
    prof = p11[0]
    raw = json.loads(json.dumps(_m5(ref11)[0]))
    longest = max(prof.series, key=lambda s: len(prof.series[s].label.split()))
    raw["country"] = max(prof.countries, key=lambda c: len(prof.countries[c].split()))
    rv = raw["reference_values"]
    rv["features"]["peer_dev"]["series"] = longest
    rv["standout_feature"] = "peer_dev"
    rv["also_flagged"] = [{"method": "M2"}]
    raw.update(alert_id="", group_id="", rank=1)
    alert, problems = explain_alert(raw, prof, "RUN-TEST")
    assert problems == [], problems
    assert word_count(alert.summary) <= prof.explanation.max_words
    assert "peer median" in alert.summary
