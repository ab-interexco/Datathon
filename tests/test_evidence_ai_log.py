"""AI reviewer log ``ai_suggestions.jsonl`` is append-only in the evidence (decision D-071, D-070).

SRS: NFR-06 (append-only logs may grow, never change), FR-EVD-02 / FR-EVD-10 (manifest, EV-03
verify), FR-EVD-03 (versioned checklist: v1.1 = v1.0 + the AI log), FR-EVD-09 (replay unaffected),
FR-REV-04 (close review builds a new evidence version).

Everything runs on COPIES in tmp folders with a scratch AEGIS_RUNS_DIR (``isolated``). The official
runs in runs/ are only copied (read-only), never written. No AI call is made: the AI log lines are
written by the test in the format of the v1 AI assistant (D-070; removed in v2, D-075: old logs must still verify).
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from conftest import PROJECT_ROOT, read_json_file, sha256_of

AI_LOG = "ai_suggestions.jsonl"
CHECKLIST_V10 = PROJECT_ROOT / "config" / "evidence_checklist_v1.0.yaml"
CHECKLIST_V11 = PROJECT_ROOT / "config" / "evidence_checklist_v1.1.yaml"
CHECKLIST_ACTIVE = PROJECT_ROOT / "config" / "evidence_checklist_v1.2.yaml"   # D-074: v1.1 + model_opinions.jsonl
MODEL_LOG = "model_opinions.jsonl"
OFFICIAL_RUNS = ["RUN-20261214-152919-reference-539c",   # reference (docs/PROGRESS.md)
                 "RUN-20261214-152922-test-592b",        # test (frozen, evaluated)
                 "RUN-20261214-152928-reference-7c3d"]   # replay of the reference


def _yaml(p: Path) -> dict:
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def _copy(src: Path, tmp_path: Path) -> Path:
    dst = tmp_path / "copy" / src.name
    shutil.copytree(src, dst)
    return dst


def _ai_line(run_dir: Path, alert_id: str, n: int) -> str:
    rid = read_json_file(run_dir / "run.json")["run_id"]
    rec = {"type": "suggestion", "suggestion_id": f"AI-20261215-1200{n:02d}-0000{n:04d}", "alert_id": alert_id,
           "run_id": rid, "at": "2026-12-15T12:00:00+01:00", "by": "qa.tester@example.com",
           "provider": "anthropic", "model": "claude-opus-5-5", "ok": True,
           "suggestion": {"suggested_status": "Expected movement", "reason_draft": "Test line", "confidence": "low"}}
    return json.dumps(rec, sort_keys=True) + "\n"


def _append_ai(run_dir: Path, n_lines: int, start: int = 0) -> None:
    alert_id = read_json_file(run_dir / "stage4_alerts.json")["alerts"][0]["alert_id"]
    with open(run_dir / AI_LOG, "a", encoding="utf-8", newline="") as fh:
        for i in range(start, start + n_lines):
            fh.write(_ai_line(run_dir, alert_id, i))


def _decide_and_close(run_dir: Path) -> dict:
    from aegis.pipeline.review import close_review, record_decision

    alert_id = read_json_file(run_dir / "stage4_alerts.json")["alerts"][0]["alert_id"]
    record_decision(run_dir, {"alert_id": alert_id, "status": "False positive", "reviewer_id": "QA",
                              "reason": "Test decision", "feedback_label": "other"})
    return close_review(run_dir)


def _ok_run(run_fixture):
    res, _ = run_fixture
    assert res.status == "COMPLETED", res.message
    return res


def _stable(v: dict) -> dict:
    """verify() result without the fields that depend on time, folder location or later versions."""
    return {k: v[k] for k in ("run_id", "version", "intact", "checked", "ok",
                              "changed", "missing", "appended", "expected_missing", "files", "message")}


# ------------------------------------------------------------------ the versioned settings

def test_checklist_v11_is_v10_plus_ai_log_only() -> None:
    v10, v11 = _yaml(CHECKLIST_V10), _yaml(CHECKLIST_V11)
    assert v10["checklist"]["version"] == "1.0" and v11["checklist"]["version"] == "1.1"
    assert v11["checklist"]["effective_date"] == "2026-12-15"
    assert v10["append_only_files"] == ["execution_log.jsonl", "reviews.jsonl"]   # v1.0 untouched
    assert v11["append_only_files"] == ["execution_log.jsonl", "reviews.jsonl", AI_LOG]
    # nothing else changes: same sections, items, blockers, applicability -> same completion counting
    for k in set(v10) | set(v11):
        if k not in ("checklist", "append_only_files"):
            assert v10.get(k) == v11.get(k), k


def test_app_settings_choose_v11_for_new_runs() -> None:
    """Since D-074 the active checklist is v1.2 (= v1.1 + the model opinion log); v1.1 is unchanged."""
    from aegis.config import load_app_settings

    assert load_app_settings().checklist_path.resolve() == CHECKLIST_ACTIVE.resolve()


def test_ai_log_component_is_review() -> None:
    from aegis.evidence.manifest import component_for

    assert component_for(AI_LOG) == "Review"
    assert component_for("reviews.jsonl") == "Review"


# ------------------------------------------------------------------ new run (checklist v1.1)

def test_new_run_snapshot_is_v11(reference_run) -> None:
    run_dir = Path(_ok_run(reference_run).run_dir)
    snaps = sorted(p.name for p in (run_dir / "config_snapshot").glob("evidence_checklist_*.yaml"))
    assert snaps == [CHECKLIST_ACTIVE.name]
    man = read_json_file(run_dir / "evidence_v1" / "manifest.json")
    assert AI_LOG in man["append_only_files"]


def test_manifest_with_ai_log_stays_intact_after_appends(reference_run, tmp_path, isolated) -> None:
    from aegis.evidence.verify import verify

    run_dir = _copy(Path(_ok_run(reference_run).run_dir), tmp_path)
    _append_ai(run_dir, 2)
    out = _decide_and_close(run_dir)
    assert out["version"] == 2 and out["status"] == "COMPLETE", out["status_reason"]
    man = read_json_file(run_dir / "evidence_v2" / "manifest.json")
    entry = {e["path"]: e for e in man["files"]}[AI_LOG]
    assert entry["status"] == "OK" and entry["sha256"] == sha256_of(run_dir / AI_LOG)
    assert AI_LOG in man["append_only_files"]
    assert man["append_only_sources"] == [f"config_snapshot/{CHECKLIST_ACTIVE.name}"]

    _append_ai(run_dir, 3, start=2)                      # more AI calls after the review was closed
    v = verify(run_dir, version=2)
    assert v["intact"], v["message"]
    assert v["appended"] == [AI_LOG] and not v["changed"] and not v["missing"]

    out3 = _decide_and_close(run_dir)                    # next version: the grown log is consistent
    assert out3["version"] == 3 and out3["status"] == "COMPLETE", out3["status_reason"]
    assert verify(run_dir, version=3)["intact"] and verify(run_dir, version=2)["intact"]


@pytest.mark.parametrize("damage", ["edit_first_line", "truncate", "truncate_then_regrow"])
def test_changed_or_truncated_ai_log_is_an_integrity_problem(reference_run, tmp_path, isolated, damage) -> None:
    from aegis.evidence.verify import verify

    run_dir = _copy(Path(_ok_run(reference_run).run_dir), tmp_path)
    _append_ai(run_dir, 2)
    assert _decide_and_close(run_dir)["version"] == 2
    log = run_dir / AI_LOG
    lines = log.read_bytes().splitlines(keepends=True)
    if damage == "edit_first_line":
        log.write_bytes(lines[0].replace(b"Expected movement", b"Confirmed anomaly") + b"".join(lines[1:]))
        _append_ai(run_dir, 1, start=5)                  # growth does not hide the edit
    elif damage == "truncate":
        log.write_bytes(lines[0])
    else:                                                # drop line 2, then append a new one
        log.write_bytes(lines[0])
        _append_ai(run_dir, 3, start=7)
    v = verify(run_dir, version=2)
    assert not v["intact"] and v["changed"] == [AI_LOG], v
    assert v["message"].startswith("Integrity problem in evidence version 2: 1 file(s) changed")


def test_ai_log_not_append_only_under_v10_manifest_rule(reference_run, tmp_path, isolated) -> None:
    """Shows why v1.1 was needed: with the v1.0 list a grown AI log is reported as changed."""
    from aegis.evidence.manifest import compare_entry, entry_for

    run_dir = _copy(Path(_ok_run(reference_run).run_dir), tmp_path)
    _append_ai(run_dir, 1)
    e = entry_for(run_dir, AI_LOG, None)
    _append_ai(run_dir, 1, start=1)
    assert compare_entry(run_dir, e, _yaml(CHECKLIST_V10)["append_only_files"])["result"] == "CHANGED"
    assert compare_entry(run_dir, e, _yaml(CHECKLIST_V11)["append_only_files"])["result"] == "APPENDED"


# ------------------------------------------------------------------ official runs (copies only)

def _official(run_id: str) -> Path:
    src = PROJECT_ROOT / "runs" / run_id
    if not (src / "evidence_v1" / "manifest.json").is_file():
        pytest.skip(f"official run {run_id} not present in runs/")
    return src


@pytest.mark.parametrize("run_id", OFFICIAL_RUNS)
def test_official_runs_verify_as_before(run_id, tmp_path, isolated) -> None:
    from aegis.evidence.runstate import evidence_versions
    from aegis.evidence.verify import verify

    src = _official(run_id)
    before = {p.relative_to(src).as_posix(): sha256_of(p) for p in src.rglob("*") if p.is_file()}
    run_dir = _copy(src, tmp_path)
    for k in evidence_versions(run_dir):
        man = read_json_file(run_dir / f"evidence_v{k}" / "manifest.json")
        v = verify(run_dir, version=k)
        assert v["intact"] and not v["changed"] and not v["missing"], v["message"]
        assert v["ok"] + len(v["appended"]) == v["checked"]
        if "append_only_sources" not in man:           # built before D-071: own list kept as written
            assert AI_LOG not in man["append_only_files"]
    snaps = sorted(p.name for p in (run_dir / "config_snapshot").glob("evidence_checklist_*.yaml"))
    assert snaps == ["evidence_checklist_v1.0.yaml"]     # official runs keep their saved checklist
    # the real folder was only read
    after = {p.relative_to(src).as_posix(): sha256_of(p) for p in src.rglob("*") if p.is_file()}
    assert after == before


def test_official_run_copy_new_version_accepts_ai_log_growth(tmp_path, isolated) -> None:
    """A run saved with checklist v1.0 (official reference): the next evidence version adds the AI log
    as append-only (sources recorded), its completion counting is unchanged, v1 verifies as before."""
    from aegis.evidence.verify import verify

    run_dir = _copy(_official(OFFICIAL_RUNS[0]), tmp_path)
    v1_before = _stable(verify(run_dir, version=1))
    comp_v1 = read_json_file(run_dir / "evidence_v1" / "completeness.json")
    _append_ai(run_dir, 2)
    out = _decide_and_close(run_dir)
    k = out["version"]
    assert out["status"] == "COMPLETE", out["status_reason"]
    man = read_json_file(run_dir / f"evidence_v{k}" / "manifest.json")
    assert man["checklist_version"] == "1.0"
    assert man["append_only_files"] == ["execution_log.jsonl", "reviews.jsonl", AI_LOG, MODEL_LOG]
    assert man["append_only_sources"] == ["config_snapshot/evidence_checklist_v1.0.yaml",
                                          f"config/{CHECKLIST_ACTIVE.name}"]
    assert {e["path"]: e["component"] for e in man["files"]}[AI_LOG] == "Review"
    comp = read_json_file(run_dir / f"evidence_v{k}" / "completeness.json")
    assert comp["checklist_version"] == comp_v1["checklist_version"] == "1.0"

    _append_ai(run_dir, 2, start=2)
    v = verify(run_dir, version=k)
    assert v["intact"] and v["appended"] == [AI_LOG], v["message"]
    assert _stable(verify(run_dir, version=1)) == v1_before


# ------------------------------------------------------------------ replay unaffected

@pytest.fixture
def replay_here(monkeypatch, isolated):
    import aegis.pipeline.runner as runner

    real_run = runner.run

    def run_tmp(request, *, app_settings=None, now_fn=None):
        return real_run(request, app_settings=app_settings or isolated, now_fn=now_fn)

    monkeypatch.setattr(runner, "run", run_tmp)


@pytest.mark.parametrize("source", ["official_reference", "new_run"])
def test_replay_unaffected_by_ai_log(source, reference_run, tmp_path, replay_here) -> None:
    from aegis.evidence.replay import replay
    from aegis.evidence.verify import verify

    src = _official(OFFICIAL_RUNS[0]) if source == "official_reference" else Path(_ok_run(reference_run).run_dir)
    run_dir = _copy(src, tmp_path)
    _append_ai(run_dir, 2)
    _decide_and_close(run_dir)
    _append_ai(run_dir, 1, start=2)
    out = replay(run_dir, run_by="qa")
    assert out["identical"] and out["ids_identical"], out["message"]
    assert out["max_score_diff"] <= 1e-9 and out["replay_status"] == "COMPLETED"
    new_dir = run_dir.parent / out["replay_run_id"]
    assert not (new_dir / AI_LOG).exists()               # AI output is never part of a replay
    expected = "evidence_checklist_v1.0.yaml" if source == "official_reference" else CHECKLIST_ACTIVE.name
    assert [p.name for p in (new_dir / "config_snapshot").glob("evidence_checklist_*.yaml")] == [expected]
    assert verify(run_dir)["intact"]
