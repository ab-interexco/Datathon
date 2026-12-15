"""Tests of the scaling cost model (scripts/scalability_cost_model.py, docs/SCALABILITY_FINANCE_RISKS.md).

The expected values are recomputed from the config file, so the tests stay valid when an assumption
changes. Only the scratch copies under tmp_path are edited.
"""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = PROJECT_ROOT / "scripts" / "scalability_cost_model.py"
CONFIG = PROJECT_ROOT / "config" / "scalability_cost_model_v1.0.yaml"


def _module():
    spec = importlib.util.spec_from_file_location("scalability_cost_model", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cm = _module()


@pytest.fixture
def model() -> dict:
    return cm.load_model(CONFIG)


def test_config_has_the_three_scenarios_and_known_ai_models(model) -> None:
    assert list(model["scenarios"]) == ["pilot", "department", "group"]
    prices = model["prices"]["ai_models_usd_per_million_tokens"]
    for sc in model["scenarios"].values():
        assert sc["ai_model"] in prices
        assert 0 <= sc["ai_share"] <= 1


def test_measured_values_match_the_v1_official_runs(model) -> None:
    meas = model["measured"]
    runs = PROJECT_ROOT / "runs"
    ref = json.loads((runs / "RUN-20261215-145947-reference-0bb2" / "stage4_alerts.json").read_text(encoding="utf-8"))
    test = json.loads((runs / "RUN-20261215-145950-test-4bf3" / "stage4_alerts.json").read_text(encoding="utf-8"))
    count = lambda d: len(d["alerts"] if isinstance(d, dict) else d)  # noqa: E731
    assert meas["alerts_per_run_reference"] == count(ref)
    assert meas["alerts_per_run_test"] == count(test)
    ev = json.loads((runs / "RUN-20261215-145950-test-4bf3" / "evaluation.json").read_text(encoding="utf-8"))
    assert meas["precision_test"] == pytest.approx(ev["precision"], abs=0.01)
    sizes = [sum(f.stat().st_size for f in (runs / r).rglob("*") if f.is_file()) / 1024 / 1024
             for r in ("RUN-20261215-145947-reference-0bb2", "RUN-20261215-145950-test-4bf3")]
    assert min(sizes) <= meas["evidence_mb_per_run"] <= max(sizes)


def test_scenario_figures_follow_the_formulas(model) -> None:
    sc = model["scenarios"]["department"]
    r = cm.scenario_result(model, sc)
    runs = sc["production_lines"] * sc["runs_per_line_per_month"]
    alerts = runs * sc["alerts_per_run"]
    p = model["prices"]["ai_models_usd_per_million_tokens"][sc["ai_model"]]
    e = model["effort"]
    ai = alerts * sc["ai_share"] * (e["ai_input_tokens_per_call"] * p["input"]
                                    + e["ai_output_tokens_per_call"] * p["output"]) / 1e6 * model["fx_eur_per_usd"]
    assert (r["runs"], r["alerts"]) == (runs, alerts)
    assert r["ai_cost"] == pytest.approx(ai)
    assert r["review_hours"] == pytest.approx(alerts * e["review_minutes_per_alert"] / 60)
    assert r["running"] == pytest.approx(r["hosting"] + r["storage_cost"] + r["ai_cost"] + r["run_maintain"])
    assert r["net"] == pytest.approx(r["benefit"] - r["running"])


def test_review_cost_doubles_when_review_time_doubles(model) -> None:
    base = cm.run_all(model)
    m2 = copy.deepcopy(model)
    m2["effort"]["review_minutes_per_alert"] *= 2
    for name, r in cm.run_all(m2).items():
        assert r["review_cost"] == pytest.approx(2 * base[name]["review_cost"])
        assert r["running"] == pytest.approx(base[name]["running"])  # review is not part of AEGIS running cost


def test_no_payback_when_there_is_no_net_saving(model) -> None:
    m2 = copy.deepcopy(model)
    m2["effort"]["manual_evidence_minutes_per_run"] = 0
    for r in cm.run_all(m2).values():
        assert r["net"] < 0 and r["payback_months"] is None


def test_unknown_sensitivity_setting_is_refused(model) -> None:
    m2 = copy.deepcopy(model)
    m2["sensitivity"] = [{"name": "typo", "path": "effort.no_such_setting", "value": 1}]
    with pytest.raises(KeyError, match="no_such_setting"):
        cm.sensitivity(m2)


def test_markdown_and_json_outputs(model, tmp_path, capsys) -> None:
    md = cm.to_markdown(model)
    assert "Total running cost" in md and "Sensitivity" in md and "not measured" in md
    scratch = tmp_path / "model.yaml"
    scratch.write_text(yaml.safe_dump({"cost_model": model}, sort_keys=False), encoding="utf-8")
    assert cm.main(["--config", str(scratch), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert set(out["scenarios"]) == {"pilot", "department", "group"}
    assert len(out["sensitivity"]) == len(model["sensitivity"])


# --------------------------------------------------------------------------- V2 settings (v1.1)
# Added by the tech-writer for V2 (config/scalability_cost_model_v1.1.yaml); the tests above are unchanged.
CONFIG_V11 = PROJECT_ROOT / "config" / "scalability_cost_model_v1.1.yaml"


def test_v11_no_external_ai_and_hosting_includes_the_gpu_server() -> None:
    m = cm.load_model(CONFIG_V11)
    p = m["prices"]
    assert m["version"] == "1.1" and list(m["scenarios"]) == ["pilot", "department", "group"]
    pilot = m["scenarios"]["pilot"]
    assert pilot["hosting_eur_per_month"] == p["render_free_eur_per_month"] + p["neon_free_eur_per_month"] + p["gpu_server_eur_per_month"]
    for r in cm.run_all(m).values():
        assert r["ai_cost"] == 0  # the Anthropic assistant is removed in V2 (D-075)
        assert r["hosting"] >= p["gpu_server_eur_per_month"]
    assert cm.scenario_result(m, pilot)["storage_gb"] <= p["neon_free_storage_gb"]  # pilot fits Neon free
    assert cm.load_model(CONFIG)["version"] == "1.0"  # v1.0 is kept
