"""Make the AEGIS DEMO dataset: one example of every kind of possible issue AEGIS can flag.

This is NOT the official test set. The official test set (data/test/test_v1.csv) has random,
sealed error positions and is used for the evaluation. This demo file is for showing the app:
every injected issue is at a FIXED, PUBLIC position, written in an open answer key next to the file.
It never reads data/sealed/ and does not change any detection setting.

What it does:
1. Reads the untouched reference file (public BIS data) and checks it against its meta hash.
2. Injects one example of each kind of issue (list INJECTIONS below), at fixed positions.
3. Writes data/demo/demo_all_anomalies_v1.csv, its .meta.json (same format as an imported file,
   so the app and the CLI can run it) and the open answer key ANSWER_KEY_demo_v1.json / .md.

Nothing is overwritten: if an output exists the script stops, unless --force is given.

Usage (from the project root):
    python scripts/make_demo_all_anomalies.py [--force]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_reference import (  # noqa: E402
    DEFAULT_APP_SETTINGS,
    PROJECT_ROOT,
    format_value,
    load_yaml,
    period_index,
    rel,
    sha256_file,
)

GENERATOR_VERSION = "1.0"
PROFILE_PATH = PROJECT_ROOT / "config" / "profile_bis_credit_v1.1.yaml"
OUT_DIR = PROJECT_ROOT / "data" / "demo"
OUT_NAME = "demo_all_anomalies_v1"

# One example of each kind of possible issue. Positions are fixed and public (demo only).
# Rules followed: periods 2015-Q1..2026-Q2, at most one injection per series (except the level
# shift, applied to CREDIT and RATIO of the same country so the implied GDP stays the same).
INJECTIONS: list[dict] = [
    {"id": "DEMO-01", "kind": "missing_period", "label": "Missing row (a quarter is absent)",
     "series_id": "FR.GAP", "periods": ["2019-Q2"], "expected": "AN01 MISSING_PERIOD (DQ-01)"},
    {"id": "DEMO-02", "kind": "missing_latest_period", "label": "Latest quarter missing (late data)",
     "series_id": "US.GAP", "periods": ["2026-Q2"],
     "expected": "AN01 MISSING_PERIOD, High because it is the latest quarter (DQ-01) + timeliness note (DQ-04)"},
    {"id": "DEMO-03", "kind": "missing_value", "label": "Empty value (row kept, number blank)",
     "series_id": "DE.GAP", "periods": ["2017-Q1"], "expected": "AN01 MISSING_VALUE (DQ-01)"},
    {"id": "DEMO-04", "kind": "duplicate_row", "label": "Duplicate row (same series and quarter twice)",
     "series_id": "ES.RATIO", "periods": ["2021-Q3"], "expected": "AN02 DUPLICATE (DQ-02)"},
    {"id": "DEMO-05", "kind": "out_of_limits", "label": "Value outside plausible limits",
     "series_id": "GB.GAP", "periods": ["2016-Q2"], "new_value": 180.0,
     "expected": "OUT_OF_LIMITS (DQ-03): GAP limits are -150..150; value excluded from detection"},
    {"id": "DEMO-06", "kind": "spike", "label": "Single-value spike (up)",
     "series_id": "IT.GAP", "periods": ["2016-Q4"], "spreads": 8.0, "sign": +1,
     "expected": "AN03 UNUSUAL_CHANGE (M2 robust z, DT-01); peer divergence AN06 may also appear"},
    {"id": "DEMO-07", "kind": "drop", "label": "Single-value drop (down)",
     "series_id": "ES.GAP", "periods": ["2023-Q2"], "spreads": 8.0, "sign": -1,
     "expected": "AN03 UNUSUAL_CHANGE (M2 robust z, DT-01); peer divergence AN06 may also appear"},
    {"id": "DEMO-08", "kind": "level_shift", "label": "Sustained level shift (+25% for 8 quarters)",
     "series_id": "GB.CREDIT", "also_series_id": "GB.RATIO",
     "periods": ["2017-Q1", "2017-Q2", "2017-Q3", "2017-Q4", "2018-Q1", "2018-Q2", "2018-Q3", "2018-Q4"],
     "multiplier": 1.25,
     "expected": "AN04 LEVEL_SHIFT (M3 change-point, DT-01) on GB.CREDIT and GB.RATIO, + M5 isolation forest 'For info' alert; implied GDP unchanged so no AN07"},
    {"id": "DEMO-09", "kind": "stale", "label": "Repeated value (series not refreshed)",
     "series_id": "FR.RATIO", "periods": ["2023-Q1", "2023-Q2", "2023-Q3"],
     "expected": "AN05 STALE_SERIES (M1 rule DT-02): 4 identical values in a row from 2022-Q4"},
    {"id": "DEMO-10", "kind": "peer_divergence", "label": "Country jumps unlike its 5 peers (+6%, level kept)",
     "series_id": "DE.CREDIT", "periods": ["2024-Q3"],
     "also_series_id": "DE.RATIO", "step_pct": 6.0,
     "expected": "AN06 PEER_DIVERGENCE (M4, DT-04); may also show as AN03/AN04; implied GDP unchanged"},
    {"id": "DEMO-11", "kind": "cross_series", "label": "Credit and ratio disagree",
     "series_id": "ES.CREDIT", "periods": ["2019-Q3"], "multiplier": 1.10,
     "expected": "AN07 CROSS_SERIES (M1 rule DT-03): implied GDP moves about 10% (limit 6%); AN03 may also appear"},
    {"id": "DEMO-12", "kind": "unusual_combination", "label": "Unusual mix of movements (all 3 series at once)",
     "series_id": "US.CREDIT", "also_series_id": "US.RATIO", "gap_series_id": "US.GAP", "periods": ["2015-Q3"],
     "multiplier": 1.04,
     "expected": "AN03 (M2) on the 3 US series at once + AN06 (M4); the M5 'For info' alert is shown on DEMO-08"},
]


def robust_spread(values: pd.Series, change: str, end_idx: int, window: int) -> float:
    """MAD x 1.4826 of the quarterly changes over the `window` quarters before position end_idx."""
    v = values.iloc[max(0, end_idx - window - 1):end_idx].astype(float).to_numpy()
    ch = 100 * np.diff(np.log(v)) if change == "log_pct" else np.diff(v)
    med = np.median(ch)
    return float(1.4826 * np.median(np.abs(ch - med)))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true", help="replace existing demo outputs")
    args = ap.parse_args()

    app = load_yaml(DEFAULT_APP_SETTINGS)
    profile = load_yaml(PROFILE_PATH)
    ref_csv = PROJECT_ROOT / app["datasets"]["reference"]["file"]
    ref_meta = json.loads((PROJECT_ROOT / app["datasets"]["reference"]["meta"]).read_text(encoding="utf-8"))
    ref_hash = sha256_file(ref_csv)
    if ref_hash != ref_meta["sha256"]:
        print("STOP: the reference file does not match its recorded hash.")
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_csv, out_meta = OUT_DIR / f"{OUT_NAME}.csv", OUT_DIR / f"{OUT_NAME}.meta.json"
    key_json, key_md = OUT_DIR / "ANSWER_KEY_demo_v1.json", OUT_DIR / "ANSWER_KEY_demo_v1.md"
    if not args.force and any(p.exists() for p in (out_csv, out_meta, key_json, key_md)):
        print("STOP: demo outputs already exist (nothing is overwritten). Use --force to rebuild.")
        return 1

    df = pd.read_csv(ref_csv, dtype=str, keep_default_na=False)
    df["_ord"] = df["period"].map(period_index)
    decimals = {k: v["decimals"] for k, v in profile["series"].items()}
    changes = {k: v["change"] for k, v in profile["series"].items()}
    window = profile["detection"]["robust_z"]["window"]

    def rows(sid: str, periods: list[str]) -> pd.Index:
        idx = df.index[(df["series_id"] == sid) & (df["period"].isin(periods))]
        if len(idx) != len(periods):
            raise SystemExit(f"STOP: {sid} {periods} not all found in the reference.")
        return idx

    def series_values(sid: str) -> pd.DataFrame:
        return df[df["series_id"] == sid].sort_values("_ord")

    def set_val(i, x: float) -> None:
        df.at[i, "value"] = format_value(x, decimals[df.at[i, "series"]])

    key = []
    drop_idx: list = []
    dup_rows: list = []
    for inj in INJECTIONS:
        sid, periods, kind = inj["series_id"], inj["periods"], inj["kind"]
        idx = rows(sid, periods)
        before = {df.at[i, "period"]: df.at[i, "value"] for i in idx}
        params: dict = {}
        if kind in ("missing_period", "missing_latest_period"):
            drop_idx.extend(idx)
        elif kind == "missing_value":
            df.loc[idx, "value"] = ""
        elif kind == "duplicate_row":
            dup_rows.append(df.loc[idx].copy())
        elif kind == "out_of_limits":
            set_val(idx[0], inj["new_value"])
        elif kind in ("spike", "drop"):
            s = series_values(sid)
            pos = list(s.index).index(idx[0])
            spread = robust_spread(s["value"], changes[s["series"].iloc[0]], pos, window)
            shift = inj["sign"] * inj["spreads"] * spread
            set_val(idx[0], float(df.at[idx[0], "value"]) + shift)
            params = {"robust_spread": round(spread, 6), "spreads": inj["spreads"], "shift": round(shift, 6)}
        elif kind == "level_shift":
            for s2 in (sid, inj["also_series_id"]):
                for i in rows(s2, periods):
                    set_val(i, float(df.at[i, "value"]) * inj["multiplier"])
            params = {"multiplier": inj["multiplier"], "applied_to": [sid, inj["also_series_id"]]}
        elif kind == "stale":
            s = series_values(sid)
            prev = s.loc[s["_ord"] == period_index(periods[0]) - 1, "value"].iloc[0]
            df.loc[idx, "value"] = prev
            params = {"repeated_value": prev, "from_period": s.loc[s["_ord"] == period_index(periods[0]) - 1,
                                                                 "period"].iloc[0]}
        elif kind == "peer_divergence":
            # Credit (and ratio, so implied GDP is unchanged) grow an extra step_pct each quarter,
            # then stay at the higher level: the country moves unlike its peers for several quarters.
            for s2 in (sid, inj["also_series_id"]):
                s = series_values(s2)
                start = period_index(periods[0])
                for i in s.index[s["_ord"] >= start]:
                    k = min(int(df.at[i, "_ord"]) - start + 1, len(periods))
                    set_val(i, float(df.at[i, "value"]) * (1 + inj["step_pct"] / 100) ** k)
            params = {"extra_growth_pct_per_quarter": inj["step_pct"], "quarters": len(periods),
                      "applied_to": [sid, inj["also_series_id"]], "note": "later quarters keep the higher level"}
        elif kind == "cross_series":
            set_val(idx[0], float(df.at[idx[0], "value"]) * inj["multiplier"])
            params = {"multiplier": inj["multiplier"], "ratio_unchanged": sid.split(".")[0] + ".RATIO"}
        elif kind == "unusual_combination":
            # Credit and ratio both +4% (implied GDP unchanged), gap +3 robust spreads: each move is
            # modest alone, the combination in one quarter is unusual.
            for s2 in (sid, inj["also_series_id"]):
                for i in rows(s2, periods):
                    set_val(i, float(df.at[i, "value"]) * inj["multiplier"])
            g = series_values(inj["gap_series_id"])
            gi = rows(inj["gap_series_id"], periods)[0]
            spread = robust_spread(g["value"], "diff", list(g.index).index(gi), window)
            set_val(gi, float(df.at[gi, "value"]) + 3 * spread)
            params = {"multiplier": inj["multiplier"], "gap_shift": round(3 * spread, 6),
                      "applied_to": [sid, inj["also_series_id"], inj["gap_series_id"]]}
        after = {df.at[i, "period"]: df.at[i, "value"] for i in idx}
        key.append({"id": inj["id"], "kind": kind, "label": inj["label"], "series_id": sid,
                    "country": sid.split(".")[0], "series": sid.split(".")[1], "periods": periods,
                    "original_values": before,
                    "new_values": "row deleted" if kind.startswith("missing_period") or kind == "missing_latest_period"
                    else ("row duplicated" if kind == "duplicate_row" else after),
                    "parameters": params, "expected_flag": inj["expected"]})

    df = df.drop(index=drop_idx)
    for d in dup_rows:
        pos = df.index.get_loc(d.index[0])
        df = pd.concat([df.iloc[:pos + 1], d, df.iloc[pos + 1:]])
    df = df.drop(columns="_ord")
    df.to_csv(out_csv, index=False, lineterminator="\n")

    tz = ZoneInfo(profile["review"]["timezone"])
    now = datetime.now(tz)
    digest = sha256_file(out_csv)
    meta = {
        "dataset_name": "imported", "version": "demo_v1", "schema_version": "1.0",
        "file_name": out_csv.name, "sha256": digest, "row_count": int(len(df)),
        "columns": [c for c in df.columns], "created_at": now.isoformat(timespec="seconds"),
        "download_date": ref_meta.get("download_date"),
        "sources": [{"dataset": "reference", "file": rel(ref_csv), "sha256": ref_hash}] + ref_meta.get("sources", []),
        "label": "DEMO - one example of every possible issue (open answer key)",
        "countries": sorted(df["country"].unique().tolist()), "series": sorted(df["series"].unique().tolist()),
        "periods": {"first": profile["periods"]["first"], "last": profile["periods"]["last"]},
        "generator": f"scripts/make_demo_all_anomalies.py v{GENERATOR_VERSION}",
        "note": "Demo file, not the official test set. Answer key is public: ANSWER_KEY_demo_v1.json.",
    }
    out_meta.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    key_json.write_text(json.dumps({"dataset": out_csv.name, "sha256": digest, "generator_version": GENERATOR_VERSION,
                                    "created_at": meta["created_at"], "injections": key},
                                   indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [f"# Demo dataset – answer key (public)\n",
          f"File: `data/demo/{out_csv.name}` ({len(df)} rows, SHA-256 `{digest[:16]}…`).",
          "Made by `scripts/make_demo_all_anomalies.py` from the untouched reference file (public BIS data).",
          "This is a **demo file, not the official test set**: positions are fixed and public. "
          "Every flag AEGIS raises is a *possible issue* for a reviewer to check, never a confirmed error.\n",
          "| # | Kind of issue | Series | Quarter(s) | What was changed | Expected flag |", "|---|---|---|---|---|---|"]
    for k in key:
        per = k["periods"][0] if len(k["periods"]) == 1 else f"{k['periods'][0]} → {k['periods'][-1]}"
        if isinstance(k["new_values"], str):
            what = k["new_values"]
        else:
            first = k["periods"][0]
            what = f"{k['original_values'][first] or '(empty)'} → {k['new_values'][first] or '(empty)'}"
            if len(k["periods"]) > 1:
                what += " (first quarter shown)"
        md.append(f"| {k['id']} | {k['label']} | {k['series_id']} | {per} | {what} | {k['expected_flag']} |")
    md += ["", "Not in a data file: **AN08 evidence incomplete** is about the evidence pack of a run, not the data. "
           "Load failures (wrong columns, bad period format) stop the run before any check, so they are not mixed in here.",
           "", "Reference data also contains genuine unusual movements (COVID 2020, inflation 2021-2023): "
           "alerts there are expected and are not injected issues."]
    key_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"OK: {rel(out_csv)} ({len(df)} rows), {len(key)} injected issues; answer key {rel(key_md)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
