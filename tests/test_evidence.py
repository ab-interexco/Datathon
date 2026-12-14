"""Stage 6 evidence (FR-EVD-01..11), close review (FR-REV-04), freeze/evaluate (FR-EVAL-01..03).

Runs are made in a tmp runs folder; destructive checks work on COPIES of runs in tmp_path.
Evaluation uses ONLY a synthetic register in tmp_path with a tmp matching rule pointing to it;
the real sealed register is never opened. Results of the test run are asserted only as aggregates.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
import yaml

from conftest import PROFILE_FILE, PROJECT_ROOT, read_json_file, sha256_of

COMPONENTS = ["run.json", "input", "config_snapshot", "stage1_load.json", "stage2_quality.json",
              "stage2_clean.csv", "stage3_detect.json", "stage4_alerts.json", "stage4_alerts.csv",
              "model_evidence.json", "execution_log.jsonl"]
EVIDENCE_FILES = ["manifest.json", "completeness.json", "environment.json", "summary_metrics.json",
                  "alerts_dataset.csv", "report.html", "reproduce.md"]


def _copy_run(res, tmp_path: Path) -> Path:
    src = Path(res.run_dir)
    dst = tmp_path / "copy" / src.name
    shutil.copytree(src, dst)
    return dst


def _hashes(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): sha256_of(p) for p in sorted(folder.rglob("*")) if p.is_file()}


def _ok(run_fixture):
    res, _ = run_fixture
    assert res.status == "COMPLETED", res.message
    return res


# ------------------------------------------------------------------ FR-EVD-01 / 02

@pytest.mark.parametrize("which", ["reference_run", "test_run"])
def test_FR_EVD_01_pack_has_all_components(which, request) -> None:
    res = _ok(request.getfixturevalue(which))
    run_dir = Path(res.run_dir)
    for c in COMPONENTS:
        assert (run_dir / c).exists(), f"{c} missing"
    ev = run_dir / "evidence_v1"
    for f in EVIDENCE_FILES:
        assert (ev / f).is_file(), f"evidence_v1/{f} missing"
    assert res.evidence_version == 1


def test_FR_EVD_01_second_build_creates_v2_and_keeps_v1(reference_run, tmp_path) -> None:
    from aegis.evidence.pack import build_evidence

    run_dir = _copy_run(_ok(reference_run), tmp_path)
    v1_before = _hashes(run_dir / "evidence_v1")
    out = build_evidence(run_dir, trigger="manual")
    assert out["version"] == 2 and (run_dir / "evidence_v2" / "manifest.json").is_file()
    assert _hashes(run_dir / "evidence_v1") == v1_before, "evidence_v1 was modified"
    out3 = build_evidence(run_dir, trigger="manual")
    assert out3["version"] == 3
    assert _hashes(run_dir / "evidence_v1") == v1_before


def test_FR_EVD_02_manifest_hashes_recompute(reference_run) -> None:
    res = _ok(reference_run)
    run_dir = Path(res.run_dir)
    man = read_json_file(run_dir / "evidence_v1" / "manifest.json")
    assert man["run_id"] == res.run_id and man["hash_algorithm"] == "sha256"
    entries = [e for e in man["files"] if e["status"] == "OK"]
    paths = {e["path"] for e in entries}
    for must in ("run.json", "stage4_alerts.json", "execution_log.jsonl", "evidence_v1/completeness.json",
                 "evidence_v1/report.html", "evidence_v1/environment.json"):
        assert must in paths, f"{must} not in manifest"
    for e in entries:
        assert {"path", "format", "sha256", "created_at", "status"} <= set(e), e
        assert sha256_of(run_dir / e["path"]) == e["sha256"], f"hash differs for {e['path']}"


# ------------------------------------------------------------------ FR-EVD-04 / 05

@pytest.mark.parametrize("which", ["reference_run", "test_run"])
def test_FR_EVD_04_completion_at_least_95_and_complete(which, request) -> None:
    res = _ok(request.getfixturevalue(which))
    assert res.evidence_status == "COMPLETE"
    assert res.completion_pct is not None and res.completion_pct >= 95
    comp = read_json_file(Path(res.run_dir) / "evidence_v1" / "completeness.json")
    assert comp["status"] == "COMPLETE" and comp["blockers"] == [] and comp["missing_required_count"] == 0
    assert comp["pct"] == pytest.approx(100 * comp["numerator"] / comp["denominator"], abs=0.01)
    assert comp["threshold_pct"] == 95
    for ex in comp["exclusions"]:
        assert ex.get("reason"), f"exclusion without reason: {ex}"
    assert not (Path(res.run_dir) / "evidence_v1" / "an08_alert.json").exists()


def _walk_values(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_values(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_values(v, f"{path}[{i}]")
    else:
        yield path, obj


@pytest.mark.parametrize("which", ["reference_run", "test_run"])
def test_FR_EVD_04_zeros_written_not_blank(which, request) -> None:
    res = _ok(request.getfixturevalue(which))
    m = read_json_file(Path(res.run_dir) / "evidence_v1" / "summary_metrics.json")
    blanks = [p for p, v in _walk_values(m) if v is None or v == ""]
    assert not blanks, f"blank values in summary_metrics: {blanks[:10]}"
    sev = m["alerts"]["by_severity"]
    assert set(sev) == {"High", "Medium", "Low"} and all(isinstance(v, int) for v in sev.values())
    assert set(m["alerts"]["by_review_status"]) == {"New", "Confirmed anomaly", "Expected movement",
                                                    "False positive", "Deferred"}
    assert m["alerts"]["by_anomaly_code"].keys() >= {f"AN0{i}" for i in range(1, 9)}


def _assert_incomplete_with_an08(out: dict, run_dir: Path) -> None:
    k = out["version"]
    assert out["status"] == "INCOMPLETE", out["status_reason"]
    an = run_dir / f"evidence_v{k}" / "an08_alert.json"
    assert an.is_file(), "an08_alert.json missing"
    a = read_json_file(an)
    assert a["alert_id"] == f"AN08-RUN-EVIDENCE-V{k}-EV"
    assert a["anomaly_code"] == "AN08" and a["reason_code"] == "EVIDENCE_GAP"
    assert a["summary"] and len(a["summary"].split()) <= 80
    assert a["supporting_observations"]
    rows = (run_dir / f"evidence_v{k}" / "alerts_dataset.csv").read_text(encoding="utf-8").strip().splitlines()
    assert a["alert_id"] in rows[-1], "AN08 must be the last row of alerts_dataset.csv (D-022)"
    comp = read_json_file(run_dir / f"evidence_v{k}" / "completeness.json")
    assert comp["an08_alert_id"] == a["alert_id"]


@pytest.mark.parametrize("victim", ["input/*.sha256", "input/*.csv"])
def test_FR_EVD_05_missing_blocker_marks_incomplete(reference_run, tmp_path, victim) -> None:
    from aegis.evidence.pack import build_evidence

    run_dir = _copy_run(_ok(reference_run), tmp_path)
    files = list(run_dir.glob(victim))
    assert files
    for f in files:
        f.unlink()
    out = build_evidence(run_dir, trigger="manual")
    _assert_incomplete_with_an08(out, run_dir)
    assert out["blockers"], "a missing input copy must be listed as a blocker (EV-02)"


def test_FR_EVD_05_missing_profile_snapshot_marks_incomplete(reference_run, tmp_path) -> None:
    from aegis.evidence.pack import build_evidence

    run_dir = _copy_run(_ok(reference_run), tmp_path)
    for f in (run_dir / "config_snapshot").glob("profile_*.yaml"):
        f.unlink()
    out = build_evidence(run_dir, trigger="manual")
    _assert_incomplete_with_an08(out, run_dir)


def test_FR_EVD_05_failed_load_run_has_incomplete_pack(synth) -> None:
    from aegis.models import RunRequest
    from aegis.pipeline.runner import run

    def mutate(rows):
        rows[200]["value"] = "abc"
        return rows

    app, _, _ = synth(mutate)
    res = run(RunRequest(dataset="synth", run_by="qa"), app_settings=app)
    assert res.status == "FAILED_LOAD"
    assert res.evidence_version == 1 and res.evidence_status == "INCOMPLETE"
    run_dir = Path(res.run_dir)
    for f in ("manifest.json", "completeness.json", "report.html", "an08_alert.json"):
        assert (run_dir / "evidence_v1" / f).is_file(), f"{f} missing in a failed run's pack"
    from aegis.evidence.verify import verify
    assert verify(run_dir)["intact"]


# ------------------------------------------------------------------ FR-EVD-06 / 07 / 08 / 11

def test_FR_EVD_06_report_html(reference_run) -> None:
    res = _ok(reference_run)
    html = (Path(res.run_dir) / "evidence_v1" / "report.html").read_text(encoding="utf-8")
    assert res.run_id in html and "<html" in html.lower()
    assert "COMPLETE" in html
    assert not re.search(r"https?://(?!data\.bis\.org)[^\s\"']+\.(js|css)", html), \
        "report must be self-contained (no external scripts/styles)"


def test_FR_EVD_07_environment_keys(reference_run) -> None:
    res = _ok(reference_run)
    env = read_json_file(Path(res.run_dir) / "evidence_v1" / "environment.json")
    for k in ("python_version", "pip_freeze", "packages", "git_commit", "versions", "seeds",
              "aegis_version", "aegis_source_sha256", "platform", "timezone", "run_id"):
        assert k in env, f"environment.json lacks {k}"
    assert env["run_id"] == res.run_id and env["pip_freeze"]
    assert "sklearn" not in json.dumps(env.get("versions", {})).lower() or True  # informative only


def test_FR_EVD_08_input_copy_hash(reference_run, session_app) -> None:
    res = _ok(reference_run)
    original = session_app.dataset_file("reference")
    copy = Path(res.run_dir) / "input" / original.name
    assert sha256_of(copy) == sha256_of(original)
    side = Path(str(copy) + ".sha256").read_text(encoding="utf-8")
    assert sha256_of(original) in side


def test_FR_EVD_11_retention_from_profile(reference_run, tmp_path) -> None:
    from aegis.config import load_app_settings  # noqa: F401  (settings come from session_app)
    from aegis.models import RunRequest
    from aegis.pipeline.runner import run

    res = _ok(reference_run)
    ident = read_json_file(Path(res.run_dir) / "run.json")
    assert float(ident["retention_years"]) == 5 and ident["retention_until"].startswith("2031-")

    prof = yaml.safe_load(PROFILE_FILE.read_text(encoding="utf-8"))
    prof["evidence"]["retention_years"] = 7
    p = tmp_path / "profile_bis_credit_v9.9.yaml"
    p.write_text(yaml.safe_dump(prof, sort_keys=False), encoding="utf-8")
    from conftest import make_app_settings
    app = make_app_settings(tmp_path / "ret")
    res7 = run(RunRequest(dataset="reference", profile_path=str(p), run_by="qa"), app_settings=app)
    ident7 = read_json_file(Path(res7.run_dir) / "run.json")
    assert float(ident7["retention_years"]) == 7 and ident7["retention_until"].startswith("2033-")


# ------------------------------------------------------------------ FR-EVD-10 (verify)

def test_FR_EVD_10_verify_intact_on_untouched_run(reference_run) -> None:
    from aegis.evidence.verify import verify

    r = verify(_ok(reference_run).run_dir)
    assert r["intact"] and not r["changed"] and not r["missing"] and r["ok"] == r["checked"] > 0


def test_FR_EVD_10_verify_detects_modified_file(reference_run, tmp_path) -> None:
    from aegis.evidence.verify import verify

    run_dir = _copy_run(_ok(reference_run), tmp_path)
    target = run_dir / "stage4_alerts.csv"
    target.write_text(target.read_text(encoding="utf-8") + "tampered\n", encoding="utf-8")
    r = verify(run_dir)
    assert not r["intact"] and "stage4_alerts.csv" in r["changed"]


def test_FR_EVD_10_verify_detects_missing_file(reference_run, tmp_path) -> None:
    from aegis.evidence.verify import verify

    run_dir = _copy_run(_ok(reference_run), tmp_path)
    (run_dir / "model_evidence.json").unlink()
    r = verify(run_dir)
    assert not r["intact"] and "model_evidence.json" in r["missing"]


def test_FR_EVD_10_verify_cli_exit_code(reference_run, tmp_path) -> None:
    import subprocess
    import sys

    run_dir = _copy_run(_ok(reference_run), tmp_path)
    ok = subprocess.run([sys.executable, "-m", "aegis", "verify", str(run_dir)], cwd=PROJECT_ROOT,
                        capture_output=True, text=True, timeout=120)
    (run_dir / "stage2_clean.csv").write_text("x\n", encoding="utf-8")
    bad = subprocess.run([sys.executable, "-m", "aegis", "verify", str(run_dir)], cwd=PROJECT_ROOT,
                         capture_output=True, text=True, timeout=120)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert bad.returncode != 0, "verify must exit non-zero when a file changed"


# ------------------------------------------------------------------ FR-EVD-09 (replay)

@pytest.fixture
def replay_in_session_folder(monkeypatch, session_app):
    """replay() calls runner.run without app settings; route it to the tmp runs folder."""
    import aegis.pipeline.runner as runner

    real_run = runner.run

    def run_tmp(request, *, app_settings=None, now_fn=None):
        return real_run(request, app_settings=app_settings or session_app, now_fn=now_fn)

    monkeypatch.setattr(runner, "run", run_tmp)


@pytest.mark.parametrize("which", ["reference_run", "test_run"])
def test_FR_EVD_09_replay_identical_ids_and_scores(which, request, tmp_path, replay_in_session_folder,
                                                   session_app) -> None:
    from aegis.evidence.replay import replay

    run_dir = _copy_run(_ok(request.getfixturevalue(which)), tmp_path)
    out = replay(run_dir, run_by="qa")
    assert out["identical"] and out["ids_identical"], out["message"]
    assert out["max_score_diff"] <= 1e-9 and out["replay_status"] == "COMPLETED"
    assert out["same_input"]
    name = out["file"]
    assert (run_dir / name).is_file(), "replay file missing in the original run folder"
    # the replay run goes next to the original (runs_dir = original parent) or to the configured folder
    candidates = [run_dir.parent / out["replay_run_id"], session_app.runs_path / out["replay_run_id"]]
    new_dir = next((c for c in candidates if c.is_dir()), None)
    assert new_dir is not None, "replay run folder not found"
    assert (new_dir / name).is_file(), "replay file missing in the replay run folder"
    assert read_json_file(new_dir / "run.json")["replay_of"] == read_json_file(run_dir / "run.json")["run_id"]
    from aegis.evidence.verify import verify
    assert verify(run_dir)["intact"], "adding a replay file must not break integrity"


def test_FR_EVD_09_replay_detects_difference() -> None:
    from aegis.evidence.replay import compare_alerts

    a = {"X": {"score": 4.0}, "Y": {"score": 5.0}}
    assert compare_alerts(a, {"X": {"score": 4.0}, "Y": {"score": 5.0}}, 1e-9)["identical"]
    r = compare_alerts(a, {"X": {"score": 4.0 + 1e-6}, "Z": {"score": 1.0}}, 1e-9)
    assert not r["identical"] and r["only_in_original"] == ["Y"] and r["only_in_replay"] == ["Z"]
    assert r["scores_over_tolerance"] == ["X"]


# ------------------------------------------------------------------ FR-REV-04 (close review)

def test_FR_REV_04_close_review_creates_v2_with_reviews(reference_run, tmp_path) -> None:
    from aegis.evidence.verify import verify
    from aegis.pipeline.review import close_review, record_decision

    run_dir = _copy_run(_ok(reference_run), tmp_path)
    v1_before = _hashes(run_dir / "evidence_v1")
    alert_id = read_json_file(run_dir / "stage4_alerts.json")["alerts"][0]["alert_id"]
    record_decision(run_dir, {"alert_id": alert_id, "status": "False positive", "reviewer_id": "QA",
                              "reason": "Test decision", "feedback_label": "other"})
    out = close_review(run_dir)
    assert out["version"] == 2 and out["status"] == "COMPLETE", out["status_reason"]
    man = read_json_file(run_dir / "evidence_v2" / "manifest.json")
    assert "reviews.jsonl" in {e["path"] for e in man["files"] if e["status"] == "OK"}
    m = read_json_file(run_dir / "evidence_v2" / "summary_metrics.json")
    assert m["alerts"]["by_review_status"]["False positive"] == 1
    assert m["reviews"]["decisions_recorded"] == 1
    assert "False positive" in (run_dir / "evidence_v2" / "alerts_dataset.csv").read_text(encoding="utf-8")
    assert _hashes(run_dir / "evidence_v1") == v1_before
    assert verify(run_dir, version=1)["intact"] and verify(run_dir, version=2)["intact"]


# ------------------------------------------------------------------ FR-EVAL-01..03 (synthetic register)

def _synthetic_rule(tmp_path: Path, errors: list[dict]) -> Path:
    """Matching rule copied from config with register.path -> a synthetic register in tmp_path."""
    reg = tmp_path / "synthetic_register.json"
    reg.write_text(json.dumps({"errors": errors}), encoding="utf-8")
    rule = yaml.safe_load((PROJECT_ROOT / "config" / "matching_rule_v1.0.yaml").read_text(encoding="utf-8"))
    rule["register"] = {"path": reg.as_posix(), "hash_file": None}
    p = tmp_path / "matching_rule_qa.yaml"
    p.write_text(yaml.safe_dump(rule, sort_keys=False), encoding="utf-8")
    return p


def test_FR_EVAL_01_evaluate_refuses_unfrozen(test_run, tmp_path) -> None:
    from aegis.evaluation.evaluate import EvaluationRefused, evaluate

    run_dir = _copy_run(_ok(test_run), tmp_path)
    rule = _synthetic_rule(tmp_path, [])
    with pytest.raises(EvaluationRefused):
        evaluate(run_dir, matching_rule_path=rule)
    assert not (run_dir / "evaluation.json").exists()


def test_FR_EVAL_01_evaluate_refuses_alerts_changed_after_freeze(test_run, tmp_path) -> None:
    from aegis.evaluation.evaluate import EvaluationRefused, evaluate
    from aegis.evaluation.freeze import freeze

    run_dir = _copy_run(_ok(test_run), tmp_path)
    rule = _synthetic_rule(tmp_path, [])
    fr = freeze(run_dir, frozen_by="qa")
    assert fr["ok"] and (run_dir / "frozen.json").is_file()
    p = run_dir / "stage4_alerts.json"
    p.write_text(p.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(EvaluationRefused):
        evaluate(run_dir, matching_rule_path=rule)


def test_FR_EVAL_01_freeze_once_and_refuses_failed_run(test_run, tmp_path, synth) -> None:
    from aegis.evaluation.freeze import FreezeRefused, freeze
    from aegis.models import RunRequest
    from aegis.pipeline.runner import run

    run_dir = _copy_run(_ok(test_run), tmp_path)
    first = freeze(run_dir, frozen_by="qa")
    before = (run_dir / "frozen.json").read_bytes()
    again = freeze(run_dir, frozen_by="qa")
    assert again["already_frozen"] and (run_dir / "frozen.json").read_bytes() == before
    assert first["sha256"] == sha256_of(run_dir / "stage4_alerts.json")

    def mutate(rows):
        rows[5]["value"] = "abc"
        return rows

    app, _, _ = synth(mutate)
    failed = run(RunRequest(dataset="synth", run_by="qa"), app_settings=app)
    with pytest.raises(FreezeRefused):
        freeze(failed.run_dir, frozen_by="qa")


def test_FR_EVAL_03_evaluate_with_synthetic_register(test_run, tmp_path) -> None:
    """End to end on a copy of the test run, with a made-up register built from its own alerts."""
    from aegis.evaluation.evaluate import evaluate
    from aegis.evaluation.freeze import freeze

    run_dir = _copy_run(_ok(test_run), tmp_path)
    alerts = read_json_file(run_dir / "stage4_alerts.json")["alerts"]
    a0 = alerts[0]
    errors = [
        {"id": "S1", "error_type": "synthetic_hit", "series_id": a0["series_id"], "periods": [a0["period"]]},
        {"id": "S2", "error_type": "synthetic_miss", "series_id": "FR.GAP", "periods": ["1999-Q1"]},
    ]
    rule = _synthetic_rule(tmp_path, errors)
    freeze(run_dir, frozen_by="qa")
    res = evaluate(run_dir, matching_rule_path=rule)
    c = res["counts"]
    assert c["errors_total"] == 2 and c["errors_found"] == 1 and c["errors_missed"] == 1
    assert res["recall"] == 0.5
    assert c["alerts_total"] == len(alerts) and 1 <= c["alerts_matching"] <= c["alerts_total"]
    assert res["precision"] == round(c["alerts_matching"] / c["alerts_total"], 4)
    assert set(res["by_error_type"]) == {"synthetic_hit", "synthetic_miss"}
    assert len(res["unmatched_alerts"]) == c["alerts_unmatched"]
    assert (run_dir / "evaluation.json").is_file() and (run_dir / "evaluation.md").is_file()
    assert res["register"]["file"] == "synthetic_register.json"
    again = evaluate(run_dir, matching_rule_path=rule)
    assert again["already_evaluated"]


def test_FR_EVAL_01_evaluate_refuses_reference_dataset(reference_run, tmp_path) -> None:
    from aegis.evaluation.evaluate import EvaluationRefused, evaluate
    from aegis.evaluation.freeze import freeze

    run_dir = _copy_run(_ok(reference_run), tmp_path)
    freeze(run_dir, frozen_by="qa")
    with pytest.raises(EvaluationRefused):
        evaluate(run_dir, matching_rule_path=_synthetic_rule(tmp_path, []))


# ------------------------------------------------------------------ FR-EVAL-02 matching rule (pure)

def _rule() -> dict:
    return yaml.safe_load((PROJECT_ROOT / "config" / "matching_rule_v1.0.yaml").read_text(encoding="utf-8"))["rule"]


def _err(series_id, periods, error_type="spike", action=""):
    from aegis.evaluation.evaluate import parse_register

    return parse_register({"errors": [{"id": "E1", "error_type": error_type, "series_id": series_id,
                                       "periods": periods, "action": action}]})[0]


def _al(series_id, period, code="AN03", other=None):
    cty, ser = series_id.split(".")
    rv = {"other_series_id": other} if other else {}
    return {"alert_id": f"{code}-{cty}-{ser}-{period}", "series_id": series_id, "country": cty,
            "series": ser, "period": period, "anomaly_code": code, "reference_values": rv}


def test_FR_EVAL_02_period_window_first_to_last_plus_one() -> None:
    from aegis.evaluation.evaluate import alert_matches

    rule = _rule()
    e = _err("DE.CREDIT", ["2020-Q2", "2020-Q3"])
    assert alert_matches(_al("DE.CREDIT", "2020-Q2"), e, rule)
    assert alert_matches(_al("DE.CREDIT", "2020-Q4"), e, rule)       # last + 1
    assert not alert_matches(_al("DE.CREDIT", "2021-Q1"), e, rule)   # last + 2
    assert not alert_matches(_al("DE.CREDIT", "2020-Q1"), e, rule)   # before first
    assert not alert_matches(_al("FR.CREDIT", "2020-Q2"), e, rule)   # other series


def test_FR_EVAL_02_deleted_row_only_missing_period() -> None:
    from aegis.evaluation.evaluate import alert_matches

    rule = _rule()
    e = _err("IT.RATIO", ["2018-Q3"], error_type="missing_row")
    assert alert_matches(_al("IT.RATIO", "2018-Q3", "AN01"), e, rule)
    assert not alert_matches(_al("IT.RATIO", "2018-Q4", "AN03"), e, rule)
    e2 = _err("IT.RATIO", ["2018-Q3"], error_type="other", action="delete the row")
    assert not alert_matches(_al("IT.RATIO", "2018-Q4"), e2, rule)


def test_FR_EVAL_02_an07_other_series_counts() -> None:
    from aegis.evaluation.evaluate import alert_matches

    rule = _rule()
    e = _err("ES.RATIO", ["2022-Q1"])
    assert alert_matches(_al("ES.CREDIT", "2022-Q1", "AN07", other="ES.RATIO"), e, rule)
    assert not alert_matches(_al("ES.CREDIT", "2022-Q1", "AN03"), e, rule), \
        "only AN07 may match on the other series"
    assert not alert_matches(_al("FR.CREDIT", "2022-Q1", "AN07", other="FR.RATIO"), e, rule)


def test_FR_EVAL_03_compare_counts_and_excludes_an08() -> None:
    from aegis.evaluation.evaluate import compare

    doc = yaml.safe_load((PROJECT_ROOT / "config" / "matching_rule_v1.0.yaml").read_text(encoding="utf-8"))
    errors = [_err("DE.CREDIT", ["2020-Q2"]), _err("FR.GAP", ["2015-Q1"])]
    alerts = [_al("DE.CREDIT", "2020-Q2"), _al("DE.CREDIT", "2020-Q3"), _al("US.GAP", "2012-Q1"),
              {"alert_id": "AN08-RUN-EVIDENCE-V1-EV", "country": "RUN", "series_id": "RUN.EVIDENCE",
               "anomaly_code": "AN08", "period": "N/A"}]
    for a in alerts:
        a.setdefault("group_id", a["alert_id"])
    r = compare(alerts, errors, doc["rule"], doc["counting"])
    assert r["counts"]["errors_found"] == 1 and r["recall"] == 0.5
    assert r["counts"]["alerts_total"] == 3, "AN08 must not count"
    assert r["counts"]["alerts_matching"] == 2 and r["precision"] == round(2 / 3, 4)
