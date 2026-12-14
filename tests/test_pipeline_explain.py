"""Stage 4 Explain (FR-EXP-01..06) on real reference and test runs + EX-01 unit tests.

Only aggregate facts are asserted about the test run (never alert positions).
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest

from conftest import PROFILE_FILE, read_json_file

MANDATORY = ["alert_id", "run_id", "series_id", "country", "series", "period", "observed_value",
             "method", "method_version", "anomaly_code", "reason_code", "score", "threshold",
             "severity", "rank", "expected_range", "comparison_group", "reference_values",
             "supporting_observations", "triggering_factors", "summary", "review_status"]
NON_NULL = ["alert_id", "run_id", "series_id", "country", "series", "period", "method",
            "method_version", "anomaly_code", "reason_code", "severity", "rank", "summary"]
ALERT_ID_RE = re.compile(r"^(AN0[1-8])-([A-Z]{2,3})-([A-Z_]+)-(\d{4}Q[1-4]|N/?A|NA)-(M[0-5]|EV)$")
NO_SCORE_METHODS = ("M0", "EV")


def _profile():
    from aegis.config import load_profile
    return load_profile(PROFILE_FILE)


def _stage4(res) -> dict:
    return read_json_file(Path(res.run_dir) / "stage4_alerts.json")


@pytest.fixture(scope="module")
def ref_alerts(reference_run):
    res, _ = reference_run
    assert res.status == "COMPLETED", res.message
    return _stage4(res)


@pytest.fixture(scope="module")
def test_alerts(test_run):
    res, _ = test_run
    assert res.status == "COMPLETED", res.message
    return _stage4(res)


def _both(ref_alerts, test_alerts):
    return [("reference", ref_alerts), ("test", test_alerts)]


# ------------------------------------------------------------------ FR-EXP-01

@pytest.mark.parametrize("which", ["reference", "test"])
def test_FR_EXP_01_all_mandatory_fields(which, ref_alerts, test_alerts) -> None:
    data = ref_alerts if which == "reference" else test_alerts
    alerts = data["alerts"]
    assert alerts, f"{which} run has no alerts"
    bad = []
    for a in alerts:
        missing = [f for f in MANDATORY if f not in a] + [f for f in NON_NULL if a.get(f) in (None, "")]
        if a.get("review_status") != "New":
            missing.append("review_status != New")
        if a["method"] not in NO_SCORE_METHODS and (a.get("score") is None or a.get("threshold") is None):
            missing.append("score/threshold")
        if a.get("explanation_status") != "COMPLETE":
            missing.append("explanation_status")
        if missing:
            bad.append(missing)
    assert not bad, f"{len(bad)} of {len(alerts)} {which} alerts miss fields, e.g. {bad[0]}"


# ------------------------------------------------------------------ FR-EXP-02

@pytest.mark.parametrize("which", ["reference", "test"])
def test_FR_EXP_02_alert_id_and_group_id_format(which, ref_alerts, test_alerts) -> None:
    from aegis.models import make_alert_id, make_group_id

    data = ref_alerts if which == "reference" else test_alerts
    ids = [a["alert_id"] for a in data["alerts"]]
    assert len(ids) == len(set(ids)), f"duplicate alert ids in {which} run"
    n_bad = 0
    for a in data["alerts"]:
        m = ALERT_ID_RE.match(a["alert_id"])
        ok = bool(m) and a["alert_id"] == make_alert_id(a["anomaly_code"], a["country"], a["series"],
                                                        a["period"], a["method"])
        ok = ok and a["group_id"] == make_group_id(a["country"], a["series"], a["period"])
        ok = ok and a["group_id"].startswith(f"G-{a['country']}-{a['series']}-")
        ok = ok and run_id_free(a)
        n_bad += not ok
    assert n_bad == 0, f"{n_bad} {which} alerts with a malformed alert_id/group_id"
    assert make_alert_id("AN03", "DE", "CREDIT", "2024-Q2", "M2") == "AN03-DE-CREDIT-2024Q2-M2"
    assert make_group_id("DE", "CREDIT", "2024-Q2") == "G-DE-CREDIT-2024Q2"


def run_id_free(a: dict) -> bool:
    """The alert id does not contain the run id (run-independent, FR-EXP-02)."""
    return a["run_id"] not in a["alert_id"]


def test_FR_EXP_02_groups_ranked_without_gaps(ref_alerts) -> None:
    groups = ref_alerts["groups"]
    ranks = sorted(g["rank"] for g in groups)
    assert ranks == list(range(1, len(groups) + 1))
    gid_rank = {g["group_id"]: g["rank"] for g in groups}
    for a in ref_alerts["alerts"]:
        assert gid_rank[a["group_id"]] == a["rank"]


# ------------------------------------------------------------------ FR-EXP-03

def _forbidden_hits(text: str, words) -> list[str]:
    return [w for w in words if re.search(r"\b" + re.escape(w.lower()), text.lower())]


@pytest.mark.parametrize("which", ["reference", "test"])
def test_FR_EXP_03_summaries_short_and_no_forbidden_words(which, ref_alerts, test_alerts) -> None:
    profile = _profile()
    max_words = int(profile.explanation.max_words)
    words = list(profile.explanation.forbidden_words)
    data = ref_alerts if which == "reference" else test_alerts
    too_long = [len(a["summary"].split()) for a in data["alerts"] if len(a["summary"].split()) > max_words]
    assert not too_long, f"{len(too_long)} {which} summaries exceed {max_words} words (max {max(too_long)})"
    hits = [h for a in data["alerts"] for h in _forbidden_hits(a["summary"] + " " + " ".join(a["triggering_factors"]), words)]
    assert not hits, f"forbidden words in {which} alerts: {sorted(set(hits))}"
    vague = [a for a in data["alerts"] if not re.search(r"\b(may|unusual|needs review|possible)\b", a["summary"].lower())]
    assert not vague, f"{len(vague)} {which} summaries do not use cautious wording (may/unusual/needs review)"


# ------------------------------------------------------------------ FR-EXP-04

@pytest.mark.parametrize("which", ["reference", "test"])
def test_FR_EXP_04_supporting_observations(which, ref_alerts, test_alerts) -> None:
    data = ref_alerts if which == "reference" else test_alerts
    problems = 0
    for a in data["alerts"]:
        obs = a["supporting_observations"]
        if not obs or not all({"series_id", "period", "value"} <= set(o) for o in obs):
            problems += 1
            continue
        if a["method"] != "EV" and not any(o["series_id"] == a["series_id"] for o in obs):
            problems += 1
            continue
        if a["reason_code"] == "PEER_DIVERGENCE":
            others = {o["series_id"].split(".")[0] for o in obs} - {a["country"]}
            if not others or not a.get("comparison_group"):
                problems += 1
        if a["reason_code"] == "CROSS_SERIES_INCONSISTENCY":
            sids = {o["series_id"] for o in obs}
            if not ({f"{a['country']}.CREDIT", f"{a['country']}.RATIO"} <= sids
                    and f"{a['country']}.IMPLIED_GDP" in sids):
                problems += 1
    assert problems == 0, f"{problems} {which} alerts with incomplete supporting observations"


def test_FR_EXP_04_previous_and_next_quarters_on_reference(ref_alerts) -> None:
    """Point alerts (M2) show up to 4 previous quarters and 1 next quarter of the series."""
    from aegis.config import period_to_index

    checked = 0
    for a in ref_alerts["alerts"]:
        if a["method"] != "M2":
            continue
        own = sorted(period_to_index(o["period"]) for o in a["supporting_observations"]
                     if o["series_id"] == a["series_id"])
        p = period_to_index(a["period"])
        before = [x for x in own if x < p]
        assert len(before) >= min(4, p - period_to_index("2010-Q1")), a["alert_id"]
        if a["period"] != "2026-Q2":
            assert any(x == p + 1 for x in own), f"{a['alert_id']}: next quarter missing"
        checked += 1
    if not checked:
        pytest.skip("no M2 alert in the reference run")


# ------------------------------------------------------------------ test-run aggregates

def test_FR_DQ_test_run_has_each_data_quality_reason(test_alerts) -> None:
    from collections import Counter

    reasons = Counter(a["reason_code"] for a in test_alerts["alerts"])
    for r in ("MISSING_PERIOD", "MISSING_VALUE", "DUPLICATE"):
        assert reasons[r] >= 1, f"test run: no {r} alert"


# ------------------------------------------------------------------ FR-EXP-05 (EX-01)

def _raw_alert() -> dict:
    return {
        "series_id": "DE.CREDIT", "country": "DE", "series": "CREDIT", "period": "2024-Q2",
        "observed_value": 3900.0, "method": "M2", "method_version": "M2_ROBUST_Z v1.0",
        "control_id": "DT-01", "anomaly_code": "AN03", "reason_code": "POINT_SPIKE",
        "score": 5.25, "threshold": 3.5, "severity": "Medium", "rank": 1,
        "expected_range": [3800.0, 3850.0], "comparison_group": None,
        "reference_values": {"change": 4.21, "median": 0.8, "spread": 0.65, "window_used": 20,
                             "change_kind": "log_pct", "unit_label": "%", "previous_value": 3740.0},
        "supporting_observations": [{"series_id": "DE.CREDIT", "period": "2024-Q1", "value": 3740.0}],
        "triggering_factors": ["Change of +4.21% vs typical +0.80%"],
    }


def test_FR_EXP_05_template_alert_is_complete() -> None:
    from aegis.pipeline.explain import explain_all

    alerts, ex01 = explain_all([_raw_alert()], _profile(), "RUN-20261214-150000-qa-0000")
    assert alerts[0].explanation_status == "COMPLETE", ex01
    assert "5.25" in alerts[0].summary and "3.5" in alerts[0].summary
    assert ex01["result"] == "PASS"


def test_FR_EXP_05_number_mismatch_marks_incomplete(monkeypatch) -> None:
    import aegis.pipeline.explain as ex

    def wrong(a, rv, nm):
        return ("Credit for Germany rose in 2024-Q2. This change scores 9.99, above the alert limit "
                "of 2.5. It may be unusual and needs review.")

    monkeypatch.setitem(ex.TEMPLATES, "POINT_SPIKE", wrong)
    alerts, ex01 = ex.explain_all([_raw_alert()], _profile(), "RUN-20261214-150000-qa-0000")
    assert alerts[0].explanation_status == "INCOMPLETE"
    assert ex01["result"] == "FAIL" and ex01["incomplete"] == 1
    problems = " ".join(ex01["incomplete_alerts"][0]["problems"])
    assert "score" in problems and "threshold" in problems


def test_FR_EXP_05_missing_field_marks_incomplete() -> None:
    from aegis.pipeline.explain import explain_all

    raw = _raw_alert()
    raw["supporting_observations"] = []
    alerts, ex01 = explain_all([raw], _profile(), "RUN-20261214-150000-qa-0000")
    assert alerts[0].explanation_status == "INCOMPLETE" and ex01["incomplete"] == 1


def test_FR_EXP_05_number_check_is_exact() -> None:
    """A summary quoting 13.50 must not be accepted for a score of 3.5 (and 13.5 for 3.5)."""
    from aegis.pipeline.explain import ex01_problems, explain_alert

    alert, _ = explain_alert(dict(_raw_alert(), score=3.5, threshold=3.5), _profile(), "RUN-X")
    a = alert.model_dump()
    a["summary"] = ("Credit for Germany rose in 2024-Q2. This change scores 13.50, above the alert "
                    "limit of 13.5. It may be unusual and needs review.")
    assert ex01_problems(a, _profile()), "EX-01 accepted 13.50 / 13.5 as the score 3.50 / threshold 3.5"
    # integer score must not match a digit inside a period label (DT-02 style)
    alert2, _ = explain_alert(dict(_raw_alert(), score=3.0, threshold=3.0), _profile(), "RUN-X")
    b = alert2.model_dump()
    b["summary"] = "Values for Germany repeat up to 2023-Q3. It may be unusual and needs review."
    assert ex01_problems(b, _profile()), "EX-01 accepted '3' found only inside 2023-Q3"


def test_FR_EXP_05_missing_reference_values_marks_incomplete() -> None:
    from aegis.pipeline.explain import explain_all

    raw = _raw_alert()
    raw["reference_values"] = {}
    alerts, ex01 = explain_all([raw], _profile(), "RUN-20261214-150000-qa-0000")
    assert alerts[0].explanation_status == "INCOMPLETE" and ex01["incomplete"] == 1
    assert "n/a" not in alerts[0].summary.lower(), "placeholders must not appear in the summary"


# ------------------------------------------------------------------ FR-EXP-06

def test_FR_EXP_06_json_and_csv_written(reference_run, ref_alerts) -> None:
    from aegis.pipeline.explain import CSV_COLUMNS

    res, _ = reference_run
    assert {"run_id", "alerts", "groups", "ex01"} <= set(ref_alerts)
    assert ref_alerts["run_id"] == res.run_id
    assert ref_alerts["ex01"]["result"] == "PASS", ref_alerts["ex01"]["detail"]
    with open(Path(res.run_dir) / "stage4_alerts.csv", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        assert tuple(reader.fieldnames) == tuple(CSV_COLUMNS)
    assert len(rows) == len(ref_alerts["alerts"]) == res.alerts_total
    assert [r["alert_id"] for r in rows] == [a["alert_id"] for a in ref_alerts["alerts"]]
