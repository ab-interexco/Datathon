"""Runner end to end (NFR-02/03/04, FR-DET-10, FR-EVD-11/12) and run reading (runs.py)."""
from __future__ import annotations

from pathlib import Path

import pytest

from conftest import read_json_file

RUN_FILES = ["run.json", "execution_log.jsonl", "stage1_load.json", "stage2_quality.json",
             "stage2_clean.csv", "stage3_detect.json", "model_evidence.json", "stage4_alerts.json",
             "stage4_alerts.csv"]


def _alerts(res) -> dict[str, dict]:
    data = read_json_file(Path(res.run_dir) / "stage4_alerts.json")
    return {a["alert_id"]: a for a in data["alerts"]}


@pytest.mark.parametrize("which", ["reference_run", "test_run"])
def test_FR_LOAD_01_end_to_end_run_completes(which, request) -> None:
    res, _ = request.getfixturevalue(which)
    assert res.status == "COMPLETED", res.message
    assert res.rows_loaded == 1188
    run_dir = Path(res.run_dir)
    for f in RUN_FILES:
        assert (run_dir / f).is_file(), f"{f} missing"
    assert (run_dir / "config_snapshot").is_dir() and (run_dir / "input").is_dir()
    ident = read_json_file(run_dir / "run.json")
    assert ident["status"] == "COMPLETED" and ident["run_id"] == res.run_id and ident.get("ended_at")
    assert res.alerts_total == len(_alerts(res))
    assert sum(res.alerts_by_severity.values()) == res.alerts_total


def test_FR_LOAD_01_runs_go_to_configured_runs_folder(reference_run, session_app) -> None:
    res, _ = reference_run
    assert Path(res.run_dir).parent == session_app.runs_path


def test_FR_DET_10_determinism_two_reference_runs(reference_run, reference_run_2) -> None:
    a1, a2 = _alerts(reference_run[0]), _alerts(reference_run_2[0])
    assert reference_run[0].run_id != reference_run_2[0].run_id
    assert set(a1) == set(a2), "alert ids differ between two runs of the same input"
    worst = 0.0
    for aid in a1:
        s1, s2 = a1[aid]["score"], a2[aid]["score"]
        assert (s1 is None) == (s2 is None), aid
        if s1 is not None:
            worst = max(worst, abs(float(s1) - float(s2)))
        assert a1[aid]["rank"] == a2[aid]["rank"], aid
        assert a1[aid]["summary"] == a2[aid]["summary"], aid
    assert worst <= 1e-9, f"score difference {worst}"


def test_NFR_04_reference_run_under_60_seconds(reference_run) -> None:
    _, seconds = reference_run
    assert seconds < 60, f"reference run took {seconds:.1f} s"


def test_NFR_runs_list_and_load(reference_run, session_app) -> None:
    from aegis.pipeline.runs import list_runs, load_run

    res, _ = reference_run
    listed = {r["run_id"]: r for r in list_runs(session_app.runs_path)}
    assert res.run_id in listed
    row = listed[res.run_id]
    assert {"run_id", "started_at", "dataset", "status", "completion_pct", "evidence_status",
            "alerts_total"} <= set(row)
    assert row["status"] == "COMPLETED" and row["dataset"] == "reference"
    assert row["alerts_total"] == res.alerts_total

    loaded = load_run(res.run_dir)
    keys = {"identity", "stage1", "stage2", "stage3", "alerts", "groups", "reviews", "current_status",
            "evidence_versions", "frozen", "evaluation", "replays"}
    assert keys <= set(loaded), f"missing keys {sorted(keys - set(loaded))}"
    assert loaded["identity"]["run_id"] == res.run_id
    assert set(loaded["current_status"].values()) <= {"New"}


def test_NFR_load_run_missing_files_give_none(tmp_path: Path) -> None:
    from aegis.pipeline.runs import load_run

    d = tmp_path / "RUN-20261214-150000-qa-ffff"
    d.mkdir()
    loaded = load_run(d)  # must not raise
    assert loaded["stage1"] is None and loaded["alerts"] in (None, [])
