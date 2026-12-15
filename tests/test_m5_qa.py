"""QA of method M5 isolation forest (D-067, profile v1.1) through the real CLI. Owner: qa-tester.

Every run goes to a scratch AEGIS_RUNS_DIR (qa_m5_ prefix): the real runs/ folder is never written and
the official runs are only read (their stage4_alerts.json, made with profile v1.0). evaluate is never run.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
P10 = "config/profile_bis_credit_v1.0.yaml"
P11 = "config/profile_bis_credit_v1.1.yaml"
OFFICIAL = {"reference": "RUN-20261214-152919-reference-539c", "test": "RUN-20261214-152922-test-592b"}

# run the CLI in-process so that sys.modules can be inspected afterwards (sklearn must never be imported)
CLI = r"""
import json, runpy, sys
out = sys.argv[1]
sys.argv = ["aegis"] + sys.argv[2:]
code = 0
try:
    runpy.run_module("aegis", run_name="__main__", alter_sys=True)
except SystemExit as e:
    code = e.code or 0
mods = sorted(m for m in sys.modules if m == "sklearn" or m.startswith("sklearn."))
json.dump({"code": code, "sklearn": mods}, open(out, "w"))
"""


def _snap(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


@pytest.fixture(scope="module")
def m5():
    official_before = {k: _snap(PROJECT_ROOT / "runs" / v) for k, v in OFFICIAL.items()}
    config_before = _snap(PROJECT_ROOT / "config")
    tmp = Path(tempfile.mkdtemp(prefix="qa_m5_"))
    runs = tmp / "runs"
    runs.mkdir()
    script = tmp / "scripts" / "cli.py"
    script.parent.mkdir()
    script.write_text(CLI, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("AEGIS_")}
    env.update(AEGIS_RUNS_DIR=str(runs), PYTHONPATH=str(PROJECT_ROOT))

    def cli(*args: str, tag: str) -> dict:
        out = tmp / f"{tag}.json"
        r = subprocess.run([PY, str(script), str(out), *args, "--json"], cwd=PROJECT_ROOT, env=env,
                           capture_output=True, text=True, timeout=600)
        meta = json.loads(out.read_text(encoding="utf-8"))
        m = re.search(r"\{.*\}", r.stdout, re.S)
        res = json.loads(m.group(0)) if m else {}
        return {"meta": meta, "res": res, "stdout": r.stdout[-2000:], "stderr": r.stderr[-2000:]}

    res = {}
    for ds in ("reference", "test"):
        res[f"{ds}_11a"] = cli("run", "--dataset", ds, "--profile", P11, "--run-by", "qa-m5", tag=f"{ds}_11a")
        res[f"{ds}_11b"] = cli("run", "--dataset", ds, "--profile", P11, "--run-by", "qa-m5", tag=f"{ds}_11b")
        res[f"{ds}_10"] = cli("run", "--dataset", ds, "--profile", P10, "--run-by", "qa-m5", tag=f"{ds}_10")
        res[f"{ds}_replay"] = cli("replay", res[f"{ds}_11a"]["res"]["run_id"], tag=f"{ds}_replay")
        res[f"{ds}_verify"] = cli("verify", res[f"{ds}_11a"]["res"]["run_id"], tag=f"{ds}_verify")
    yield {"runs": runs, "res": res}
    assert {k: _snap(PROJECT_ROOT / "runs" / v) for k, v in OFFICIAL.items()} == official_before, "official runs changed"
    assert _snap(PROJECT_ROOT / "config") == config_before, "real config/ changed"


def _alerts(run_dir: Path) -> list[dict]:
    return json.loads((run_dir / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"]


def _ids_scores(alerts: list[dict]) -> dict:
    return {a["alert_id"]: a["score"] for a in alerts}


@pytest.mark.parametrize("ds", ["reference", "test"])
def test_FR_DET_M5_runs_complete_evidence_and_no_sklearn(m5, ds) -> None:
    for tag in ("11a", "11b", "10", "replay", "verify"):
        x = m5["res"][f"{ds}_{tag}"]
        assert x["meta"]["code"] == 0, (tag, x["stdout"], x["stderr"])
        assert x["meta"]["sklearn"] == [], f"{tag}: scikit-learn was imported: {x['meta']['sklearn'][:5]}"
    r = m5["res"][f"{ds}_11a"]["res"]
    assert r["status"] == "COMPLETED" and r["evidence_status"] == "COMPLETE" and r["completion_pct"] == 100.0, r
    run_dir = Path(r["run_dir"])
    assert run_dir.parent == m5["runs"], "the CLI did not write into the scratch runs folder"
    snaps = [p.read_text(encoding="utf-8") for p in (run_dir / "config_snapshot").rglob("*.yaml")]
    assert any('version: "1.1"' in t and "enabled: true" in t for t in snaps), "profile v1.1 not in the run's config snapshot"
    m5_alerts = [a for a in _alerts(run_dir) if a["method"] == "M5"]
    for a in m5_alerts:  # 100 % alerts complete (FR-EXP): reason code, supporting observations, <= 80 words
        assert a["reason_code"] == "UNUSUAL_COMBINATION" and a["anomaly_code"] == "AN03" and a["control_id"] == "DT-01"
        assert a["supporting_observations"] and a["summary"] and len(a["summary"].split()) <= 80
        assert not re.search(r"\b(error|mistake|wrong|fraud)\b", a["summary"], re.I), a["summary"]
    v = m5["res"][f"{ds}_verify"]["res"]
    assert v.get("intact") is True or "intact" in json.dumps(v).lower(), v


@pytest.mark.parametrize("ds", ["reference", "test"])
def test_FR_DET_M5_determinism_two_runs_identical(m5, ds) -> None:
    a = _alerts(Path(m5["res"][f"{ds}_11a"]["res"]["run_dir"]))
    b = _alerts(Path(m5["res"][f"{ds}_11b"]["res"]["run_dir"]))
    sa, sb = _ids_scores(a), _ids_scores(b)
    assert list(sa) == list(sb) and all(sa[k] == sb[k] for k in sa)  # bit-identical scores, same order
    ma = json.loads((Path(m5["res"][f"{ds}_11a"]["res"]["run_dir"]) / "model_evidence.json").read_text(encoding="utf-8"))
    mb = json.loads((Path(m5["res"][f"{ds}_11b"]["res"]["run_dir"]) / "model_evidence.json").read_text(encoding="utf-8"))
    strip = lambda d: json.loads(re.sub(r'"(run_id|created_at|ts|started_at|ended_at)": "[^"]*"', '"x": ""', json.dumps(d)))  # noqa: E731
    assert strip(ma) == strip(mb)


@pytest.mark.parametrize("ds", ["reference", "test"])
def test_EV_04_M5_replay_identical(m5, ds) -> None:
    r = m5["res"][f"{ds}_replay"]["res"]
    text = json.dumps(r)
    assert r.get("identical") is True or r.get("same_alert_ids") is True or '"identical": true' in text, r
    rep = Path(m5["runs"]) / r.get("replay_run_id", "")
    orig = _ids_scores(_alerts(Path(m5["res"][f"{ds}_11a"]["res"]["run_dir"])))
    new = _ids_scores(_alerts(rep))
    assert set(orig) == set(new)
    for k in orig:  # rule-based alerts (M0) have no score
        assert (orig[k] is None and new[k] is None) or abs(orig[k] - new[k]) <= 1e-9, k
    assert any(k.endswith("-M5") for k in new), "replay lost the M5 alerts"


@pytest.mark.parametrize("ds", ["reference", "test"])
def test_FR_DET_M5_v1_0_alerts_unchanged(m5, ds) -> None:
    official = _ids_scores(_alerts(PROJECT_ROOT / "runs" / OFFICIAL[ds]))
    fresh10 = _ids_scores(_alerts(Path(m5["res"][f"{ds}_10"]["res"]["run_dir"])))
    assert fresh10 == official, "profile v1.0 no longer gives the official alerts"
    v11 = _alerts(Path(m5["res"][f"{ds}_11a"]["res"]["run_dir"]))
    non_m5 = {a["alert_id"]: a["score"] for a in v11 if a["method"] != "M5"}
    assert non_m5 == official, "v1.1 changed an M0-M4 alert"
    assert all(a["alert_id"].endswith("-M5") for a in v11 if a["method"] == "M5")


def test_FR_DET_M5_reference_alert_count_documented(m5) -> None:
    ref = [a for a in _alerts(Path(m5["res"]["reference_11a"]["res"]["run_dir"])) if a["method"] == "M5"]
    assert len(ref) == 4  # profile v1.1 comment: "reference data: 4 alerts"


def test_FR_DET_M5_no_sklearn_in_code_and_no_sealed_access() -> None:
    src = (PROJECT_ROOT / "aegis" / "detection" / "iforest.py").read_text(encoding="utf-8")
    assert not re.search(r"^\s*(import|from)\s+sklearn", src, re.M)
    assert "default_rng" in src and "np.random.seed" not in src and "random.random(" not in src
    for p in (PROJECT_ROOT / "aegis" / "detection").rglob("*.py"):
        t = p.read_text(encoding="utf-8").lower()
        assert "sealed" not in t and "error_register" not in t and "register_hash" not in t, p.name
