"""AEGIS cost model for scaling up (docs/SCALABILITY_FINANCE_RISKS.md).

Reads every number from config/scalability_cost_model_v1.0.yaml (nothing is hard-coded here) and
prints, for each scenario (pilot, department, group):
- the monthly volume (runs, alerts, review hours and reviewer full-time equivalents);
- the monthly running cost (hosting, evidence storage, AI suggestion, run and maintain);
- the one-off cost (shared service, security review, onboarding of new use cases);
- the PROPOSED benefit (manual evidence collection avoided) and the payback period.
Then a sensitivity table: which assumption moves the result most.

The benefit is a proposal, not a measured saving: the manual-evidence time is an assumption and
the reviewer-time test with real reviewers has not been run yet (brief §7.3, §8).

Usage (from the project root):
    .venv\\Scripts\\python scripts\\scalability_cost_model.py [--config <yaml>] [--json]
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "scalability_cost_model_v1.0.yaml"


def load_model(path: Path = DEFAULT_CONFIG) -> dict:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "cost_model" not in data:
        raise ValueError(f"{path} has no 'cost_model' section.")
    return data["cost_model"]


def scenario_result(m: dict, sc: dict) -> dict[str, Any]:
    """Monthly figures for one scenario. All inputs come from the model `m` and the scenario `sc`."""
    meas, prices, eff, one = m["measured"], m["prices"], m["effort"], m["one_off_person_days"]
    runs = sc["production_lines"] * sc["runs_per_line_per_month"]
    alerts = runs * sc["alerts_per_run"]

    review_hours = alerts * eff["review_minutes_per_alert"] / 60
    reviewer_fte = review_hours / eff["work_hours_per_fte_month"]
    review_cost = review_hours * prices["reviewer_eur_per_hour"]

    ai_price = prices["ai_models_usd_per_million_tokens"][sc["ai_model"]]
    ai_calls = alerts * sc["ai_share"]
    ai_usd_per_call = (eff["ai_input_tokens_per_call"] * ai_price["input"]
                       + eff["ai_output_tokens_per_call"] * ai_price["output"]) / 1_000_000
    ai_cost = ai_calls * ai_usd_per_call * m["fx_eur_per_usd"]

    # Evidence kept for the whole retention period: steady state once the first runs reach it.
    storage_gb = runs * 12 * sc["retention_years"] * meas["evidence_mb_per_run"] / 1024
    storage_cost = storage_gb * prices["storage_eur_per_gb_month"]

    run_maintain = sc["run_and_maintain_fte"] * prices["fte_eur_per_year"] / 12
    hosting = sc["hosting_eur_per_month"]
    running = hosting + storage_cost + ai_cost + run_maintain

    days = one["onboard_one_new_use_case"] * sc["new_use_cases"]
    if sc["shared_service"]:
        days += one["industrialise_shared_service"] + one["security_and_compliance_review"]
    one_off = days * prices["day_rate_eur"]

    benefit = runs * eff["manual_evidence_minutes_per_run"] / 60 * prices["reviewer_eur_per_hour"]
    net = benefit - running
    payback = one_off / net if net > 0 and one_off > 0 else (0.0 if net > 0 else None)

    return {
        "label": sc["label"], "runs": runs, "alerts": alerts,
        "compute_hours": runs * meas["seconds_per_run"] / 3600,
        "review_hours": review_hours, "reviewer_fte": reviewer_fte, "review_cost": review_cost,
        "ai_calls": ai_calls, "ai_model": sc["ai_model"], "ai_cost": ai_cost,
        "storage_gb": storage_gb, "storage_cost": storage_cost,
        "hosting": hosting, "run_maintain": run_maintain, "running": running,
        "running_per_run": running / runs if runs else 0.0,
        "one_off_days": days, "one_off": one_off,
        "benefit": benefit, "net": net, "payback_months": payback,
    }


def run_all(m: dict) -> dict[str, dict]:
    return {name: scenario_result(m, sc) for name, sc in m["scenarios"].items()}


def _set_path(d: dict, path: str, value: Any) -> None:
    keys = path.split(".")
    for k in keys[:-1]:
        d = d[k]
    if keys[-1] not in d:
        raise KeyError(f"Unknown setting '{path}' in the sensitivity list.")
    d[keys[-1]] = value


def sensitivity(m: dict) -> list[dict]:
    rows = []
    for case in m.get("sensitivity", []):
        mm = copy.deepcopy(m)
        if "path" in case:
            _set_path(mm, case["path"], case["value"])
        for sc in mm["scenarios"].values():
            if "scenario_factor" in case:
                sc[case["scenario_factor"]] = sc[case["scenario_factor"]] * case["value"]
            sc.update(case.get("scenario_set", {}))
        rows.append({"name": case["name"], "results": run_all(mm)})
    return rows


def _eur(x: float) -> str:
    return f"{x:,.0f} €".replace(",", " ")


def _months(x: Any) -> str:
    return "never (no net saving)" if x is None else f"{x:.1f}"


def to_markdown(m: dict) -> str:
    res = run_all(m)
    names = list(res)
    head = "| | " + " | ".join(res[n]["label"] for n in names) + " |\n|---|" + "---|" * len(names) + "\n"

    def row(title: str, fn) -> str:
        return f"| {title} | " + " | ".join(fn(res[n]) for n in names) + " |\n"

    out = [f"Cost model v{m['version']} ({m['effective_date']}), amounts per month in {m['currency']} unless stated.\n\n"]
    out.append("**Volume**\n\n" + head)
    out.append(row("Runs", lambda r: f"{r['runs']:,}".replace(",", " ")))
    out.append(row("Alerts to review", lambda r: f"{r['alerts']:,}".replace(",", " ")))
    out.append(row("Computer time (hours)", lambda r: f"{r['compute_hours']:.2f}"))
    out.append(row("Review time (hours)", lambda r: f"{r['review_hours']:,.0f}".replace(",", " ")))
    out.append(row("Reviewers needed (full-time)", lambda r: f"{r['reviewer_fte']:.1f}"))
    out.append(row("Evidence kept at steady state (GB)", lambda r: f"{r['storage_gb']:.1f}"))
    out.append("\n**Running cost of AEGIS**\n\n" + head)
    out.append(row("Hosting", lambda r: _eur(r["hosting"])))
    out.append(row("Evidence storage", lambda r: _eur(r["storage_cost"])))
    out.append(row("AI suggestion", lambda r: f"{_eur(r['ai_cost'])} ({r['ai_model']})"))
    out.append(row("Run and maintain (people)", lambda r: _eur(r["run_maintain"])))
    out.append(row("**Total running cost**", lambda r: f"**{_eur(r['running'])}**"))
    out.append(row("Running cost per run", lambda r: f"{r['running_per_run']:,.2f} €".replace(",", " ")))
    out.append("\n**People cost of reviewing alerts** (exists with or without AEGIS; shown because it drives scale)\n\n" + head)
    out.append(row("Review cost", lambda r: _eur(r["review_cost"])))
    out.append("\n**One-off cost and proposed benefit** (benefit = assumption, not measured)\n\n" + head)
    out.append(row("One-off work (person-days)", lambda r: f"{r['one_off_days']:,}".replace(",", " ")))
    out.append(row("One-off cost", lambda r: _eur(r["one_off"])))
    out.append(row("Manual evidence work avoided", lambda r: _eur(r["benefit"])))
    out.append(row("Net monthly effect (avoided - running)", lambda r: _eur(r["net"])))
    out.append(row("Payback (months)", lambda r: _months(r["payback_months"])))

    out.append("\n**Sensitivity** – total running cost / review cost / payback, one assumption changed at a time\n\n")
    out.append("| Change | " + " | ".join(names) + " |\n|---|" + "---|" * len(names) + "\n")
    base = "| Base case | " + " | ".join(
        f"{_eur(res[n]['running'])} / {_eur(res[n]['review_cost'])} / {_months(res[n]['payback_months'])}" for n in names) + " |\n"
    out.append(base)
    for s in sensitivity(m):
        r = s["results"]
        out.append(f"| {s['name']} | " + " | ".join(
            f"{_eur(r[n]['running'])} / {_eur(r[n]['review_cost'])} / {_months(r[n]['payback_months'])}" for n in names) + " |\n")
    return "".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--json", action="store_true", help="print the raw figures as JSON")
    a = ap.parse_args(argv)
    m = load_model(a.config)
    if a.json:
        print(json.dumps({"scenarios": run_all(m), "sensitivity": sensitivity(m)}, indent=2, ensure_ascii=False))
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(to_markdown(m))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
