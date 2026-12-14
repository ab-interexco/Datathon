"""Stage 2 Quality (FR-DQ-01..06, decisions D-012, D-017) on small synthetic changes of the reference."""
from __future__ import annotations

import csv
from pathlib import Path

import pytest

from conftest import read_json_file


def _find(rows, sid, period):
    for i, r in enumerate(rows):
        if r["series_id"] == sid and r["period"] == period:
            return i
    raise KeyError((sid, period))


def _run_quality(synth, stage_ctx, mutate):
    from aegis.pipeline.load import stage_load
    from aegis.pipeline.quality import stage_quality

    app, csv_path, meta_path = synth(mutate)
    ctx = stage_ctx(app, "synth")
    lo = stage_load(ctx, csv_path, meta_path)
    assert lo.ok, lo.failure_reason
    q = stage_quality(ctx, lo.df)
    return ctx, q


def _alerts(q, reason=None, sid=None, period=None):
    return [a for a in q.alerts if (reason is None or a["reason_code"] == reason)
            and (sid is None or a["series_id"] == sid) and (period is None or a["period"] == period)]


def _check(q, cid):
    return next(c for c in q.checks if c.control_id == cid)


# ------------------------------------------------------------------ clean reference

def test_FR_DQ_reference_is_clean(synth, stage_ctx) -> None:
    _, q = _run_quality(synth, stage_ctx, None)
    assert q.ok and q.alerts == []
    assert {c.control_id: c.result for c in q.checks} == {
        "DQ-01": "PASS", "DQ-02": "PASS", "DQ-03": "PASS", "DQ-04": "PASS", "DQ-05": "PASS"}
    assert q.counts["rows_in"] == q.counts["rows_passed"] == 1188 and q.counts["rows_excluded"] == 0


# ------------------------------------------------------------------ FR-DQ-01

def test_FR_DQ_01_missing_period_vs_missing_value(synth, stage_ctx) -> None:
    from aegis.pipeline.explain import explain_all

    def mutate(rows):
        rows[_find(rows, "FR.RATIO", "2016-Q2")]["value"] = ""          # row present, value empty
        del rows[_find(rows, "FR.CREDIT", "2015-Q1")]                   # row absent
        return rows

    ctx, q = _run_quality(synth, stage_ctx, mutate)
    mp = _alerts(q, "MISSING_PERIOD", "FR.CREDIT", "2015-Q1")
    mv = _alerts(q, "MISSING_VALUE", "FR.RATIO", "2016-Q2")
    assert len(mp) == 1 and len(mv) == 1
    for a in (mp[0], mv[0]):
        assert a["anomaly_code"] == "AN01" and a["control_id"] == "DQ-01" and a["method"] == "M0"
        assert a["severity"] == "Medium", "not the latest quarter -> Medium"
        assert a["supporting_observations"], "supporting observations empty"
    assert mp[0]["triggering_factors"] != mv[0]["triggering_factors"]
    explained, _ = explain_all([mp[0], mv[0]], ctx.profile, ctx.run_id)
    s = {a.reason_code: a.summary for a in explained}
    assert s["MISSING_PERIOD"] != s["MISSING_VALUE"], "both cases must have different texts"
    assert _check(q, "DQ-01").result == "WARN"  # D-017: only Medium findings


def test_FR_DQ_01_latest_period_missing_is_high(synth, stage_ctx) -> None:
    def mutate(rows):
        del rows[_find(rows, "DE.GAP", "2026-Q2")]
        return rows

    _, q = _run_quality(synth, stage_ctx, mutate)
    a = _alerts(q, "MISSING_PERIOD", "DE.GAP", "2026-Q2")
    assert len(a) == 1 and a[0]["severity"] == "High"
    assert _check(q, "DQ-01").result == "FAIL"  # D-017: High finding


def test_FR_DQ_01_latest_value_empty_is_high(synth, stage_ctx) -> None:
    def mutate(rows):
        rows[_find(rows, "IT.RATIO", "2026-Q2")]["value"] = ""
        return rows

    _, q = _run_quality(synth, stage_ctx, mutate)
    a = _alerts(q, "MISSING_VALUE", "IT.RATIO", "2026-Q2")
    assert len(a) == 1 and a[0]["severity"] == "High"


# ------------------------------------------------------------------ FR-DQ-02

def test_FR_DQ_02_duplicate(synth, stage_ctx) -> None:
    def mutate(rows):
        i = _find(rows, "IT.CREDIT", "2020-Q3")
        dup = dict(rows[i])
        dup["value"] = str(float(dup["value"]) * 1.5)
        rows.insert(i + 1, dup)
        return rows

    ctx, q = _run_quality(synth, stage_ctx, mutate)
    a = _alerts(q, "DUPLICATE", "IT.CREDIT", "2020-Q3")
    assert len(a) == 1
    a = a[0]
    assert a["anomaly_code"] == "AN02" and a["severity"] == "High" and a["control_id"] == "DQ-02"
    assert a["reference_values"]["duplicate_count"] == 2
    rows = a["reference_values"]["duplicate_rows"]
    assert len(rows) == 2 and all({"series_id", "period", "value"} <= set(r) for r in rows)
    assert _check(q, "DQ-02").result == "FAIL"
    clean = q.clean_df
    kept = clean[(clean.series_id == "IT.CREDIT") & (clean.period == "2020-Q3")]
    assert len(kept) == 1, "duplicates must be removed from the clean dataset"
    assert float(kept["value"].iloc[0]) == pytest.approx(rows[0]["value"]), "first row must be kept"
    assert q.counts["excluded_by_reason"]["duplicate"] == 1


# ------------------------------------------------------------------ FR-DQ-03

def test_FR_DQ_03_out_of_limits(synth, stage_ctx) -> None:
    def mutate(rows):
        rows[_find(rows, "GB.RATIO", "2018-Q1")]["value"] = "1500.0"   # > 1000
        rows[_find(rows, "ES.CREDIT", "2012-Q4")]["value"] = "-5.0"     # <= 0
        rows[_find(rows, "US.GAP", "2019-Q2")]["value"] = "-200.0"      # < -150
        return rows

    _, q = _run_quality(synth, stage_ctx, mutate)
    oo = _alerts(q, "OUT_OF_LIMITS")
    assert {(a["series_id"], a["period"]) for a in oo} == {
        ("GB.RATIO", "2018-Q1"), ("ES.CREDIT", "2012-Q4"), ("US.GAP", "2019-Q2")}
    for a in oo:
        assert a["anomaly_code"] == "AN03" and a["severity"] == "High" and a["method"] == "M0"
        assert "limits" in a["reference_values"]
    assert _check(q, "DQ-03").result == "FAIL"
    clean = q.clean_df
    assert clean[(clean.series_id == "GB.RATIO") & (clean.period == "2018-Q1")].empty, \
        "out-of-limits value must be excluded from detection"
    assert q.counts["excluded_by_reason"]["out_of_limits"] == 3


# ------------------------------------------------------------------ FR-DQ-04

def test_FR_DQ_04_timeliness(synth, stage_ctx) -> None:
    def mutate(rows):
        return [r for r in rows if not (r["series_id"] == "US.CREDIT" and r["period"] in ("2026-Q1", "2026-Q2"))]

    _, q = _run_quality(synth, stage_ctx, mutate)
    c = _check(q, "DQ-04")
    assert c.result == "WARN"
    assert any(x.get("series_id") == "US.CREDIT" and x.get("last_period") == "2025-Q4" for x in c.affected)


# ------------------------------------------------------------------ FR-DQ-05 / 06

def test_FR_DQ_05_reconciliation(synth, stage_ctx) -> None:
    def mutate(rows):
        rows[_find(rows, "FR.RATIO", "2016-Q2")]["value"] = ""
        rows.append(dict(rows[_find(rows, "DE.CREDIT", "2011-Q1")]))
        rows[_find(rows, "GB.RATIO", "2018-Q1")]["value"] = "1500.0"
        return rows

    ctx, q = _run_quality(synth, stage_ctx, mutate)
    c = q.counts
    assert c["rows_in"] == 1189
    assert c["rows_in"] == c["rows_excluded"] + c["rows_passed"]
    assert c["rows_excluded"] == 3 and c["reconciled"] is True
    assert _check(q, "DQ-05").result == "PASS"
    saved = read_json_file(Path(ctx.run_dir) / "stage2_quality.json")["counts"]
    assert (saved["rows_in"], saved["rows_excluded"], saved["rows_passed"]) == (1189, 3, 1186)


def test_FR_DQ_06_outputs_and_clean_csv(synth, stage_ctx) -> None:
    def mutate(rows):
        rows[_find(rows, "FR.RATIO", "2016-Q2")]["value"] = ""
        rows.append(dict(rows[_find(rows, "DE.CREDIT", "2011-Q1")]))
        return rows

    ctx, q = _run_quality(synth, stage_ctx, mutate)
    run_dir = Path(ctx.run_dir)
    s2 = read_json_file(run_dir / "stage2_quality.json")
    assert {c["control_id"] for c in s2["checks"]} == {"DQ-01", "DQ-02", "DQ-03", "DQ-04", "DQ-05"}
    for c in s2["checks"]:
        assert c["result"] in ("PASS", "WARN", "FAIL") and "affected" in c
    with open(run_dir / "stage2_clean.csv", encoding="utf-8", newline="") as fh:
        clean = list(csv.DictReader(fh))
    assert len(clean) == q.counts["rows_passed"] == 1187
    assert all(r["value"] != "" for r in clean), "empty values must be excluded"
    keys = [(r["series_id"], r["period"]) for r in clean]
    assert len(keys) == len(set(keys)), "clean file must not contain duplicates"


def test_FR_DQ_06_stop_above_excluded_threshold(synth) -> None:
    """> 20% of rows excluded (profile quality.stop_if_excluded_pct_above) -> FAILED_QUALITY."""
    from aegis.models import RunRequest
    from aegis.pipeline.runner import run

    def mutate(rows):
        for i, r in enumerate(rows):
            if i % 4 == 0:  # 25% empty values
                r["value"] = ""
        return rows

    app, _, _ = synth(mutate)
    res = run(RunRequest(dataset="synth", run_by="qa"), app_settings=app)
    assert res.status == "FAILED_QUALITY", res.message
    run_dir = Path(res.run_dir)
    s2 = read_json_file(run_dir / "stage2_quality.json")
    assert s2["ok"] is False and s2["counts"]["excluded_pct"] > 20
    dq05 = next(c for c in s2["checks"] if c["control_id"] == "DQ-05")
    assert dq05["result"] == "FAIL"
    assert read_json_file(run_dir / "run.json")["status"] == "FAILED_QUALITY"
    assert not (run_dir / "stage3_detect.json").exists()


def test_FR_DQ_06_continue_below_excluded_threshold(synth, stage_ctx) -> None:
    def mutate(rows):
        for i, r in enumerate(rows):
            if i % 10 == 0:  # 10% empty values: continue
                r["value"] = ""
        return rows

    _, q = _run_quality(synth, stage_ctx, mutate)
    assert q.ok and 9 < q.counts["excluded_pct"] <= 20
