"""Phase 2 end-to-end tests: SRS section 6 items 1-7 + governance + reviewer-time + CLI refusals.

Everything runs in a tmp app-settings / runs folder selected with AEGIS_APP_SETTINGS and AEGIS_RUNS_DIR
(qa D-03 fix). Governance and reviewer-time use tmp settings files with tmp storage folders.
SAFETY: evaluate() only ever runs with a synthetic register (tmp matching rule); the CLI `evaluate`
command is only called where it must refuse BEFORE reading any matching rule (unfrozen run, alerts
changed after freeze). The UI "Open error register and compare" button is never clicked.
"""
from __future__ import annotations

import json
import os
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from conftest import PROJECT_ROOT, make_app_settings, read_json_file, sha256_of

APP = PROJECT_ROOT / "app"
UI_TIMEOUT = 240


# ------------------------------------------------------------------ module environment + CLI helper

@pytest.fixture(scope="module")
def e2e(tmp_path_factory):
    """Tmp app settings + runs folder, exported through the D-03 environment variables."""
    root = tmp_path_factory.mktemp("e2e")
    app = make_app_settings(root)
    mp = pytest.MonkeyPatch()
    mp.setenv("AEGIS_APP_SETTINGS", str(app.source_path))
    mp.setenv("AEGIS_RUNS_DIR", str(app.runs_path))
    yield {"app": app, "root": root, "runs": Path(app.runs_path)}
    mp.undo()


def cli(*args: str, timeout: int = 300) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, "-m", "aegis", *args], cwd=PROJECT_ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)


def _json_out(proc: subprocess.CompletedProcess):
    out = proc.stdout
    start = min([i for i in (out.find("{"), out.find("[")) if i >= 0])
    return json.loads(out[start:])


@pytest.fixture(scope="module")
def cli_runs(e2e):
    """§6.1 from the CLI: `python -m aegis run --dataset reference|test --json`."""
    out = {}
    for ds in ("reference", "test"):
        p = cli("run", "--dataset", ds, "--run-by", "qa-cli", "--json")
        assert p.returncode == 0, p.stdout + p.stderr
        res = _json_out(p)
        out[ds] = res
        assert Path(res["run_dir"]).parent == e2e["runs"], "CLI ignored AEGIS_APP_SETTINGS/AEGIS_RUNS_DIR"
    return out


# ------------------------------------------------------------------ §6.1 CLI

@pytest.mark.parametrize("ds", ["reference", "test"])
def test_SRS6_1_cli_run_completed_with_complete_evidence(ds, cli_runs) -> None:
    r = cli_runs[ds]
    assert r["status"] == "COMPLETED" and r["rows_loaded"] == 1188
    assert r["evidence_status"] == "COMPLETE" and r["completion_pct"] >= 95
    assert r["alerts_total"] > 0


def test_SRS6_1_cli_list_and_verify(cli_runs) -> None:
    p = cli("list", "--json")
    assert p.returncode == 0, p.stderr
    ids = {r["run_id"] for r in json.loads(p.stdout)}
    assert {cli_runs["reference"]["run_id"], cli_runs["test"]["run_id"]} <= ids
    for ds in ("reference", "test"):
        v = cli("verify", cli_runs[ds]["run_id"], "--json")
        assert v.returncode == 0, v.stdout + v.stderr
        assert _json_out(v)["intact"] is True


@pytest.mark.parametrize("ds", ["reference", "test"])
def test_SRS6_6_cli_replay_identical(ds, cli_runs, e2e) -> None:
    p = cli("replay", cli_runs[ds]["run_id"], "--json")
    assert p.returncode == 0, p.stdout + p.stderr
    r = _json_out(p)
    assert r["identical"] and r["ids_identical"] and r["max_score_diff"] <= 1e-9
    assert (e2e["runs"] / r["replay_run_id"]).is_dir()
    assert (Path(cli_runs[ds]["run_dir"]) / r["file"]).is_file()


# ------------------------------------------------------------------ §6.4 / §6.5 on the CLI runs

@pytest.mark.parametrize("ds", ["reference", "test"])
def test_SRS6_4_every_alert_reason_code_observations_80_words(ds, cli_runs) -> None:
    """Summary of FR-EXP-01..05 on the official-style runs (detailed tests: test_pipeline_explain.py)."""
    from aegis.config import load_profile

    run_dir = Path(cli_runs[ds]["run_dir"])
    prof = load_profile(next((run_dir / "config_snapshot").glob("profile_*.yaml")))
    alerts = read_json_file(run_dir / "stage4_alerts.json")["alerts"]
    n = len(alerts)
    with_reason = sum(1 for a in alerts if a.get("reason_code"))
    with_obs = sum(1 for a in alerts if a.get("supporting_observations"))
    short = sum(1 for a in alerts if len(a["summary"].split()) <= prof.explanation.max_words)
    complete = sum(1 for a in alerts if a.get("explanation_status") == "COMPLETE")
    assert n and with_reason == with_obs == short == complete == n, (n, with_reason, with_obs, short, complete)


@pytest.mark.parametrize("ds", ["reference", "test"])
def test_SRS6_5_completion_and_complete_rule(ds, cli_runs) -> None:
    comp = read_json_file(Path(cli_runs[ds]["run_dir"]) / "evidence_v1" / "completeness.json")
    assert comp["pct"] >= 95 and comp["status"] == "COMPLETE"
    assert comp["missing_required_count"] == 0 and comp["blockers"] == []


# ------------------------------------------------------------------ §6.2 mechanics (synthetic register)

def _synthetic_rule(folder: Path, errors: list[dict]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    reg = folder / "synthetic_register.json"
    reg.write_text(json.dumps({"errors": errors}), encoding="utf-8")
    rule = yaml.safe_load((PROJECT_ROOT / "config" / "matching_rule_v1.0.yaml").read_text(encoding="utf-8"))
    rule["register"] = {"path": reg.as_posix(), "hash_file": None}
    p = folder / "matching_rule_qa.yaml"
    p.write_text(yaml.safe_dump(rule, sort_keys=False), encoding="utf-8")
    return p


def _copy(run_dir: str | Path, dst_root: Path) -> Path:
    src = Path(run_dir)
    dst = dst_root / src.name
    shutil.copytree(src, dst)
    return dst


def test_SRS6_2_freeze_then_evaluate_mechanics(cli_runs, tmp_path) -> None:
    from aegis.evaluation.evaluate import EvaluationRefused, evaluate

    run_dir = _copy(cli_runs["test"]["run_dir"], tmp_path / "copies")
    alerts = read_json_file(run_dir / "stage4_alerts.json")["alerts"]
    rule = _synthetic_rule(tmp_path / "rule", [
        {"id": "S1", "error_type": "synthetic_a", "series_id": alerts[0]["series_id"], "periods": [alerts[0]["period"]]},
        {"id": "S2", "error_type": "synthetic_b", "series_id": "US.GAP", "periods": ["1999-Q1"]},
    ])
    with pytest.raises(EvaluationRefused):
        evaluate(run_dir, matching_rule_path=rule)                    # refused before freeze
    fr = cli("freeze", str(run_dir), "--json")                        # freeze from the CLI
    assert fr.returncode == 0, fr.stdout + fr.stderr
    res = evaluate(run_dir, matching_rule_path=rule)
    c = res["counts"]
    assert (c["errors_found"], c["errors_missed"], c["errors_total"]) == (1, 1, 2)
    assert res["recall"] == 0.5 and 0 < res["precision"] <= 1
    assert res["register"]["file"] == "synthetic_register.json"
    md = (run_dir / "evaluation.md").read_text(encoding="utf-8")
    assert "precision" in md.lower() and "recall" in md.lower()


# ------------------------------------------------------------------ CLI refusal paths (plain message)

def _plain_failure(p: subprocess.CompletedProcess) -> None:
    assert p.returncode != 0, p.stdout
    assert "Traceback" not in p.stderr + p.stdout
    assert p.stderr.strip() or p.stdout.strip()


def test_CLI_evaluate_refused_before_freeze(cli_runs, tmp_path) -> None:
    run_dir = _copy(cli_runs["test"]["run_dir"], tmp_path / "c1")
    p = cli("evaluate", str(run_dir))
    _plain_failure(p)
    assert "freeze" in (p.stderr + p.stdout).lower()
    assert not (run_dir / "evaluation.json").exists()


def test_CLI_evaluate_refused_after_alerts_changed(cli_runs, tmp_path) -> None:
    run_dir = _copy(cli_runs["test"]["run_dir"], tmp_path / "c2")
    assert cli("freeze", str(run_dir)).returncode == 0
    f = run_dir / "stage4_alerts.json"
    f.write_text(f.read_text(encoding="utf-8") + " ", encoding="utf-8")
    p = cli("evaluate", str(run_dir))
    _plain_failure(p)
    assert "changed" in (p.stderr + p.stdout).lower()
    assert not (run_dir / "evaluation.json").exists()


def test_CLI_freeze_refused_on_failed_run_and_unknown_run(synth, tmp_path) -> None:
    from aegis.models import RunRequest
    from aegis.pipeline.runner import run

    def mutate(rows):
        rows[3]["value"] = "abc"
        return rows

    app, _, _ = synth(mutate)
    failed = run(RunRequest(dataset="synth", run_by="qa"), app_settings=app)
    _plain_failure(cli("freeze", failed.run_dir))
    _plain_failure(cli("freeze", "RUN-20000101-000000-test-0000"))
    _plain_failure(cli("verify", "RUN-20000101-000000-test-0000"))


# ------------------------------------------------------------------ §6.1 and §6.7 from the UI

@pytest.fixture
def ui(e2e):
    import streamlit as st

    st_testing = pytest.importorskip("streamlit.testing.v1")
    if str(APP) not in sys.path:
        sys.path.insert(0, str(APP))
    st.cache_resource.clear()
    st.cache_data.clear()

    def page(name: str, state: dict | None = None):
        at = st_testing.AppTest.from_file(str(APP / name), default_timeout=UI_TIMEOUT)
        for k, v in (state or {}).items():
            at.session_state[k] = v
        at.run()
        assert not at.exception, "; ".join(str(e.value) for e in at.exception)
        return at

    yield page
    st.cache_resource.clear()
    st.cache_data.clear()


@pytest.mark.parametrize("ds", ["reference", "test"])
def test_SRS6_1_ui_run_button_creates_completed_run(ds, ui, e2e) -> None:
    before = {p.name for p in e2e["runs"].iterdir()} if e2e["runs"].exists() else set()
    at = ui("Home.py", {"aegis_role": "Production analyst"})
    at.radio[0].set_value(ds)
    run_by = next(t for t in at.text_input if "Run by" in str(t.label))
    run_by.set_value("qa-ui")
    next(b for b in at.button if "Run AEGIS" in str(b.label)).click()
    at.run()
    assert not at.exception, "; ".join(str(e.value) for e in at.exception)
    new = [p for p in e2e["runs"].iterdir() if p.name not in before and p.name.startswith("RUN-")]
    assert len(new) == 1, [p.name for p in new]
    ident = read_json_file(new[0] / "run.json")
    assert ident["status"] == "COMPLETED" and ident["dataset"] == ds and ident["run_by"] == "qa-ui"
    comp = read_json_file(new[0] / "evidence_v1" / "completeness.json")
    assert comp["status"] == "COMPLETE" and comp["pct"] >= 95


def test_SRS6_7_ui_review_decision_then_close_review(ui, e2e) -> None:
    from aegis.evidence.verify import verify
    from aegis.models import RunRequest
    from aegis.pipeline.runner import run

    res = run(RunRequest(dataset="reference", run_by="qa"))  # default settings = env -> tmp runs
    run_dir = Path(res.run_dir)
    assert run_dir.parent == e2e["runs"] and res.status == "COMPLETED"
    v1 = {p.name: sha256_of(p) for p in (run_dir / "evidence_v1").iterdir()}

    at = ui("pages/2_Review.py", {"aegis_selected_run": res.run_id, "aegis_role": "Business reviewer"})
    aid = at.selectbox(key="rv_pick").value
    at.radio(key=f"rv_{aid}_status").set_value("Expected movement")
    at.run()
    at.text_input(key=f"rv_{aid}_reviewer_id").set_value("QA reviewer")
    at.text_area(key=f"rv_{aid}_reason").set_value("Matches the published central bank release.")
    at.text_area(key=f"rv_{aid}_why_valid").set_value("Known reclassification announced by the source.")
    at.button(key=f"rv_save_{aid}").click()
    at.run()
    assert not at.exception
    assert not at.error, [str(e.value) for e in at.error]
    rows = [json.loads(x) for x in (run_dir / "reviews.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(rows) == 1 and rows[0]["alert_id"] == aid and rows[0]["version"] == 1
    assert rows[0]["status"] == "Expected movement" and rows[0]["why_valid"] and rows[0]["decided_at"]

    at.button(key="close_review").click()
    at.run()
    assert not at.exception
    assert not at.error, [str(e.value) for e in at.error]
    ev2 = run_dir / "evidence_v2"
    assert (ev2 / "manifest.json").is_file(), "Close review did not create evidence_v2"
    comp = read_json_file(ev2 / "completeness.json")
    assert comp["status"] == "COMPLETE" and comp["pct"] >= 95
    man = read_json_file(ev2 / "manifest.json")
    assert "reviews.jsonl" in {e["path"] for e in man["files"] if e["status"] == "OK"}
    assert {p.name: sha256_of(p) for p in (run_dir / "evidence_v1").iterdir()} == v1, "evidence_v1 changed"
    assert verify(run_dir, version=1)["intact"] and verify(run_dir, version=2)["intact"]


# ------------------------------------------------------------------ governance (FR-GOV-03)

@pytest.fixture
def gov(tmp_path, e2e):
    store = tmp_path / "gov_store"
    data = yaml.safe_load((PROJECT_ROOT / "config" / "governance_v1.0.yaml").read_text(encoding="utf-8"))
    data["governance"]["storage_dir"] = store.as_posix()
    settings = tmp_path / "governance_qa.yaml"
    settings.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    prof_dir = tmp_path / "profiles"
    prof_dir.mkdir()
    prof = prof_dir / "profile_bis_credit_v1.0.yaml"
    shutil.copyfile(PROJECT_ROOT / "config" / "profile_bis_credit_v1.0.yaml", prof)
    return {"settings": settings, "store": store, "profile": prof, "dir": prof_dir}


def test_FR_GOV_03_change_creates_new_version(gov, e2e) -> None:
    from aegis.config import load_profile
    from aegis.governance.change import active_profile, change, load_settings

    real_cfg = {p.name: sha256_of(p) for p in (PROJECT_ROOT / "config").glob("profile_*.yaml")}
    before = sha256_of(gov["profile"])
    rec = change("detection.robust_z.threshold", "3.6", requested_by="qa", reason="QA governance test",
                 profile_path=gov["profile"], settings_path=gov["settings"])
    new = Path(rec["new_file"]) if Path(rec["new_file"]).is_absolute() else PROJECT_ROOT / rec["new_file"]
    assert new.parent == gov["dir"] and new.is_file() and new.name != gov["profile"].name
    assert sha256_of(gov["profile"]) == before, "the old profile version was edited"
    p_new = load_profile(new)
    assert p_new.detection.robust_z.threshold == 3.6 and p_new.version.startswith("1.") and p_new.version != "1.0"
    assert rec["old_value"] == 3.5 and rec["new_value"] == 3.6 and rec["old_version"] == "1.0"
    log = [json.loads(x) for x in (gov["store"] / "change_log.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(log) == 1 and log[0]["change_id"] == rec["change_id"]
    nr = rec["non_regression"]
    assert nr["result"] == "PASS", nr
    for k in ("baseline", "candidate"):
        assert (e2e["runs"] / nr[k]["run_id"]).is_dir(), "non-regression runs must go to the configured runs folder"
    assert rec["activated"] is True
    act = active_profile(load_settings(gov["settings"]))
    assert Path(act["path"]).name == new.name and act["version"] == p_new.version
    assert (gov["store"] / "archive" / gov["profile"].name).is_file()
    assert {p.name: sha256_of(p) for p in (PROJECT_ROOT / "config").glob("profile_*.yaml")} == real_cfg, \
        "the real config/ profiles must not change"


@pytest.mark.parametrize("param,value,why", [
    ("detection.robust_z.nope", "3", "unknown setting"),
    ("detection.robust_z.threshold", "abc", "wrong type"),
    ("detection.robust_z.threshold", "3.5", "same value"),
    ("profile.version", "9.9", "protected"),
    ("detection.robust_z", "3", "group of settings"),
    ("evidence.completion_threshold_pct", "150", "makes the profile invalid"),
])
def test_FR_GOV_03_change_refused(param, value, why, gov) -> None:
    from aegis.governance.change import ChangeRefused, change

    files_before = sorted(p.name for p in gov["dir"].iterdir())
    with pytest.raises(ChangeRefused):
        change(param, value, requested_by="qa", reason=why, profile_path=gov["profile"],
               settings_path=gov["settings"], run_non_regression=False)
    assert sorted(p.name for p in gov["dir"].iterdir()) == files_before, "a refused change wrote a file"
    assert not (gov["store"] / "change_log.jsonl").exists()


def test_FR_GOV_03_change_needs_reason_and_requester(gov) -> None:
    from aegis.governance.change import ChangeRefused, change

    for kw in ({"requested_by": "", "reason": "x"}, {"requested_by": "qa", "reason": "  "}):
        with pytest.raises(ChangeRefused):
            change("detection.robust_z.threshold", "3.6", profile_path=gov["profile"],
                   settings_path=gov["settings"], run_non_regression=False, **kw)


# ------------------------------------------------------------------ reviewer-time (FR-UI-08, FR-EVAL-05)

@pytest.fixture
def rt(tmp_path, cli_runs):
    data = yaml.safe_load((PROJECT_ROOT / "config" / "reviewer_time_test_v1.0.yaml").read_text(encoding="utf-8"))
    data["reviewer_time_test"]["storage_dir"] = (tmp_path / "rt_store").as_posix()
    settings = tmp_path / "reviewer_time_qa.yaml"
    settings.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    run_id = cli_runs["reference"]["run_id"]
    alerts = read_json_file(Path(cli_runs["reference"]["run_dir"]) / "stage4_alerts.json")["alerts"]
    ids = list(dict.fromkeys(a["alert_id"] for a in alerts))
    return {"settings": settings, "store": tmp_path / "rt_store", "run_id": run_id, "ids": ids}


def _session(rt, n=10, status_b=None, order="AB"):
    ids = rt["ids"][:n]
    decs = []
    for i, aid in enumerate(ids):
        decs.append({"format": "A", "alert_id": aid, "status": "False positive" if i % 2 else "Confirmed anomaly",
                     "seconds": 40 + i})
        decs.append({"format": "B", "alert_id": aid,
                     "status": status_b or ("False positive" if i % 2 else ("Deferred" if i == 0 else "Confirmed anomaly")),
                     "seconds": 20 + i})
    return {"reviewer_id": "QA-1", "order": order, "label": "rehearsal", "run_id": rt["run_id"],
            "alert_ids": ids, "decisions": decs}


def test_FR_UI_08_reviewer_time_record_and_summarize(rt) -> None:
    from aegis.evaluation.reviewer_time import record_session, summarize

    out = record_session(_session(rt), settings_path=rt["settings"])
    assert out["decisions_recorded"] == 20
    s = out["summary"]
    assert s["median_seconds_A"] == statistics.median([40 + i for i in range(10)])
    assert s["median_seconds_B"] == statistics.median([20 + i for i in range(10)])
    assert s["pairs_compared"] == 10 and s["agreement_pct"] == 90.0   # alert 0: Confirmed vs Deferred
    assert s["unresolved_deferred"] == 1 and s["unresolved_no_decision"] == 0 and s["unresolved"] == 1
    assert s["label"] == "rehearsal" and "REHEARSAL" in s["label_note"]
    assert s["time_difference_pct"] is not None and "rehearsal" in s["time_saving_note"]
    assert (rt["store"] / "sessions" / f"{out['session_id']}.json").is_file()
    assert summarize(out["session_id"], settings_path=rt["settings"])["decisions"] == 20


def test_FR_UI_08_reviewer_time_fewer_than_10_alerts_refused(rt) -> None:
    from aegis.evaluation.reviewer_time import ReviewerTimeError, record_session

    with pytest.raises(ReviewerTimeError):
        record_session(_session(rt, n=9), settings_path=rt["settings"])
    assert not (rt["store"] / "sessions").exists() or not any((rt["store"] / "sessions").iterdir())


def test_FR_UI_08_reviewer_time_status_new_refused(rt) -> None:
    from aegis.evaluation.reviewer_time import ReviewerTimeError, record_session

    with pytest.raises(ReviewerTimeError):
        record_session(_session(rt, status_b="New"), settings_path=rt["settings"])


@pytest.mark.xfail(strict=True, reason="qa D-04: refused session leaves a session file and partial decisions")
def test_FR_UI_08_reviewer_time_invalid_session_writes_nothing(rt) -> None:
    """record_session promises 'nothing is written if the session is invalid' (qa D-04)."""
    from aegis.evaluation.reviewer_time import ReviewerTimeError, record_session

    with pytest.raises(ReviewerTimeError):
        record_session(_session(rt, status_b="New"), settings_path=rt["settings"])
    written = [p for p in rt["store"].rglob("*") if p.is_file()] if rt["store"].exists() else []
    assert not written, f"a refused session left files behind: {[p.name for p in written]}"
