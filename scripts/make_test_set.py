"""Make the AEGIS test dataset and its sealed error register (FR-DATA-04, FR-DATA-05).

What it does, in order:
1. Checks the reference file against its meta hash (stops if different) and records its hash.
2. Copies the reference and injects the 11 deliberate errors of docs/01_ANALYSIS.md section 7.1
   at RANDOM positions chosen with numpy.random.default_rng(seed) (seed argument, default 20261214).
3. Writes the test file + its meta (NO error information) and the sealed error register + its hash.
4. Runs self-checks and prints ONLY aggregated results (counts per error type, hashes, pass/fail).
   Positions, series, periods and values are never printed (test fairness, CLAUDE.md rule 3).

Nothing is overwritten: if an output exists the script stops, unless --force is given.

Usage (from the project root):
    .venv\\Scripts\\python scripts\\make_test_set.py [--seed 20261214] [--force]
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
import math
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_reference import (  # noqa: E402  (same folder helper functions)
    DEFAULT_APP_SETTINGS,
    DEFAULT_PROFILE,
    PROJECT_ROOT,
    format_value,
    load_yaml,
    period_index,
    rel,
    sha256_file,
)

GENERATOR_VERSION = "1.0"
DEFAULT_SEED = 20261214
DEFAULT_SEALED_DIR = PROJECT_ROOT / "data" / "sealed"

# Test design of docs/01_ANALYSIS.md section 7.1 (types, counts and ranges; positions are random).
# This is the specification of the test generator, versioned with GENERATOR_VERSION and copied
# into the sealed register. It is deliberately independent of the detection settings.
ERROR_PLAN: list[dict] = [
    {"error_type": "single_value_spike_or_drop", "label": "Single-value spike or drop", "count": 3,
     "expected_anomaly_code": "AN03", "series": ["CREDIT", "RATIO", "GAP"],
     "how": "Shift 1 value by k x robust spread of quarterly changes, k uniform in [4, 8], random sign",
     "k_range": [4.0, 8.0]},
    {"error_type": "sustained_level_shift", "label": "Sustained level shift", "count": 2,
     "expected_anomaly_code": "AN04", "series": ["CREDIT", "RATIO"],
     "how": "Multiply 4 consecutive quarters by 1 +/- p, p uniform in [15%, 30%]",
     "length": 4, "pct_range": [15.0, 30.0]},
    {"error_type": "repeated_value", "label": "Repeated value (stale)", "count": 2,
     "expected_anomaly_code": "AN05", "series": ["CREDIT", "RATIO", "GAP"],
     "how": "Copy the previous quarter's value into L consecutive quarters, L in {2, 3, 4}",
     "length_range": [2, 4]},
    {"error_type": "missing_row", "label": "Missing row", "count": 1,
     "expected_anomaly_code": "AN01", "series": ["CREDIT", "RATIO", "GAP"],
     "how": "Delete one quarterly row (identifying fields recorded)"},
    {"error_type": "missing_value", "label": "Missing value", "count": 1,
     "expected_anomaly_code": "AN01", "series": ["CREDIT", "RATIO", "GAP"],
     "how": "Keep the row, empty the value"},
    {"error_type": "cross_series_inconsistency", "label": "Cross-series inconsistency", "count": 1,
     "expected_anomaly_code": "AN07", "series": ["CREDIT"], "linked_series": "RATIO",
     "how": "Change CREDIT by +/- p, p uniform in [8%, 12%], RATIO of the same country and quarter unchanged",
     "pct_range": [8.0, 12.0]},
    {"error_type": "duplicate_row", "label": "Duplicate row", "count": 1,
     "expected_anomaly_code": "AN02", "series": ["CREDIT", "RATIO", "GAP"],
     "how": "Duplicate one row exactly (the copy is placed right after the original)"},
]
CONSTRAINTS = {
    "first_period": "2015-Q1",
    "last_period": "2026-Q1",
    "min_quarters_between_errors_same_series": 5,   # "no two errors on the same series within 4 quarters"
    "history_and_next_quarter_required": True,
    "spread_window_quarters": 20,
    "mad_scale": 1.4826,
    "max_draw_attempts": 10000,
}


class GenError(Exception):
    pass


def to_period(idx: int) -> str:
    return f"{idx // 4}-Q{idx % 4 + 1}"


def change(cur: float, prev: float, kind: str) -> float:
    if kind == "log_pct":
        return 100.0 * math.log(cur / prev)
    return cur - prev


def robust_spread(values: list[float], t: int, kind: str, window: int, scale: float) -> tuple[float, int]:
    """1.4826 x MAD of the (up to) `window` quarterly changes before position t (change into t excluded)."""
    changes = [change(values[j], values[j - 1], kind) for j in range(max(1, t - window), t)]
    arr = np.asarray(changes, dtype=float)
    mad = float(np.median(np.abs(arr - np.median(arr))))
    return scale * mad, len(changes)


# --------------------------------------------------------------------------- generator
class Generator:
    def __init__(self, ref: pd.DataFrame, profile: dict, seed: int):
        self.profile = profile
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.columns = ref.columns.tolist()
        self.series_ids = sorted(ref["series_id"].unique())
        self.rows: dict[str, list[list[str]]] = {}
        for sid in self.series_ids:
            part = ref[ref["series_id"] == sid].sort_values("period")
            self.rows[sid] = part.values.tolist()
        self.periods = [r[self.columns.index("period")] for r in self.rows[self.series_ids[0]]]
        self.pidx = [period_index(p) for p in self.periods]
        self.vcol = self.columns.index("value")
        self.original = {sid: [r[self.vcol] for r in rows] for sid, rows in self.rows.items()}
        self.values = copy.deepcopy(self.original)          # text values, modified in place
        self.deleted: set[tuple[str, int]] = set()
        self.duplicated: set[tuple[str, int]] = set()
        self.occupied: dict[str, list[tuple[int, int]]] = {}
        lo = period_index(CONSTRAINTS["first_period"])
        hi = period_index(CONSTRAINTS["last_period"])
        self.pos_lo = self.pidx.index(lo)
        self.pos_hi = self.pidx.index(hi)
        if self.pos_hi + 1 >= len(self.periods):
            raise GenError("No next quarter after the last allowed period.")
        self.errors: list[dict] = []

    # -- helpers
    def meta_of(self, sid: str) -> tuple[str, str, dict]:
        country, series = sid.split(".", 1)
        return country, series, self.profile["series"][series]

    def conflicts(self, sid: str, start: int, end: int) -> bool:
        gap = CONSTRAINTS["min_quarters_between_errors_same_series"]
        for a, b in self.occupied.get(sid, []):
            if max(start, a) - min(end, b) < gap:
                return True
        return False

    def occupy(self, sid: str, start: int, end: int) -> None:
        self.occupied.setdefault(sid, []).append((start, end))

    def fv(self, sid: str, t: int) -> float:
        return float(self.original[sid][t])

    def draw_position(self, plan: dict, length: int) -> tuple[str, int]:
        eligible = [s for s in self.series_ids if s.split(".", 1)[1] in plan["series"]]
        sid = eligible[int(self.rng.integers(len(eligible)))]
        start = int(self.rng.integers(self.pos_lo, self.pos_hi - length + 2))  # last modified <= pos_hi
        return sid, start

    def base_record(self, plan: dict, sid: str, start: int, end: int) -> dict:
        country, series, spec = self.meta_of(sid)
        periods = [self.periods[t] for t in range(start, end + 1)]
        return {
            "error_type": plan["error_type"],
            "error_type_label": plan["label"],
            "expected_anomaly_code": plan["expected_anomaly_code"],
            "series_id": sid,
            "country": country,
            "series": series,
            "unit": spec["unit"],
            "periods": periods,
            "first_period": periods[0],
            "last_period": periods[-1],
            "next_period": self.periods[end + 1],
            "match_window": {"first": periods[0],
                             "last": periods[0] if plan["error_type"] == "missing_row" else self.periods[end + 1],
                             "rule": "FR-EVAL-02 (evaluation code is authoritative)"},
        }

    # -- one attempt per error type; returns record or None (redraw)
    def try_spike(self, plan, sid, t):
        _, series, spec = self.meta_of(sid)
        vals = [float(v) for v in self.original[sid]]
        spread, used = robust_spread(vals, t, spec["change"], CONSTRAINTS["spread_window_quarters"],
                                     CONSTRAINTS["mad_scale"])
        if not spread > 0:
            return None
        k = float(self.rng.uniform(*plan["k_range"]))
        sign = 1 if self.rng.random() < 0.5 else -1
        shift = sign * k * spread
        x = vals[t]
        new = x * math.exp(shift / 100.0) if spec["change"] == "log_pct" else x + shift
        new_txt = format_value(new, spec["decimals"])
        if new_txt == self.original[sid][t] or not self.within_limits(float(new_txt), spec):
            return None
        rec = self.base_record(plan, sid, t, t)
        rec.update({
            "expected_reason_code": "POINT_SPIKE" if sign > 0 else "POINT_DROP",
            "action": "shift_value",
            "original_values": [{"period": self.periods[t], "value": x}],
            "new_values": [{"period": self.periods[t], "value": float(new_txt)}],
            "parameters": {"sign": sign, "k_multiplier": round(k, 6), "robust_spread": spread,
                           "spread_window_used": used, "change_kind": spec["change"],
                           "shift_in_change_units": shift, "mad_scale": CONSTRAINTS["mad_scale"],
                           "spread_based_on": "reference values, changes before the period"},
        })
        self.values[sid][t] = new_txt
        return rec

    def try_level(self, plan, sid, t):
        _, _, spec = self.meta_of(sid)
        n = plan["length"]
        pct = float(self.rng.uniform(*plan["pct_range"]))
        sign = 1 if self.rng.random() < 0.5 else -1
        mult = 1.0 + sign * pct / 100.0
        new_txt = [format_value(self.fv(sid, j) * mult, spec["decimals"]) for j in range(t, t + n)]
        if any(nt == self.original[sid][j] for nt, j in zip(new_txt, range(t, t + n))):
            return None
        if not all(self.within_limits(float(v), spec) for v in new_txt):
            return None
        rec = self.base_record(plan, sid, t, t + n - 1)
        rec.update({
            "expected_reason_code": "PERSISTENT_SHIFT",
            "action": "multiply",
            "original_values": [{"period": self.periods[j], "value": self.fv(sid, j)} for j in range(t, t + n)],
            "new_values": [{"period": self.periods[j], "value": float(v)} for j, v in zip(range(t, t + n), new_txt)],
            "parameters": {"direction": sign, "pct": round(pct, 6), "multiplier": mult, "quarters": n},
        })
        for j, v in zip(range(t, t + n), new_txt):
            self.values[sid][j] = v
        return rec

    def try_stale(self, plan, sid, t, n):
        src = self.original[sid][t - 1]
        if any(self.original[sid][j] == src for j in range(t, t + n)):
            return None                                     # every listed quarter must really change
        rec = self.base_record(plan, sid, t, t + n - 1)
        rec.update({
            "expected_reason_code": "STALE_SERIES",
            "action": "copy_previous",
            "original_values": [{"period": self.periods[j], "value": self.fv(sid, j)} for j in range(t, t + n)],
            "new_values": [{"period": self.periods[j], "value": float(src)} for j in range(t, t + n)],
            "parameters": {"quarters_overwritten": n, "copied_from_period": self.periods[t - 1],
                           "copied_value": float(src), "identical_run_length": n + 1},
        })
        for j in range(t, t + n):
            self.values[sid][j] = src
        return rec

    def try_missing_row(self, plan, sid, t):
        row = dict(zip(self.columns, self.rows[sid][t]))
        rec = self.base_record(plan, sid, t, t)
        rec.update({
            "expected_reason_code": "MISSING_PERIOD",
            "action": "delete_row",
            "deleted_row": row,
            "original_values": [{"period": self.periods[t], "value": self.fv(sid, t)}],
            "new_values": [],
            "parameters": {"rows_deleted": 1},
        })
        self.deleted.add((sid, t))
        return rec

    def try_missing_value(self, plan, sid, t):
        rec = self.base_record(plan, sid, t, t)
        rec.update({
            "expected_reason_code": "MISSING_VALUE",
            "action": "empty_value",
            "original_values": [{"period": self.periods[t], "value": self.fv(sid, t)}],
            "new_values": [{"period": self.periods[t], "value": None}],
            "parameters": {"value_emptied": True},
        })
        self.values[sid][t] = ""
        return rec

    def try_cross(self, plan, sid, t):
        country, _, spec = self.meta_of(sid)
        other = f"{country}.{plan['linked_series']}"
        if self.conflicts(other, t, t):
            return None
        pct = float(self.rng.uniform(*plan["pct_range"]))
        sign = 1 if self.rng.random() < 0.5 else -1
        mult = 1.0 + sign * pct / 100.0
        new_txt = format_value(self.fv(sid, t) * mult, spec["decimals"])
        if new_txt == self.original[sid][t] or not self.within_limits(float(new_txt), spec):
            return None
        rec = self.base_record(plan, sid, t, t)
        rec.update({
            "expected_reason_code": "CROSS_SERIES_INCONSISTENCY",
            "action": "change_credit_only",
            "other_series_id": other,
            "original_values": [{"period": self.periods[t], "value": self.fv(sid, t)}],
            "new_values": [{"period": self.periods[t], "value": float(new_txt)}],
            "parameters": {"direction": sign, "pct": round(pct, 6), "multiplier": mult,
                           "other_series_value_unchanged": self.fv(other, t)},
        })
        self.values[sid][t] = new_txt
        self.occupy(other, t, t)
        return rec

    def try_duplicate(self, plan, sid, t):
        rec = self.base_record(plan, sid, t, t)
        rec.update({
            "expected_reason_code": "DUPLICATE",
            "action": "duplicate_row",
            "duplicated_row": dict(zip(self.columns, self.rows[sid][t])),
            "original_values": [{"period": self.periods[t], "value": self.fv(sid, t)}],
            "new_values": [{"period": self.periods[t], "value": self.fv(sid, t)}],
            "parameters": {"copies_added": 1},
        })
        self.duplicated.add((sid, t))
        return rec

    @staticmethod
    def within_limits(x: float, spec: dict) -> bool:
        lo, hi = spec["limits"].get("min"), spec["limits"].get("max")
        return (lo is None or x >= lo) and (hi is None or x <= hi)

    def inject_all(self) -> None:
        for plan in ERROR_PLAN:
            for _ in range(plan["count"]):
                rec = None
                for _attempt in range(CONSTRAINTS["max_draw_attempts"]):
                    et = plan["error_type"]
                    if et == "sustained_level_shift":
                        length = plan["length"]
                    elif et == "repeated_value":
                        length = int(self.rng.integers(plan["length_range"][0], plan["length_range"][1] + 1))
                    else:
                        length = 1
                    sid, t = self.draw_position(plan, length)
                    end = t + length - 1
                    if self.conflicts(sid, t, end):
                        continue
                    if et == "single_value_spike_or_drop":
                        rec = self.try_spike(plan, sid, t)
                    elif et == "sustained_level_shift":
                        rec = self.try_level(plan, sid, t)
                    elif et == "repeated_value":
                        rec = self.try_stale(plan, sid, t, length)
                    elif et == "missing_row":
                        rec = self.try_missing_row(plan, sid, t)
                    elif et == "missing_value":
                        rec = self.try_missing_value(plan, sid, t)
                    elif et == "cross_series_inconsistency":
                        rec = self.try_cross(plan, sid, t)
                    elif et == "duplicate_row":
                        rec = self.try_duplicate(plan, sid, t)
                    if rec is not None:
                        self.occupy(sid, t, end)
                        break
                if rec is None:
                    raise GenError(f"Could not place an error of type {plan['error_type']}.")
                rec = {"error_id": f"E{len(self.errors) + 1:02d}", **rec}
                self.errors.append(rec)

    def build_rows(self) -> list[list[str]]:
        out = []
        for sid in self.series_ids:
            for t, row in enumerate(self.rows[sid]):
                if (sid, t) in self.deleted:
                    continue
                new = list(row)
                new[self.vcol] = self.values[sid][t]
                out.append(new)
                if (sid, t) in self.duplicated:
                    out.append(list(new))
        return out


# --------------------------------------------------------------------------- checks (aggregated output only)
def self_checks(gen: Generator, ref: pd.DataFrame, test: pd.DataFrame) -> list[tuple[str, bool]]:
    counts = Counter(e["error_type"] for e in gen.errors)
    n_del, n_dup, n_empty = counts["missing_row"], counts["duplicate_row"], counts["missing_value"]
    checks = []
    checks.append(("11 errors injected, counts per type as planned",
                   len(gen.errors) == sum(p["count"] for p in ERROR_PLAN)
                   and all(counts[p["error_type"]] == p["count"] for p in ERROR_PLAN)))
    checks.append(("test row count = reference - deleted + duplicated",
                   len(test) == len(ref) - n_del + n_dup))
    checks.append(("empty values only where a value was emptied",
                   int((test["value"] == "").sum()) == n_empty and int((ref["value"] == "").sum()) == 0))
    checks.append(("exactly one exact duplicate row",
                   int(test.duplicated().sum()) == n_dup
                   and int(test.duplicated(["series_id", "period"]).sum()) == n_dup))
    ref_keys = set(zip(ref["series_id"], ref["period"]))
    test_keys = set(zip(test["series_id"], test["period"]))
    checks.append(("exactly one (series_id, period) missing, none added",
                   len(ref_keys - test_keys) == n_del and not (test_keys - ref_keys)))
    # every changed cell is in the register, and every register value is in the file
    t_d = test.drop_duplicates(["series_id", "period"]).set_index(["series_id", "period"])["value"]
    r_d = ref.set_index(["series_id", "period"])["value"]
    common = r_d.index.intersection(t_d.index)
    changed = {k for k in common if r_d[k] != t_d[k]}
    expected = set()
    ok_vals = True
    for e in gen.errors:
        if e["action"] in ("delete_row", "duplicate_row"):
            continue
        for nv in e["new_values"]:
            key = (e["series_id"], nv["period"])
            expected.add(key)
            got = t_d.get(key)
            ok_vals &= (got == "") if nv["value"] is None else (got != "" and float(got) == nv["value"])
    checks.append(("changed cells = register cells, values match", changed == expected and ok_vals))
    # constraints
    lo, hi = period_index(CONSTRAINTS["first_period"]), period_index(CONSTRAINTS["last_period"])
    in_window = all(lo <= period_index(p) <= hi for e in gen.errors for p in e["periods"])
    last_available = period_index(gen.periods[-1])
    next_ok = all(period_index(e["last_period"]) + 1 <= last_available for e in gen.errors)
    spans: dict[str, list[tuple[int, int]]] = {}
    for e in gen.errors:
        span = (period_index(e["first_period"]), period_index(e["last_period"]))
        spans.setdefault(e["series_id"], []).append(span)
        if e.get("other_series_id"):
            spans.setdefault(e["other_series_id"], []).append(span)
    gap = CONSTRAINTS["min_quarters_between_errors_same_series"]
    sep_ok = True
    for lst in spans.values():
        lst.sort()
        for (a1, b1), (a2, b2) in zip(lst, lst[1:]):
            sep_ok &= (a2 - b1) >= gap
    checks.append(("periods within 2015-Q1..2026-Q1, next quarter available", in_window and next_ok))
    checks.append(("no two errors on the same series within 4 quarters", sep_ok))
    checks.append(("column order and sort order (series_id, period) kept",
                   test.columns.tolist() == ref.columns.tolist()
                   and test[["series_id", "period"]].apply(tuple, axis=1).tolist()
                   == sorted(test[["series_id", "period"]].apply(tuple, axis=1).tolist())))
    # value text formatting consistent with the reference rule
    fmt_ok = True
    for series, spec in gen.profile["series"].items():
        part = test.loc[(test["series"] == series) & (test["value"] != ""), "value"]
        fmt_ok &= all(format_value(float(v), spec["decimals"]) == v for v in part)
    checks.append(("value formatting = profile decimals rule (same as reference)", fmt_ok))
    return checks


def write_csv(rows: list[list[str]], columns: list[str], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(columns)
        w.writerows(rows)


def write_json(obj: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Make the AEGIS test dataset and sealed error register.")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED, help=f"random seed (default {DEFAULT_SEED})")
    ap.add_argument("--profile", default=str(DEFAULT_PROFILE))
    ap.add_argument("--app-settings", default=str(DEFAULT_APP_SETTINGS), help="dataset paths")
    ap.add_argument("--sealed-dir", default=str(DEFAULT_SEALED_DIR), help="folder for the sealed register")
    ap.add_argument("--version", default="v1")
    ap.add_argument("--force", action="store_true", help="allow overwriting existing outputs (avoid)")
    args = ap.parse_args(argv)

    profile_path = Path(args.profile).resolve()
    profile = load_yaml(profile_path)
    settings = load_yaml(Path(args.app_settings).resolve())
    ref_csv = PROJECT_ROOT / settings["datasets"]["reference"]["file"]
    ref_meta_path = PROJECT_ROOT / settings["datasets"]["reference"]["meta"]
    test_csv = PROJECT_ROOT / settings["datasets"]["test"]["file"]
    test_meta_path = PROJECT_ROOT / settings["datasets"]["test"]["meta"]
    sealed = Path(args.sealed_dir).resolve()
    reg_path = sealed / f"error_register_{args.version}.json"
    hash_path = sealed / "REGISTER_HASH.txt"

    for p in (test_csv, test_meta_path, reg_path, hash_path):
        if p.exists() and not args.force:
            print(f"STOP: {rel(p)} already exists. Nothing is overwritten; pass --force explicitly.",
                  file=sys.stderr)
            return 2

    ref_meta = json.loads(ref_meta_path.read_text(encoding="utf-8"))
    ref_hash_before = sha256_file(ref_csv)
    if ref_hash_before != ref_meta["sha256"]:
        print("STOP: reference file hash differs from its meta.", file=sys.stderr)
        return 1
    ref = pd.read_csv(ref_csv, dtype=str, keep_default_na=False)
    if len(ref) != ref_meta["row_count"]:
        print("STOP: reference row count differs from its meta.", file=sys.stderr)
        return 1

    try:
        gen = Generator(ref, profile, args.seed)
        gen.inject_all()
    except GenError as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        return 1
    rows = gen.build_rows()
    write_csv(rows, gen.columns, test_csv)
    test_hash = sha256_file(test_csv)
    tz = ZoneInfo(profile["review"]["timezone"])
    now = datetime.now(tz).isoformat(timespec="seconds")

    test_meta = {k: copy.deepcopy(v) for k, v in ref_meta.items()}
    test_meta.update({
        "dataset_name": "test",
        "version": args.version,
        "file_name": test_csv.name,
        "sha256": test_hash,
        "row_count": len(rows),
        "created_at": now,
        "generator": {"script": "scripts/make_test_set.py", "version": GENERATOR_VERSION},
        "derived_from": {"file": rel(ref_csv), "sha256": ref_hash_before},
    })
    write_json(test_meta, test_meta_path)

    by_type = Counter(e["error_type"] for e in gen.errors)
    register = {
        "register_name": "AEGIS error register (answer key) - SEALED",
        "register_version": args.version,
        "warning": "Sealed. Never read by pipeline or detection code. Open only for evaluation after freeze.",
        "created_at": now,
        "generator": {"script": "scripts/make_test_set.py", "version": GENERATOR_VERSION},
        "seed": args.seed,
        "rng": f"numpy.random.default_rng (PCG64), numpy {np.__version__}",
        "profile": {"file": rel(profile_path), "sha256": sha256_file(profile_path)},
        "reference": {"file": rel(ref_csv), "sha256": ref_hash_before, "row_count": len(ref)},
        "test": {"file": rel(test_csv), "sha256": test_hash, "row_count": len(rows)},
        "plan": ERROR_PLAN,
        "constraints": CONSTRAINTS,
        "error_count": len(gen.errors),
        "counts_by_type": dict(by_type),
        "errors": gen.errors,
    }
    write_json(register, reg_path)
    reg_hash = sha256_file(reg_path)
    hash_path.write_text(f"{reg_hash}  {reg_path.name}\n", encoding="utf-8", newline="\n")

    # ---- self-checks (aggregated output only, never positions)
    test = pd.read_csv(test_csv, dtype=str, keep_default_na=False)
    checks = self_checks(gen, ref, test)
    ref_hash_after = sha256_file(ref_csv)
    checks.append(("reference file unchanged (hash before = after)", ref_hash_after == ref_hash_before))
    checks.append(("test meta sha256 = test file", json.loads(test_meta_path.read_text("utf-8"))["sha256"]
                   == sha256_file(test_csv)))
    checks.append(("test hash differs from reference hash", test_hash != ref_hash_before))
    checks.append(("test meta has no error information",
                   set(test_meta) == set(ref_meta)
                   and not any(w in json.dumps(test_meta).lower() for w in ("error", "seed", "inject"))))
    reg_text = hash_path.read_text(encoding="utf-8").split()[0]
    checks.append(("register is valid JSON and REGISTER_HASH.txt matches",
                   reg_text == sha256_file(reg_path) and isinstance(json.loads(reg_path.read_text("utf-8")), dict)))

    print(f"Wrote {rel(test_csv)} ({len(rows)} rows), {rel(test_meta_path)}, and the sealed register (not shown).")
    print("Errors per type: " + ", ".join(f"{p['error_type']}={by_type[p['error_type']]}" for p in ERROR_PLAN)
          + f" (total {len(gen.errors)})")
    print(f"seed: {args.seed}")
    print(f"reference sha256: {ref_hash_before}")
    print(f"test sha256:      {test_hash}")
    print(f"register sha256:  {reg_hash}")
    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    print(f"Self-checks: {len(checks) - len(failed)}/{len(checks)} passed")
    if args.force:
        print("NOTE: --force was used.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
