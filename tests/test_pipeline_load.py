"""Stage 1 Load (FR-LOAD-01..04) and failure handling (FR-EVD-12).

Synthetic datasets are copies of the reference written to tmp_path; runs go to a tmp runs folder.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from conftest import read_json_file

STAGE1_KEYS = {"source_urls", "download_date", "file_name", "sha256", "recorded_sha256",
               "schema_version", "load_timestamp", "row_count", "checks"}
LD_IDS = ["LD-01", "LD-02", "LD-03", "LD-04", "LD-05"]


def _checks(lo) -> dict:
    return {c.control_id: c for c in lo.checks}


# ------------------------------------------------------------------ FR-LOAD-01 / 02 / 03

@pytest.mark.parametrize("dataset", ["reference", "test"])
def test_FR_LOAD_01_both_datasets_load(session_app, stage_ctx, dataset: str) -> None:
    from aegis.pipeline.load import stage_load

    ctx = stage_ctx(session_app, dataset)
    lo = stage_load(ctx, session_app.dataset_file(dataset), session_app.dataset_meta(dataset))
    assert lo.ok, lo.failure_reason
    assert lo.rows == 1188 and lo.df is not None and len(lo.df) == 1188
    assert list(lo.df.columns) == ["series_id", "country", "series", "source_dataset", "unit",
                                   "period", "value"]
    assert str(lo.df["value"].dtype) == "float64"


def test_FR_LOAD_02_controls_pass_on_reference(session_app, stage_ctx) -> None:
    from aegis.pipeline.load import stage_load

    ctx = stage_ctx(session_app, "reference")
    lo = stage_load(ctx, session_app.dataset_file("reference"), session_app.dataset_meta("reference"))
    checks = _checks(lo)
    assert sorted(checks) == LD_IDS
    for cid in LD_IDS:
        assert checks[cid].result == "PASS", f"{cid}: {checks[cid].detail}"
        assert checks[cid].detail.strip(), f"{cid} has no detail"


def test_FR_LOAD_02_LD04_row_count_out_of_tolerance_warns(synth, stage_ctx) -> None:
    from aegis.pipeline.load import stage_load

    app, csv_path, meta_path = synth(lambda rows: rows[:-40])  # -3.4% > 2% tolerance
    lo = stage_load(stage_ctx(app, "synth"), csv_path, meta_path)
    c = _checks(lo)
    assert c["LD-04"].result == "WARN" and "1148" in c["LD-04"].detail
    assert lo.ok, "LD-04 must warn and continue, not stop the run"


def test_FR_LOAD_02_LD05_old_data_warns(synth, stage_ctx) -> None:
    from aegis.pipeline.load import stage_load

    app, csv_path, meta_path = synth(meta_updates={"download_date": "2024-01-01"})
    lo = stage_load(stage_ctx(app, "synth"), csv_path, meta_path)
    c = _checks(lo)
    assert c["LD-05"].result == "WARN", c["LD-05"].detail
    assert lo.ok


def test_FR_LOAD_03_stage1_file_keys(session_app, stage_ctx) -> None:
    from aegis.pipeline.load import stage_load

    ctx = stage_ctx(session_app, "reference")
    lo = stage_load(ctx, session_app.dataset_file("reference"), session_app.dataset_meta("reference"))
    s1 = read_json_file(Path(ctx.run_dir) / "stage1_load.json")
    assert STAGE1_KEYS <= set(s1), f"missing keys: {sorted(STAGE1_KEYS - set(s1))}"
    assert s1["sha256"] == s1["recorded_sha256"] == lo.sha256
    assert s1["row_count"] == 1188 and s1["file_name"] == "reference_v1.csv"
    assert s1["source_urls"] and all(u.startswith("https://") for u in s1["source_urls"])
    assert {c["control_id"] for c in s1["checks"]} == set(LD_IDS)
    for c in s1["checks"]:
        assert c["result"] in ("PASS", "WARN", "FAIL") and c["detail"]
    # FR-EVD-08: exact input copy with its hash
    copy = Path(ctx.run_dir) / "input" / "reference_v1.csv"
    assert copy.is_file()
    from conftest import sha256_of
    assert sha256_of(copy) == lo.sha256


# ------------------------------------------------------------------ FR-LOAD-04 / FR-EVD-12

def _mutate_value_keep_meta(rows):
    rows[100]["value"] = str(float(rows[100]["value"]) + 1.0)
    return rows


def _bad_value_text(rows):
    rows[200]["value"] = "abc"
    return rows


CORRUPTIONS = {
    # name: (synth kwargs, control expected to FAIL)
    "hash_mismatch": (dict(mutate=_mutate_value_keep_meta, recompute_hash=False), "LD-03"),
    "bad_value_text": (dict(mutate=_bad_value_text), "LD-02"),
    "missing_column": (dict(header=["series_id", "country", "series", "source_dataset", "period",
                                    "value"]), "LD-01"),
}


@pytest.mark.parametrize("case", list(CORRUPTIONS))
def test_FR_LOAD_04_corrupted_file_stops_run(synth, case: str) -> None:
    from aegis.models import RunRequest
    from aegis.pipeline.runner import run

    kwargs, failing = CORRUPTIONS[case]
    if not kwargs.get("recompute_hash", True):
        # meta keeps the hash of the unmodified reference
        from conftest import REFERENCE_CSV, sha256_of
        kwargs = dict(kwargs, meta_updates={"sha256": sha256_of(REFERENCE_CSV)})
    app, _, _ = synth(**kwargs)
    res = run(RunRequest(dataset="synth", run_by="qa"), app_settings=app)

    assert res.status == "FAILED_LOAD", res.message
    run_dir = Path(res.run_dir)
    s1 = read_json_file(run_dir / "stage1_load.json")
    by_id = {c["control_id"]: c for c in s1["checks"]}
    assert by_id[failing]["result"] == "FAIL", by_id[failing]
    assert s1["ok"] is False and s1["failure_reason"]
    ident = read_json_file(run_dir / "run.json")
    assert ident["status"] == "FAILED_LOAD"
    assert ident.get("ended_at")
    # partial pack kept: identity, log, config snapshot, input copy, stage 1; nothing after load
    assert (run_dir / "execution_log.jsonl").is_file()
    assert any((run_dir / "config_snapshot").iterdir())
    assert any((run_dir / "input").iterdir())
    assert not (run_dir / "stage2_quality.json").exists()
    assert not (run_dir / "stage4_alerts.json").exists()
    assert failing in res.message or "load" in res.message.lower()


def test_FR_EVD_12_failure_leaves_partial_pack_and_status(synth, monkeypatch) -> None:
    """A crash in stage 3 -> FAILED_DETECT; stage 1 and 2 outputs stay on disk."""
    import aegis.pipeline.runner as runner
    from aegis.models import RunRequest

    def boom(ctx, clean_df):
        raise RuntimeError("simulated crash in detection")

    monkeypatch.setattr(runner, "_detect", boom)
    app, _, _ = synth()
    res = runner.run(RunRequest(dataset="synth", run_by="qa"), app_settings=app)
    assert res.status == "FAILED_DETECT", res.message
    run_dir = Path(res.run_dir)
    assert read_json_file(run_dir / "run.json")["status"] == "FAILED_DETECT"
    for f in ("stage1_load.json", "stage2_quality.json", "stage2_clean.csv", "execution_log.jsonl"):
        assert (run_dir / f).is_file(), f"{f} missing after a crash in detection"
    assert not (run_dir / "stage4_alerts.json").exists()
    assert "simulated crash" in res.message
