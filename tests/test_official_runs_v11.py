"""SRS §6 on the official runs of 15 December (profile v1.1, D-073). Owner: qa-tester.

Read-only on runs/: only the 3 official run folders named below are read; verify runs on a tmp COPY.
Only aggregated evaluation results are read (counts and per error TYPE), never error positions.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import PROJECT_ROOT

RUNS = PROJECT_ROOT / "runs"
REF = "RUN-20261215-145947-reference-0bb2"
REPLAY = "RUN-20261215-150002-reference-6b69"
TEST = "RUN-20261215-145950-test-4bf3"
ALL = [REF, REPLAY, TEST]

pytestmark = pytest.mark.skipif(not all((RUNS / r).is_dir() for r in ALL), reason="official v1.1 runs not present")


def _j(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _latest_ev(run: Path) -> Path:
    return max(run.glob("evidence_v*"), key=lambda p: int(p.name.split("_v")[1]))


@pytest.mark.parametrize("rid", ALL)
def test_SRS6_official_v11_run_completed_complete_and_verifies(rid, tmp_path) -> None:
    src = RUNS / rid
    run = _j(src / "run.json")
    assert run["status"] == "COMPLETED" and run["profile_version"] == "1.1"
    comp = _j(_latest_ev(src) / "completeness.json")
    assert comp["status"] == "COMPLETE" and comp["pct"] >= 95.0 and comp["missing_required_count"] == 0
    copy = tmp_path / "qa_runs" / rid
    shutil.copytree(src, copy)
    env = dict(os.environ, AEGIS_RUNS_DIR=str(copy.parent), PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, "-m", "aegis", "verify", str(copy), "--json"], cwd=PROJECT_ROOT, env=env,
                       capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert p.returncode == 0, p.stdout + p.stderr
    out = p.stdout[p.stdout.find("{"):]
    assert json.loads(out).get("intact") is True, out[:500]


@pytest.mark.parametrize("rid", [REF, TEST])
def test_SRS6_4_official_v11_alerts_reason_observations_summary(rid) -> None:
    from aegis.config import load_profile
    from aegis.pipeline.explain import forbidden_found, word_count

    prof = load_profile(RUNS / rid / "config_snapshot" / "profile_bis_credit_v1.1.yaml")
    alerts = _j(RUNS / rid / "stage4_alerts.json")["alerts"]
    assert alerts
    for a in alerts:
        assert a["reason_code"] and a["supporting_observations"], a["alert_id"]
        assert word_count(a["summary"]) <= 80, a["alert_id"]
        assert forbidden_found(a["summary"], list(prof.explanation.forbidden_words)) == [], a["alert_id"]
    m5 = [a for a in alerts if a["method"] == "M5"]
    assert m5 and all(a["alert_id"].endswith("-M5") and a["reason_code"] == "UNUSUAL_COMBINATION" for a in m5)
    if rid == REF:
        assert len(alerts) == 65 and len(m5) == 4


def test_SRS6_6_official_v11_replay_identical() -> None:
    rec = _j(RUNS / REF / f"replay_{REPLAY}.json")
    assert rec["ids_identical"] is True and rec["max_score_diff"] <= 1e-9 and rec["same_input"] is True
    assert rec["alerts_original"] == rec["alerts_replay"] == 65
    a = [x["alert_id"] for x in _j(RUNS / REF / "stage4_alerts.json")["alerts"]]
    b = [x["alert_id"] for x in _j(RUNS / REPLAY / "stage4_alerts.json")["alerts"]]
    assert a == b


def test_SRS6_2_official_v11_test_run_frozen_then_evaluated_aggregates_only() -> None:
    assert (RUNS / TEST / "frozen.json").is_file()
    ev = _j(RUNS / TEST / "evaluation.json")
    c = ev["counts"]
    assert c["errors_total"] == 11 and c["errors_found"] >= 9  # target >= 9 of 11
    assert all(t["found"] >= 1 for t in ev["by_error_type"].values()), "an error TYPE was not found"
    assert 0.0 < ev["precision"] <= 1.0 and ev["recall"] == round(c["errors_found"] / c["errors_total"], 4)
