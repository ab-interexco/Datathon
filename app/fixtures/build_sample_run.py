"""Build the SAMPLE runs shown by the interface before any real run exists.

SAMPLE DATA – NOT A REAL RUN. Every number here is invented (synthetic series from a fixed seed).
Nothing is read from data/ : not the reference set, not the test set, not the answer key.
The files follow docs/03_TECHNICAL_DESIGN.md section 6 and docs/INTERFACES.md sections 2–4 so the
screens can be built before the backend is ready.

Usage (from the project root):  .venv\\Scripts\\python app\\fixtures\\build_sample_run.py
It rebuilds app/fixtures/sample_run/ from scratch (three runs: reference, test frozen + evaluated,
test not yet frozen).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import shutil
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / "sample_run"
COUNTRIES = {"FR": "France", "DE": "Germany", "IT": "Italy", "ES": "Spain", "GB": "United Kingdom", "US": "United States"}
SERIES = {
    "CREDIT": dict(dataset="WS_TC", unit="XDC_BN", label="Credit to the private non-financial sector", change="log_pct", decimals=3, unit_label="%"),
    "RATIO": dict(dataset="WS_TC", unit="PCT_GDP", label="Credit-to-GDP ratio", change="diff", decimals=1, unit_label="pp"),
    "GAP": dict(dataset="WS_CREDIT_GAP", unit="PP_GDP", label="Credit-to-GDP gap", change="diff", decimals=4, unit_label="pp"),
}
PERIODS = [f"{y}-Q{q}" for y in range(2010, 2027) for q in range(1, 5)][: 66]
SEV_W = {"High": 3, "Medium": 2, "Low": 1}
ROBUST_T, HIGH_AT, WINDOW = 3.5, 7.0, 20
FAKE = "SAMPLE"


# --------------------------------------------------------------------------- synthetic data
def base_data(seed: int = 7) -> dict[str, list[float | None]]:
    rng = np.random.default_rng(seed)
    credit0 = {"FR": 1900, "DE": 2500, "IT": 1300, "ES": 1650, "GB": 2800, "US": 25000}
    ratio0 = {"FR": 140, "DE": 102, "IT": 112, "ES": 175, "GB": 165, "US": 150}
    data: dict[str, list] = {}
    covid = PERIODS.index("2020-Q2")
    for c in COUNTRIES:
        g = 0.8 + rng.normal(0, 0.55, len(PERIODS))
        g[covid] += 1.6
        credit = credit0[c] * np.exp(np.cumsum(g) / 100)
        dr = rng.normal(-0.1 if c == "ES" else 0.15, 0.7, len(PERIODS))
        dr[covid] += 6.5
        dr[covid + 1] -= 2.5
        ratio = ratio0[c] + np.cumsum(dr)
        gap = np.cumsum(rng.normal(0, 1.1, len(PERIODS))) * 0.6
        gap[covid:] += 7.0
        gap[covid + 2:] -= 5.5
        data[f"{c}.CREDIT"] = [round(float(v), 3) for v in credit]
        data[f"{c}.RATIO"] = [round(float(v), 1) for v in ratio]
        data[f"{c}.GAP"] = [round(float(v), 4) for v in gap]
    # US credit grew much faster than peers in the COVID quarter (a genuine movement)
    i = covid
    data["US.CREDIT"] = [v if k < i else round(v * 1.035, 3) for k, v in enumerate(data["US.CREDIT"])]
    return data


def changes(values: list, series: str) -> list[float | None]:
    out: list[float | None] = [None]
    for a, b in zip(values[:-1], values[1:]):
        if a is None or b is None:
            out.append(None)
        elif SERIES[series]["change"] == "log_pct":
            out.append(100 * math.log(b / a))
        else:
            out.append(b - a)
    return out


def robust(hist: list[float]) -> tuple[float, float]:
    h = np.array([x for x in hist if x is not None], dtype=float)
    med = float(np.median(h))
    spread = 1.4826 * float(np.median(np.abs(h - med)))
    return med, spread


# --------------------------------------------------------------------------- helpers
def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pid(p: str) -> str:
    return p.replace("-", "")


def check(cid, name, result, detail, affected=None):
    return {"control_id": cid, "name": name, "result": result, "detail": detail, "affected": affected or []}


def support(data, sid, period, before=4, after=1):
    i = PERIODS.index(period)
    obs = []
    for k in range(max(0, i - before), min(len(PERIODS), i + after + 1)):
        obs.append({"series_id": sid, "period": PERIODS[k], "value": data[sid][k]})
    return obs


def words(s: str) -> int:
    return len(s.split())


class Builder:
    """Builds the alerts of one sample run from the synthetic data."""

    def __init__(self, data, run_id):
        self.data, self.run_id, self.alerts = data, run_id, []

    def _base(self, sid, period, method, mver, control, an, reason, score, thr, sev):
        c, s = sid.split(".")
        i = PERIODS.index(period) if period in PERIODS else None
        obs = self.data[sid][i] if i is not None and sid in self.data else None
        return {
            "alert_id": f"{an}-{c}-{s}-{pid(period)}-{method}", "group_id": f"G-{c}-{s}-{pid(period)}",
            "run_id": self.run_id, "series_id": sid, "country": c, "series": s, "period": period,
            "observed_value": obs, "method": method, "method_version": mver, "control_id": control,
            "anomaly_code": an, "reason_code": reason, "score": score, "threshold": thr, "severity": sev,
            "rank": None, "expected_range": None, "comparison_group": None, "reference_values": None,
            "supporting_observations": [], "triggering_factors": [], "summary": "",
            "explanation_status": "COMPLETE", "review_status": "New",
        }

    def m2(self, sid, period):
        c, s = sid.split(".")
        vals = self.data[sid]
        ch = changes(vals, s)
        i = PERIODS.index(period)
        med, spread = robust(ch[max(1, i - WINDOW): i])
        score = abs(ch[i] - med) / spread
        sev = "High" if score >= HIGH_AT else "Medium"
        reason = "POINT_SPIKE" if ch[i] > med else "POINT_DROP"
        a = self._base(sid, period, "M2", "M2_ROBUST_Z v1.0", "DT-01", "AN03", reason, round(score, 6), ROBUST_T, sev)
        prev = vals[i - 1]
        lo_c, hi_c = med - ROBUST_T * spread, med + ROBUST_T * spread
        if SERIES[s]["change"] == "log_pct":
            er = [prev * math.exp(lo_c / 100), prev * math.exp(hi_c / 100)]
        else:
            er = [prev + lo_c, prev + hi_c]
        u = SERIES[s]["unit_label"]
        a["expected_range"] = [round(er[0], 4), round(er[1], 4)]
        nxt = ch[i + 1] if i + 1 < len(ch) else None
        moved_back = nxt is not None and (nxt - med) * (ch[i] - med) < 0 and abs(nxt - med) > ROBUST_T * spread
        a["reference_values"] = {"change": round(ch[i], 4), "median": round(med, 4), "spread": round(spread, 4),
                                 "window_used": WINDOW, "change_kind": SERIES[s]["change"], "unit_label": u,
                                 "previous_value": prev, "moved_back_next_quarter": bool(moved_back)}
        a["supporting_observations"] = support(self.data, sid, period)
        a["triggering_factors"] = [f"Change of {ch[i]:+.2f}{u} vs typical {med:+.2f}{u}",
                                   f"Score {score:.1f} above the alert limit {ROBUST_T}"]
        word = "rose" if reason == "POINT_SPIKE" else "fell"
        a["summary"] = (f"{SERIES[s]['label']} for {COUNTRIES[c]} {word} by {ch[i]:+.2f}{u} in {period}. Over the "
                        f"last {WINDOW} quarters changes were usually around {med:+.2f}{u} (typical spread {spread:.2f}). "
                        f"This change is {score:.1f} times the typical spread, above the alert limit of {ROBUST_T}. "
                        "It may be a data issue or a genuine movement and needs review.")
        return self._add(a)

    def m4(self, sid, period, score=None):
        c, s = sid.split(".")
        i = PERIODS.index(period)
        peer = {}
        for cc in COUNTRIES:
            v = changes(self.data[f"{cc}.{s}"], s)[i]
            if v is not None:
                peer[cc] = round(v, 4)
        own = peer.pop(c)
        pmed = float(np.median(list(peer.values())))
        dev = own - pmed
        spread = abs(dev) / (score or 4.4)
        sc = abs(dev) / spread
        a = self._base(sid, period, "M4", "M4_PEERS v1.0", "DT-04", "AN06", "PEER_DIVERGENCE", round(sc, 6), ROBUST_T, "Medium")
        u = SERIES[s]["unit_label"]
        a["comparison_group"] = sorted(peer)
        a["reference_values"] = {"change": round(own, 4), "peer_median": round(pmed, 4), "peer_values": peer,
                                 "deviation": round(dev, 4), "spread": round(spread, 4), "window_used": WINDOW}
        a["supporting_observations"] = support(self.data, sid, period) + [
            {"series_id": f"{cc}.{s}", "period": period, "value": self.data[f"{cc}.{s}"][i]} for cc in sorted(peer)]
        a["triggering_factors"] = [f"{COUNTRIES[c]} changed {own:+.2f}{u}; peer median {pmed:+.2f}{u}",
                                   f"Gap to peers is {sc:.1f} times its usual spread (limit {ROBUST_T})"]
        a["summary"] = (f"In {period}, {SERIES[s]['label'].lower()} for {COUNTRIES[c]} changed by {own:+.2f}{u} while the "
                        f"median of the other five countries changed by {pmed:+.2f}{u}. The gap is {sc:.1f} times its usual "
                        f"spread, above the limit of {ROBUST_T}. A country-specific event or a data issue could explain it; "
                        "please review.")
        return self._add(a)

    def m3(self, sid, period):
        c, s = sid.split(".")
        vals = self.data[sid]
        i = PERIODS.index(period)
        before_p, after_p = PERIODS[i - 4: i], PERIODS[i: i + 4]
        bm = float(np.mean(vals[i - 4: i]))
        am = float(np.mean(vals[i: i + 4]))
        rel = abs(am - bm) / abs(bm)
        score = rel / 0.10 * ROBUST_T
        a = self._base(sid, period, "M3", "M3_PELT v1.0", "DT-01", "AN04", "PERSISTENT_SHIFT", round(score, 6), ROBUST_T, "High")
        a["reference_values"] = {"change_period": period, "before_mean": round(bm, 4), "after_mean": round(am, 4),
                                 "relative_shift": round(rel, 4), "before_periods": before_p, "after_periods": after_p,
                                 "duration_quarters": 8, "expected_after_mean": round(bm + 0.6, 4), "typical_change": 0.15,
                                 "shift": round(am - bm, 4), "shift_measure": "relative", "standardised_shift": None,
                                 "direction": 1 if am > bm else -1}
        a["supporting_observations"] = support(self.data, sid, period, 4, 3)
        a["triggering_factors"] = [f"Average level {bm:.1f} before vs {am:.1f} after ({(am - bm) / bm:+.0%})",
                                   "New level held for 8 quarters (minimum 4)"]
        a["summary"] = (f"From {period}, the {SERIES[s]['label'].lower()} for {COUNTRIES[c]} moved to a different level: "
                        f"average {am:.1f} over the next 4 quarters versus {bm:.1f} over the previous 4 ({(am - bm) / bm:+.0%}). "
                        "The new level lasted at least 4 quarters, so this looks like a sustained change rather than a "
                        "one-off value. Please check whether a break, revision or data issue explains it.")
        return self._add(a)

    def dt03(self, country, period):
        i = PERIODS.index(period)
        cr, ra = self.data[f"{country}.CREDIT"], self.data[f"{country}.RATIO"]
        g0, g1 = cr[i - 1] / ra[i - 1] * 100, cr[i] / ra[i] * 100
        chg = 100 * (g1 / g0 - 1)
        a = self._base(f"{country}.CREDIT", period, "M1", "DT-03 v1.0", "DT-03", "AN07", "CROSS_SERIES_INCONSISTENCY",
                       round(abs(chg), 6), 6.0, "High")
        a["comparison_group"] = [f"{country}.RATIO"]
        a["reference_values"] = {"credit_prev": cr[i - 1], "credit_curr": cr[i], "ratio_prev": ra[i - 1], "ratio_curr": ra[i],
                                 "implied_gdp_prev": round(g0, 3), "implied_gdp_curr": round(g1, 3),
                                 "implied_gdp_change_pct": round(chg, 4), "other_series_id": f"{country}.RATIO"}
        a["supporting_observations"] = [
            {"series_id": f"{country}.CREDIT", "period": PERIODS[i - 1], "value": cr[i - 1]},
            {"series_id": f"{country}.CREDIT", "period": period, "value": cr[i]},
            {"series_id": f"{country}.RATIO", "period": PERIODS[i - 1], "value": ra[i - 1]},
            {"series_id": f"{country}.RATIO", "period": period, "value": ra[i]},
            {"series_id": f"{country}.IMPLIED_GDP", "period": PERIODS[i - 1], "value": round(g0, 3)},
            {"series_id": f"{country}.IMPLIED_GDP", "period": period, "value": round(g1, 3)},
        ]
        a["triggering_factors"] = [f"Implied GDP changed {chg:+.1f}% in one quarter (limit 6.0%)",
                                   f"Credit {cr[i - 1]:,.0f} -> {cr[i]:,.0f}; ratio {ra[i - 1]:.1f} -> {ra[i]:.1f}"]
        a["summary"] = (f"In {period}, credit and the credit-to-GDP ratio for {COUNTRIES[country]} do not move together: "
                        f"the GDP they imply changed by {chg:+.1f}% in one quarter, above the limit of 6.0%. One of the two "
                        "series may contain an unusual value, or GDP genuinely moved sharply. Please compare both series.")
        return self._add(a)

    def dt02(self, sid, period, n):
        c, s = sid.split(".")
        i = PERIODS.index(period)
        rep = PERIODS[i: i + n]
        a = self._base(sid, period, "M1", "DT-02 v1.0", "DT-02", "AN05", "STALE_SERIES", float(n), 3.0, "Medium")
        a["reference_values"] = {"run_length": n, "repeated_periods": rep, "repeated_value": self.data[sid][i], "min_identical": 3}
        a["supporting_observations"] = support(self.data, sid, period, 4, n)
        a["triggering_factors"] = [f"Same value {self.data[sid][i]} repeated in {n} quarters in a row (limit 3)"]
        a["summary"] = (f"The {SERIES[s]['label'].lower()} for {COUNTRIES[c]} shows the same value, {self.data[sid][i]}, for {n} "
                        f"quarters in a row from {period} to {rep[-1]}. Real data rarely repeats exactly, so the series may "
                        "not have been refreshed. Please check the source.")
        return self._add(a)

    def m0(self, sid, period, reason, an, control, sev, rv, factors, summary, observed=None):
        a = self._base(sid, period, "M0", f"{control} v1.0", control, an, reason, None, None, sev)
        if observed is not None:
            a["observed_value"] = observed
        a["reference_values"] = rv
        a["supporting_observations"] = support(self.data, sid, period)
        a["triggering_factors"] = factors
        a["summary"] = summary
        return self._add(a)

    def an08(self, version, missing):
        a = {
            "alert_id": f"AN08-RUN-EVIDENCE-V{version}-EV", "group_id": f"G-RUN-EVIDENCE-V{version}", "run_id": self.run_id,
            "series_id": "RUN.EVIDENCE", "country": "RUN", "series": "EVIDENCE", "period": "N/A", "observed_value": None,
            "method": "EV", "method_version": "EV-01 v1.0", "control_id": "EV-01", "anomaly_code": "AN08",
            "reason_code": "EVIDENCE_GAP", "score": None, "threshold": None, "severity": "High", "rank": None,
            "expected_range": None, "comparison_group": None, "reference_values": {"missing_items": missing, "evidence_version": version},
            "supporting_observations": [{"series_id": "RUN.EVIDENCE", "period": "N/A", "value": float(len(missing))}],
            "triggering_factors": [f"{len(missing)} required evidence item(s) missing in evidence v{version}"],
            "summary": (f"Evidence pack v{version} is missing {len(missing)} required item: {missing[0]}. The pack is marked "
                        "incomplete until a new evidence version contains it. Nothing in the data is affected; this is a gap "
                        "in the audit trail to close."),
            "explanation_status": "COMPLETE", "review_status": "New",
        }
        return self._add(a)

    def _add(self, a):
        assert words(a["summary"]) <= 80, (a["alert_id"], words(a["summary"]))
        self.alerts.append(a)
        return a

    def rank(self):
        groups: dict[str, dict] = {}
        for a in self.alerts:
            g = groups.setdefault(a["group_id"], {"group_id": a["group_id"], "series_id": a["series_id"], "country": a["country"],
                                                  "series": a["series"], "period": a["period"], "severity": "Low",
                                                  "max_norm_score": 0.0, "methods": [], "alert_ids": [], "rank": 0})
            norm = 1.0 if a["score"] is None or not a["threshold"] else a["score"] / a["threshold"]
            g["max_norm_score"] = round(max(g["max_norm_score"], norm), 6)
            if SEV_W[a["severity"]] > SEV_W[g["severity"]]:
                g["severity"] = a["severity"]
            if a["method"] not in g["methods"]:
                g["methods"].append(a["method"])
            g["alert_ids"].append(a["alert_id"])
        order = sorted(groups.values(), key=lambda g: (-SEV_W[g["severity"]] * g["max_norm_score"], g["group_id"]))
        for r, g in enumerate(order, 1):
            g["rank"] = r
            g["methods"].sort()
        by_id = {g["group_id"]: g["rank"] for g in order}
        for a in self.alerts:
            a["rank"] = by_id[a["group_id"]]
        self.alerts.sort(key=lambda a: (a["rank"], a["alert_id"]))
        return order


# --------------------------------------------------------------------------- run folders
def write_clean_csv(path: Path, data, drop=(), blank=(), dup=()):
    rows = []
    for c in COUNTRIES:
        for s, spec in SERIES.items():
            sid = f"{c}.{s}"
            for k, p in enumerate(PERIODS):
                if (sid, p) in drop:
                    continue
                v = None if (sid, p) in blank else data[sid][k]
                rows.append([sid, c, s, spec["dataset"], spec["unit"], p, "" if v is None else v])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["series_id", "country", "series", "source_dataset", "unit", "period", "value"])
        w.writerows(rows)
    return len(rows)


def build_run(run_id, dataset, started, ended, data, builder_fn, *, clean_opts, reviews=None, frozen=False,
              evaluation=None, replay=None, v1_missing=None, v2=False, rows_in=1188):
    d = OUT / run_id
    b = Builder(data, run_id)
    builder_fn(b)
    an08 = None
    if v1_missing:  # AN08 is a run-level alert saved with the evidence, not in stage4_alerts.json
        an08 = b.an08(1, v1_missing)
        b.alerts.remove(an08)
    groups = b.rank()
    alerts = b.alerts

    write_json(d / "run.json", {
        "run_id": run_id, "started_at": started, "ended_at": ended, "run_by": "sample.user", "dataset": dataset,
        "dataset_file": f"data/{dataset}/{dataset}_v1.csv", "status": "COMPLETED", "profile_id": "BIS-CREDIT",
        "profile_version": "1.0", "catalogue_version": "1.1", "checklist_version": "1.0", "aegis_version": "1.0.0",
        "retention_years": 5.0, "retention_until": "2031-12-14", "replay_of": None})
    (d / "input").mkdir(parents=True, exist_ok=True)
    (d / "input" / f"{dataset}_v1.csv").write_text("SAMPLE DATA - placeholder copy of the input file\n", encoding="utf-8")
    in_hash = sha(d / "input" / f"{dataset}_v1.csv")
    (d / "input" / f"{dataset}_v1.csv.sha256").write_text(in_hash + "\n", encoding="utf-8")
    (d / "config_snapshot").mkdir(exist_ok=True)
    (d / "config_snapshot" / "README.txt").write_text("SAMPLE DATA - real runs hold copies of the profile, catalogue, checklist and matching rule here.\n", encoding="utf-8")

    excluded = len(clean_opts.get("blank", ())) + len(clean_opts.get("dup_extra", ()))
    write_json(d / "stage1_load.json", {
        "source_urls": ["https://data.bis.org/static/bulk/WS_TC_csv_flat.zip", "https://data.bis.org/static/bulk/WS_CREDIT_GAP_csv_flat.zip"],
        "download_date": "2026-12-14", "file_name": f"{dataset}_v1.csv", "sha256": in_hash, "recorded_sha256": in_hash,
        "schema_version": "1.0", "load_timestamp": started, "row_count": rows_in,
        "checks": [
            check("LD-01", "Schema check", "PASS", "All 7 required columns are present."),
            check("LD-02", "Types and formats", "PASS", "All periods are quarters (YYYY-Qn); all values are numbers or empty."),
            check("LD-03", "Source integrity", "PASS", "File fingerprint (SHA-256) matches the recorded one."),
            check("LD-04", "Row count", "PASS", f"{rows_in} rows received; 1188 expected (tolerance 2%)."),
            check("LD-05", "Data age", "PASS", "Data downloaded 0 days before the run (limit 400 days)."),
        ]})
    dq = [
        check("DQ-01", "Completeness", "WARN" if dataset == "test" else "PASS",
              "1 missing quarter and 1 empty value." if dataset == "test" else "Every expected quarter is present and filled.",
              [{"series_id": "US.GAP", "period": "2019-Q3"}, {"series_id": "FR.RATIO", "period": "2026-Q2"}] if dataset == "test" else []),
        check("DQ-02", "Uniqueness", "WARN" if dataset == "test" else "PASS",
              "1 duplicate row (first kept)." if dataset == "test" else "One row per series and quarter.",
              [{"series_id": "ES.CREDIT", "period": "2016-Q4"}] if dataset == "test" else []),
        check("DQ-03", "Validity", "WARN" if dataset == "test" else "PASS",
              "1 value outside plausible limits (excluded from detection)." if dataset == "test" else "All values within limits.",
              [{"series_id": "IT.GAP", "period": "2021-Q1"}] if dataset == "test" else []),
        check("DQ-04", "Timeliness", "PASS", "Every series reaches 2026-Q2."),
        check("DQ-05", "Reconciliation", "PASS", f"Rows in {rows_in} = excluded {excluded} + passed {rows_in - excluded}."),
    ]
    write_json(d / "stage2_quality.json", {
        "checks": dq, "counts": {"rows_in": rows_in, "rows_excluded": excluded, "rows_passed": rows_in - excluded},
        "affected_rows": [a for c in dq for a in c["affected"]]})
    write_clean_csv(d / "stage2_clean.csv", data, drop=clean_opts.get("drop", ()), blank=clean_opts.get("blank", ()))

    data_alerts = [a for a in alerts if a["method"] != "EV"]
    by_m = {m: sum(1 for a in data_alerts if a["method"] == m) for m in ("M0", "M1", "M2", "M3", "M4")}
    write_json(d / "stage3_detect.json", {
        "methods_run": ["M1", "M2", "M3", "M4"],
        "skipped": [{"method": "M5", "series_id": "*", "reason": "Isolation forest is switched off in the profile."}],
        "alerts_by_method": by_m,
        "alerts": [{k: v for k, v in a.items() if k not in ("summary", "rank", "run_id", "explanation_status", "review_status")}
                   for a in data_alerts if a["method"] != "M0"]})
    write_json(d / "model_evidence.json", [
        {"method": "M1", "name": "Rule checks (stale series DT-02, cross-series DT-03)", "version": "DT-02 v1.0 / DT-03 v1.0",
         "parameters": {"min_identical": 3, "max_implied_gdp_change_pct": 6.0}, "history_window": "not applicable", "seed": None},
        {"method": "M2", "name": "Robust z-score", "version": "M2_ROBUST_Z v1.0",
         "parameters": {"window": 20, "min_history": 12, "threshold": 3.5, "high_if_score_at_least": 7.0}, "history_window": "previous 20 quarters", "seed": None},
        {"method": "M3", "name": "Change-point (PELT)", "version": "M3_PELT v1.0",
         "parameters": {"model": "l2", "penalty": 8.0, "min_size": 3, "min_relative_shift": 0.10, "min_duration_quarters": 4}, "history_window": "whole series", "seed": None},
        {"method": "M4", "name": "Peer divergence", "version": "M4_PEERS v1.0",
         "parameters": {"window": 20, "min_history": 12, "threshold": 3.5}, "history_window": "previous 20 quarters", "seed": None},
    ])
    write_json(d / "stage4_alerts.json", {
        "run_id": run_id, "alerts": alerts, "groups": groups,
        "ex01": {"control_id": "EX-01", "result": "PASS", "alerts_total": len(alerts), "complete": len(alerts), "incomplete": 0,
         "max_words": max(words(a["summary"]) for a in alerts), "detail": "Every alert has a reason, supporting values and a summary of at most 80 words."}})
    with (d / "stage4_alerts.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        cols = ["rank", "alert_id", "group_id", "series_id", "period", "method", "reason_code", "severity", "score", "threshold", "summary"]
        w.writerow(cols)
        for a in alerts:
            w.writerow([a[c] for c in cols])
    log = [{"stage": s, "event": e, "at": started, "message": m} for s, e, m in (
        ("load", "start", ""), ("load", "end", f"{rows_in} rows"), ("quality", "start", ""), ("quality", "end", "5 checks"),
        ("detect", "start", ""), ("detect", "end", f"{len(data_alerts)} raw alerts"), ("explain", "start", ""),
        ("explain", "end", f"{len(alerts)} alerts explained"), ("evidence", "start", ""), ("evidence", "end", "evidence v1"))]
    (d / "execution_log.jsonl").write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in log), encoding="utf-8")

    def evidence(version, missing, reviews_in):
        ev = d / f"evidence_v{version}"
        ev.mkdir(parents=True, exist_ok=True)
        sev = {s: sum(1 for a in alerts if a["severity"] == s) for s in ("High", "Medium", "Low")}
        meth = {m: sum(1 for a in alerts if a["method"] == m) for m in ("M0", "M1", "M2", "M3", "M4", "M5", "EV")}
        cur = {r["alert_id"]: r["status"] for r in reviews_in}
        stat = {s: 0 for s in ("New", "Confirmed anomaly", "Expected movement", "False positive", "Deferred")}
        for a in alerts:
            stat[cur.get(a["alert_id"], "New")] += 1
        write_json(ev / "summary_metrics.json", {
            "run_id": run_id, "evidence_version": version, "rows_loaded": rows_in,
            "checks": {"PASS": sum(1 for c in dq if c["result"] == "PASS") + 5, "WARN": sum(1 for c in dq if c["result"] == "WARN"), "FAIL": 0},
            "alerts_total": len(alerts), "alerts_by_severity": sev, "alerts_by_method": meth, "alerts_by_status": stat})
        write_json(ev / "environment.json", {"python": "3.12.10", "packages": {"pandas": "3.1.2", "numpy": "2.x", "streamlit": "1.68.0"},
                                              "git_commit": "no-git", "profile_version": "1.0", "catalogue_version": "1.1",
                                              "checklist_version": "1.0", "random_seeds": {"profile": 42}, "note": FAKE})
        with (ev / "alerts_dataset.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["alert_id", "severity", "reason_code", "review_status"])
            for a in alerts:
                w.writerow([a["alert_id"], a["severity"], a["reason_code"], cur.get(a["alert_id"], "New")])
        (ev / "report.html").write_text(
            f"<html><body style='font-family:sans-serif'><h1>AEGIS evidence report – SAMPLE DATA</h1>"
            f"<p>Run {run_id}, evidence v{version}. This is an invented sample report used to build the screens.</p>"
            f"<p>{len(alerts)} alerts (possible issues to review, not confirmed errors).</p></body></html>", encoding="utf-8")
        if "reproduce.md" not in " ".join(missing):
            (ev / "reproduce.md").write_text(f"# Reproduce {run_id}\n\n    python -m aegis replay {run_id}\n", encoding="utf-8")
        if version == 1 and an08 is not None:
            write_json(ev / "an08_alert.json", an08)
        n_items = 4 + 5 + 5 + 5 * 4 + 5 + 7 * len(alerts) + 3 + 3 + 2 + 12
        rev_items = sum(4 + (3 if r["status"] == "Deferred" else 1) for r in reviews_in)
        excl = [{"item_id": f"model.{m}.seed", "section": "model", "record": m, "field": "seed",
                 "reason": "The method has no random component, so no random seed applies."} for m in ("M1", "M2", "M3", "M4")]
        excl += [{"item_id": "reproducibility.run.replay_comparison", "section": "reproducibility", "record": "run",
                  "field": "replay_comparison", "reason": "Run not yet replayed."}]
        excl += [{"item_id": f"review.{a['alert_id']}.status", "section": "review", "record": a["alert_id"], "field": "status",
                  "reason": "Alert still New (no decision yet)."} for a in alerts if a["alert_id"] not in cur]
        missing = [{"item_id": "reproducibility.run.reproduce_md", "section": "reproducibility", "record": "run",
                    "field": "reproduce_md", "label": m, "required": True, "detail": "file not found"} for m in missing]
        denominator = n_items + rev_items
        numerator = denominator - len(missing)
        pct = round(100 * numerator / denominator, 2)
        files = []
        for p in sorted(d.rglob("*")):  # noqa: B007
            if p.is_file() and not (p.parent.name.startswith("evidence_v") and p.parent.name != ev.name) and p.name != "manifest.json":
                rel = p.relative_to(d).as_posix()
                if rel.startswith("evidence_v") and not rel.startswith(ev.name):
                    continue
                files.append({"path": rel, "format": p.suffix.lstrip(".") or "txt", "component": rel.split("/")[0].split("_")[0],
                              "sha256": sha(p), "size_bytes": p.stat().st_size, "created_at": ended, "status": "OK"})
        status = "COMPLETE" if not missing and pct >= 95 else "INCOMPLETE"
        write_json(ev / "completeness.json", {
            "run_id": run_id, "evidence_version": version, "checklist_version": "1.0", "numerator": numerator,
            "denominator": denominator, "pct": pct, "threshold_pct": 95, "status": status, "exclusions": excl,
            "missing": missing, "missing_count": len(missing), "missing_required_count": len(missing),
            "excluded_count": len(excl), "an08_alert_id": an08["alert_id"] if (version == 1 and an08) else None,
            "status_reason": ("All required evidence is present, no blocker missing." if status == "COMPLETE" else
                              f"{len(missing)} required item(s) missing, so the pack is incomplete whatever the percentage."),
            "blockers": [],
            "blocker_checks": [{"id": "input_copy", "label": "Saved input file and its hash (input/)", "ok": True, "detail": "present"},
                               {"id": "config_snapshot", "label": "Execution settings: profile and control catalogue (config_snapshot/)", "ok": True, "detail": "present"},
                               {"id": "environment", "label": "Software versions (environment.json)", "ok": True, "detail": "present"},
                               {"id": "manifest", "label": "File index (manifest.json)", "ok": True, "detail": "present"}],
            "sections": {sec: {"appendix_b": sec.replace("_", " ").capitalize(), "numerator": n, "denominator": n + (len(missing) if sec == "reproducibility" else 0),
                               "pct": 100.0 if sec != "reproducibility" or not missing else round(100 * n / (n + len(missing)), 2),
                               "excluded": 0, "missing": len(missing) if sec == "reproducibility" else 0}
                         for sec, n in (("run_identity", 4), ("input", 5), ("configuration", 5), ("model", 20), ("execution", 12),
                                        ("alerts", 7 * len(alerts)), ("review", rev_items), ("output", 3), ("reproducibility", 2), ("file_index", 14))},
            "trigger": "run" if version == 1 else "review", "created_at": ended})
        files.append({"path": f"{ev.name}/completeness.json", "format": "json", "sha256": sha(ev / "completeness.json"), "created_at": ended, "status": "present"})
        write_json(ev / "manifest.json", {"run_id": run_id, "evidence_version": version, "created_at": ended, "files": files,
                                          "file_count": len(files), "missing_count": 0, "evidence_status": status, "completion_pct": pct})

    evidence(1, v1_missing or [], [])
    if reviews:
        (d / "reviews.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in reviews), encoding="utf-8")
    else:
        (d / "reviews.jsonl").write_text("", encoding="utf-8")
    if v2:
        evidence(2, [], reviews or [])
    if frozen:
        write_json(d / "frozen.json", {"run_id": run_id, "frozen_at": "2026-12-14T09:40:02+01:00", "file": "stage4_alerts.json",
                                       "sha256": sha(d / "stage4_alerts.json"), "alert_count": len(alerts),
                                       "frozen_by": "sample.user"})
    if evaluation:
        write_json(d / "evaluation.json", evaluation(alerts))
    if replay:
        write_json(d / f"replay_{replay}.json", {
            "original_run_id": run_id, "replay_run_id": replay, "compared_at": "2026-12-14T09:47:31+01:00",
            "ids_identical": True, "identical": True, "alerts_original": len(alerts), "alerts_replay": len(alerts), "only_in_original": [],
            "only_in_replay": [], "scores_over_tolerance": [], "max_score_diff": 0.0, "tolerance": 1e-9})
    return alerts


def test_data():
    data = base_data()
    i = PERIODS.index
    # invented deliberate changes of the SAMPLE test set (not related to the real test set)
    data["DE.CREDIT"][i("2024-Q2")] = round(data["DE.CREDIT"][i("2024-Q2")] * 1.052, 3)
    data["FR.CREDIT"][i("2022-Q3")] = round(data["FR.CREDIT"][i("2022-Q3")] * 1.085, 3)
    for k in range(i("2018-Q1"), len(PERIODS)):
        data["IT.RATIO"][k] = round(data["IT.RATIO"][k] + 16.0, 1)
    data["ES.GAP"][i("2020-Q2")] = round(data["ES.GAP"][i("2020-Q2")] - 9.0, 4)
    v = data["GB.RATIO"][i("2015-Q2")]
    for k in range(i("2015-Q2"), i("2015-Q2") + 4):
        data["GB.RATIO"][k] = v
    data["IT.GAP"][i("2021-Q1")] = 182.5
    data["GB.CREDIT"][i("2012-Q3")] = round(data["GB.CREDIT"][i("2012-Q3")] * 1.004, 3)
    return data


def build_test_alerts(b: Builder):
    b.m2("DE.CREDIT", "2024-Q2")
    b.m4("DE.CREDIT", "2024-Q2", 5.1)
    b.dt03("FR", "2022-Q3")
    b.m2("FR.CREDIT", "2022-Q3")
    b.m3("IT.RATIO", "2018-Q1")
    b.m2("ES.GAP", "2020-Q2")
    b.dt02("GB.RATIO", "2015-Q2", 4)
    b.m4("US.CREDIT", "2020-Q2", 4.6)
    b.m0("US.GAP", "2019-Q3", "MISSING_PERIOD", "AN01", "DQ-01", "Medium",
         {"expected_periods_count": 66, "available_periods_count": 65}, ["Quarter 2019-Q3 is absent (65 of 66 quarters present)"],
         "The credit-to-GDP gap for the United States has no row for 2019-Q3: 65 of the 66 expected quarters are present. "
         "Checks that need this quarter could not use it. Please check whether the value was not published or was lost "
         "when the file was prepared.")
    b.m0("FR.RATIO", "2026-Q2", "MISSING_VALUE", "AN01", "DQ-01", "High",
         {"expected_periods_count": 66, "available_periods_count": 65}, ["Latest quarter 2026-Q2 has an empty value"],
         "The credit-to-GDP ratio for France has an empty value for 2026-Q2, the latest quarter. Because it is the most recent "
         "quarter, the severity is High. Please check whether the source has published it yet.")
    b.m0("ES.CREDIT", "2016-Q4", "DUPLICATE", "AN02", "DQ-02", "High",
         {"duplicate_count": 2, "duplicate_rows": [{"series_id": "ES.CREDIT", "period": "2016-Q4"}] * 2},
         ["2 rows for ES.CREDIT in 2016-Q4 (first kept)"],
         "Spain's credit series has 2 rows for 2016-Q4 instead of one. AEGIS kept the first row for the checks. Please check "
         "which row is right and remove the other at the source.")
    b.m0("IT.GAP", "2021-Q1", "OUT_OF_LIMITS", "AN03", "DQ-03", "High",
         {"limits": {"min": -150, "max": 150}}, ["Value 182.5 is above the upper limit 150"],
         "The credit-to-GDP gap for Italy in 2021-Q1 is 182.5, outside the plausible range of -150 to 150 set in the profile. "
         "The value was left out of the statistical checks. Please check the value at the source.", observed=182.5)


def evaluation_for(alerts):
    """Invented evaluation result of the SAMPLE test run (11 invented deliberate changes)."""
    def ids(prefix):
        return [a["alert_id"] for a in alerts if a["alert_id"].startswith(prefix)]
    errs = [
        ("E01", "Spike", "DE.CREDIT", "2024-Q2", "AN03-DE-CREDIT-2024Q2", ["M2", "M4"]),
        ("E02", "Cross-series inconsistency", "FR.CREDIT", "2022-Q3", "-FR-CREDIT-2022Q3", ["M1", "M2"]),
        ("E03", "Level shift", "IT.RATIO", "2018-Q1", "AN04-IT-RATIO-2018Q1", ["M3"]),
        ("E04", "Drop", "ES.GAP", "2020-Q2", "AN03-ES-GAP-2020Q2", ["M2"]),
        ("E05", "Stale values", "GB.RATIO", "2015-Q2", "AN05-GB-RATIO-2015Q2", ["M1"]),
        ("E06", "Deleted row", "US.GAP", "2019-Q3", "AN01-US-GAP-2019Q3", ["M0"]),
        ("E07", "Missing value", "FR.RATIO", "2026-Q2", "AN01-FR-RATIO-2026Q2", ["M0"]),
        ("E08", "Duplicate row", "ES.CREDIT", "2016-Q4", "AN02-ES-CREDIT-2016Q4", ["M0"]),
        ("E09", "Out of limits", "IT.GAP", "2021-Q1", "AN03-IT-GAP-2021Q1", ["M0"]),
        ("E10", "Small spike", "GB.CREDIT", "2012-Q3", None, []),
        ("E11", "Sign flip", "DE.GAP", "2013-Q1", None, []),
    ]
    rows = []
    for eid, typ, sid, per, pref, meth in errs:
        if pref and pref.startswith("-"):
            matched = [a["alert_id"] for a in alerts if pref in a["alert_id"]]
        else:
            matched = (ids(pref) + (ids("AN06-DE-CREDIT-2024Q2") if eid == "E01" else [])) if pref else []
        rows.append({"id": eid, "error_type": typ, "series_id": sid, "periods": [per], "expected_code": None,
                     "match_window": [per, per], "found": bool(matched), "methods": meth, "matching_alert_ids": sorted(matched)})
    data_alerts = [a for a in alerts if a["method"] != "EV"]
    matched_all = {x for r in rows for x in r["matching_alert_ids"]}
    unmatched = [{"alert_id": a["alert_id"], "series_id": a["series_id"], "period": a["period"], "method": a["method"],
                  "severity": a["severity"], "rank": a["rank"],
                  "note": "May be a genuine movement (COVID-19 quarter); still needs review."}
                 for a in data_alerts if a["alert_id"] not in matched_all]
    found = sum(r["found"] for r in rows)
    by_type = {}
    for r in rows:
        t = by_type.setdefault(r["error_type"], {"errors": 0, "found": 0, "missed": 0, "methods": {}})
        t["errors"] += 1
        t["found" if r["found"] else "missed"] += 1
    n_match = len(data_alerts) - len(unmatched)
    return {"run_id": alerts[0]["run_id"], "evaluated_at": "2026-12-14T09:41:15+01:00", "matching_rule_version": "1.0",
            "counts": {"errors_total": len(rows), "errors_found": found, "errors_missed": len(rows) - found,
                       "alerts_total": len(data_alerts), "alerts_matching": n_match, "alerts_unmatched": len(unmatched)},
            "recall": round(found / len(rows), 4), "precision": round(n_match / len(data_alerts), 4),
            "group_precision": 0.9, "errors": rows, "unmatched_alerts": unmatched, "by_error_type": by_type,
            "note": "SAMPLE DATA – invented result"}


def build_reference_alerts(b: Builder):
    b.m2("GB.RATIO", "2020-Q2")
    b.m2("ES.GAP", "2020-Q2")
    b.m4("US.CREDIT", "2020-Q2", 4.6)
    b.m2("IT.RATIO", "2020-Q2")
    b.m2("DE.RATIO", "2020-Q2")


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / "SAMPLE_DATA.txt").write_text(
        "SAMPLE DATA - NOT REAL RUNS. Invented numbers used to build the AEGIS screens before the backend existed.\n"
        "Rebuild with: python app/fixtures/build_sample_run.py\n", encoding="utf-8")
    ref = base_data()
    build_run("RUN-20261214-090512-reference-3b7e", "reference", "2026-12-14T09:05:12+01:00", "2026-12-14T09:05:31+01:00",
              ref, build_reference_alerts, clean_opts={})
    tdata = test_data()
    opts = {"drop": {("US.GAP", "2019-Q3")}, "blank": {("FR.RATIO", "2026-Q2"), ("IT.GAP", "2021-Q1")}, "dup_extra": {("ES.CREDIT", "2016-Q4")}}
    reviews = [
        {"alert_id": "AN03-DE-CREDIT-2024Q2-M2", "run_id": "RUN-20261214-091830-test-8c41", "version": 1, "status": "Confirmed anomaly",
         "reviewer_id": "reviewer.a", "decided_at": "2026-12-14T09:35:10+01:00",
         "reason": "No matching movement in other German series; jump reverses next quarter.",
         "proposed_action": "Ask the data team to check the 2024-Q2 extraction for DE credit.", "why_valid": None,
         "feedback_label": None, "information_needed": None, "follow_up_owner": None, "target_review_date": None},
        {"alert_id": "AN06-US-CREDIT-2020Q2-M4", "run_id": "RUN-20261214-091830-test-8c41", "version": 1, "status": "Expected movement",
         "reviewer_id": "reviewer.a", "decided_at": "2026-12-14T09:36:42+01:00",
         "reason": "US credit lines were drawn heavily in the COVID-19 quarter.",
         "proposed_action": None, "why_valid": "Known economic event (COVID-19 credit-line drawdowns, 2020-Q2).",
         "feedback_label": None, "information_needed": None, "follow_up_owner": None, "target_review_date": None},
    ]
    build_run("RUN-20261214-091830-test-8c41", "test", "2026-12-14T09:18:30+01:00", "2026-12-14T09:18:52+01:00",
              tdata, build_test_alerts, clean_opts=opts, reviews=reviews, frozen=True, evaluation=evaluation_for,
              replay="RUN-20261214-094702-test-71b2", v1_missing=["reproducibility: reproduce.md (evidence_v1/reproduce.md)"],
              v2=True, rows_in=1188)
    build_run("RUN-20261214-093002-test-d2a9", "test", "2026-12-14T09:30:02+01:00", "2026-12-14T09:30:21+01:00",
              tdata, build_test_alerts, clean_opts=opts, rows_in=1188)
    print("Sample runs written to", OUT)


if __name__ == "__main__":
    main()
