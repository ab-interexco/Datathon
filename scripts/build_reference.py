"""Build the AEGIS reference dataset from the saved BIS downloads (FR-DATA-02, FR-DATA-03).

What it does, in order:
1. Reads the use-case profile (default config/profile_bis_credit_v1.0.yaml).
2. Checks the SHA-256 of every raw zip against the profile AND data/raw/SOURCE_RECORD.md.
   Stops if any hash differs.
3. Reads each zip member directly in memory (nothing is extracted, data/raw/ is never modified).
4. Cleans headers (text before ":") and codes (text before ": "), drops rows with empty TIME_PERIOD.
   The BIS format rules are shared with the web import: aegis/data/bis_flat.py.
5. Applies the series filters, countries and period window of the profile.
6. Writes the tidy file (columns of SRS 7.1, sorted by series_id then period, values exactly as in
   the source text) and its meta JSON (docs/INTERFACES.md section 1).

Nothing is overwritten: if an output exists the script stops, unless --force is given.

Usage (from the project root):
    .venv\\Scripts\\python scripts\\build_reference.py [--profile PATH] [--force]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from aegis.data.bis_flat import (COUNTRY_COLUMN, PERIOD_COLUMN, VALUE_COLUMN, clean_cell,  # noqa: E402
                                 clean_header, quarter_index)

GENERATOR_VERSION = "1.0"
SCHEMA_VERSION = "1.0"
DEFAULT_PROFILE = PROJECT_ROOT / "config" / "profile_bis_credit_v1.0.yaml"
DEFAULT_APP_SETTINGS = PROJECT_ROOT / "config" / "app_settings_v1.0.yaml"
SOURCE_RECORD = PROJECT_ROOT / "data" / "raw" / "SOURCE_RECORD.md"


class BuildError(Exception):
    """A check failed; the message says what and where."""


# --------------------------------------------------------------------------- helpers
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(path: Path) -> str:
    """Project-relative POSIX path (stable across Windows and Linux)."""
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def period_index(period: str) -> int:
    idx = quarter_index(period)
    if idx is None:
        raise BuildError(f"Invalid period '{period}' (expected YYYY-Qn).")
    return idx


def load_yaml(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def recorded_hashes() -> dict[str, str]:
    """File name -> SHA-256 from the table in data/raw/SOURCE_RECORD.md."""
    out: dict[str, str] = {}
    if not SOURCE_RECORD.exists():
        return out
    for line in SOURCE_RECORD.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 5:
            continue
        name = next((c for c in cells if c.endswith(".zip")), None)
        digest = next((c for c in cells if re.fullmatch(r"[0-9a-f]{64}", c)), None)
        if name and digest:
            out[name] = digest
    return out


def verify_sources(profile: dict) -> list[dict]:
    """Check each raw zip against the profile and SOURCE_RECORD.md. Stop on any difference."""
    record = recorded_hashes()
    verified = []
    for src in profile["sources"]:
        path = PROJECT_ROOT / src["file"]
        if not path.exists():
            raise BuildError(f"Raw file missing: {src['file']}")
        actual = sha256_file(path)
        expected_profile = src["sha256"]
        expected_record = record.get(path.name)
        if expected_record is None:
            raise BuildError(f"{path.name} not listed in data/raw/SOURCE_RECORD.md")
        if actual != expected_profile or actual != expected_record:
            raise BuildError(
                f"Hash mismatch for {src['file']}: actual {actual}, profile {expected_profile}, "
                f"SOURCE_RECORD {expected_record}. Stopping (raw data must never change)."
            )
        verified.append(dict(src, sha256=actual))
    return verified


def read_bis_zip(path: Path, member: str) -> pd.DataFrame:
    """Read a BIS flat CSV from inside its zip, as text, with clean headers and codes."""
    with zipfile.ZipFile(path) as zf:
        with zf.open(member) as fh:
            df = pd.read_csv(io.TextIOWrapper(fh, encoding="utf-8"), dtype=str,
                             keep_default_na=False, na_filter=False)
    df.columns = [clean_header(c) for c in df.columns]
    for col in df.columns:
        df[col] = df[col].map(lambda v, c=col: clean_cell(c, v))
    return df[df[PERIOD_COLUMN] != ""].copy()


def format_value(x: float, decimals: int) -> str:
    """Shortest text of a value rounded to `decimals` (BIS style: no trailing zeros)."""
    s = f"{round(x, decimals):.{decimals}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# --------------------------------------------------------------------------- build
def build(profile: dict, sources: list[dict]) -> tuple[pd.DataFrame, dict]:
    countries = {str(k): v for k, v in profile["countries"].items()}
    first, last = profile["periods"]["first"], profile["periods"]["last"]
    i_first, i_last = period_index(first), period_index(last)
    src_by_ds = {s["dataset"]: s for s in sources}

    raw_cache: dict[str, pd.DataFrame] = {}
    frames, units = [], {}
    for series, spec in profile["series"].items():
        ds = spec["dataset"]
        if ds not in raw_cache:
            s = src_by_ds[ds]
            raw_cache[ds] = read_bis_zip(PROJECT_ROOT / s["file"], s["member"])
        df = raw_cache[ds]
        mask = df[COUNTRY_COLUMN].isin(list(countries))
        for col, val in spec["filters"].items():
            if col not in df.columns:
                raise BuildError(f"Filter column {col} not found in {ds}")
            mask &= df[col] == str(val)
        sel = df[mask].copy()
        sel["_pi"] = sel[PERIOD_COLUMN].map(period_index)
        sel = sel[(sel["_pi"] >= i_first) & (sel["_pi"] <= i_last)]

        src_unit = {}
        for c in sorted(sel[COUNTRY_COLUMN].unique()):
            part = sel[sel[COUNTRY_COLUMN] == c]
            src_unit[c] = {
                "UNIT_MEASURE": sorted(part["UNIT_MEASURE"].unique().tolist()) if "UNIT_MEASURE" in part else [],
                "UNIT_MULT": sorted(part["UNIT_MULT"].unique().tolist()) if "UNIT_MULT" in part else [],
            }
        units[series] = {
            "unit": spec["unit"],
            "label": spec["label"],
            "decimals": spec["decimals"],
            "change": spec.get("change"),
            "source_units_by_country": src_unit,
        }
        frames.append(pd.DataFrame({
            "series_id": sel[COUNTRY_COLUMN] + "." + series,
            "country": sel[COUNTRY_COLUMN],
            "series": series,
            "source_dataset": ds,
            "unit": spec["unit"],
            "period": sel[PERIOD_COLUMN],
            "value": sel[VALUE_COLUMN],
        }))
    out = pd.concat(frames, ignore_index=True)
    out = out.sort_values(["series_id", "period"], kind="mergesort").reset_index(drop=True)
    columns = list(profile["load"]["required_columns"])
    return out[columns], units


def self_check(df: pd.DataFrame, profile: dict) -> list[str]:
    """Return a list of problems (empty = all good)."""
    problems = []
    expected_rows = profile["load"]["expected_rows"]
    n_q = profile["periods"]["expected_quarters_per_series"]
    if len(df) != expected_rows:
        problems.append(f"row count {len(df)} != expected {expected_rows}")
    if list(df.columns) != list(profile["load"]["required_columns"]):
        problems.append(f"columns {list(df.columns)} != required")
    if df.duplicated(["series_id", "period"]).any():
        problems.append("duplicate (series_id, period) rows in source selection")
    sizes = df.groupby("series_id").size()
    if (sizes != n_q).any():
        problems.append(f"series with != {n_q} quarters: {sizes[sizes != n_q].to_dict()}")
    expected_ids = {f"{c}.{s}" for c in profile["countries"] for s in profile["series"]}
    if set(df["series_id"]) != expected_ids:
        problems.append("series_id set differs from countries x series of the profile")
    if (df["value"] == "").any():
        problems.append(f"{int((df['value'] == '').sum())} empty values")
    pat = re.compile(profile["load"]["period_pattern"])
    if not df["period"].map(lambda p: bool(pat.match(p))).all():
        problems.append("period not matching period_pattern")
    for series, spec in profile["series"].items():
        vals = pd.to_numeric(df.loc[df["series"] == series, "value"], errors="coerce")
        if vals.isna().any():
            problems.append(f"{series}: non-numeric values")
        lo, hi = spec["limits"].get("min"), spec["limits"].get("max")
        if lo is not None and (vals < lo).any():
            problems.append(f"{series}: values below min limit")
        if hi is not None and (vals > hi).any():
            problems.append(f"{series}: values above max limit")
    return problems


def format_report(df: pd.DataFrame, profile: dict) -> dict[str, int]:
    """Count values whose source text differs from the profile formatting rule (information only)."""
    out = {}
    for series, spec in profile["series"].items():
        part = df.loc[df["series"] == series, "value"]
        out[series] = int(sum(format_value(float(v), spec["decimals"]) != v for v in part))
    return out


def write_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(df.columns.tolist())
        w.writerows(df.itertuples(index=False, name=None))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the AEGIS reference dataset from the raw BIS zips.")
    ap.add_argument("--profile", default=str(DEFAULT_PROFILE), help="use-case profile YAML")
    ap.add_argument("--app-settings", default=str(DEFAULT_APP_SETTINGS), help="app settings YAML (output paths)")
    ap.add_argument("--version", default="v1", help="dataset version label written in the meta (default v1)")
    ap.add_argument("--force", action="store_true", help="allow overwriting existing outputs (avoid: nothing is overwritten)")
    args = ap.parse_args(argv)

    profile_path = Path(args.profile).resolve()
    profile = load_yaml(profile_path)
    settings = load_yaml(Path(args.app_settings).resolve())
    out_csv = PROJECT_ROOT / settings["datasets"]["reference"]["file"]
    out_meta = PROJECT_ROOT / settings["datasets"]["reference"]["meta"]

    for p in (out_csv, out_meta):
        if p.exists() and not args.force:
            print(f"STOP: {rel(p)} already exists. Nothing is overwritten; create a new version "
                  f"or pass --force explicitly.", file=sys.stderr)
            return 2

    try:
        sources = verify_sources(profile)
        print("Raw zip hashes: OK (match profile and SOURCE_RECORD.md)")
        df, units = build(profile, sources)
        problems = self_check(df, profile)
    except BuildError as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        return 1
    if problems:
        for p in problems:
            print(f"CHECK FAILED: {p}", file=sys.stderr)
        return 1

    write_csv(df, out_csv)
    csv_hash = sha256_file(out_csv)
    tz = ZoneInfo(profile["review"]["timezone"])
    download_dates = sorted({str(s["download_date"]) for s in sources})
    meta = {
        "dataset_name": "reference",
        "version": args.version,
        "schema_version": SCHEMA_VERSION,
        "file_name": out_csv.name,
        "sha256": csv_hash,
        "row_count": int(len(df)),
        "columns": df.columns.tolist(),
        "created_at": datetime.now(tz).isoformat(timespec="seconds"),
        "download_date": download_dates[-1],
        "sources": [
            {"dataset": s["dataset"], "file": s["file"], "member": s["member"], "url": s["url"],
             "sha256": s["sha256"], "download_date": str(s["download_date"])}
            for s in sources
        ],
        "filters": {k: {"dataset": v["dataset"], "filters": {fk: str(fv) for fk, fv in v["filters"].items()}}
                    for k, v in profile["series"].items()},
        "countries": {str(k): v for k, v in profile["countries"].items()},
        "periods": {"first": profile["periods"]["first"], "last": profile["periods"]["last"]},
        "units": units,
        "generator": {
            "script": "scripts/build_reference.py",
            "version": GENERATOR_VERSION,
            "profile": rel(profile_path),
            "profile_id": profile["profile"]["id"],
            "profile_version": str(profile["profile"]["version"]),
            "profile_sha256": sha256_file(profile_path),
        },
        "derived_from": None,
    }
    out_meta.parent.mkdir(parents=True, exist_ok=True)
    with open(out_meta, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(meta, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    # Post-write checks
    if sha256_file(out_csv) != meta["sha256"]:
        print("CHECK FAILED: csv hash changed after writing", file=sys.stderr)
        return 1
    reread = pd.read_csv(out_csv, dtype=str, keep_default_na=False)
    if (len(reread) != meta["row_count"] or list(reread.columns) != meta["columns"]
            or reread.astype(str).values.tolist() != df.astype(str).values.tolist()):
        print("CHECK FAILED: re-read file differs from built data", file=sys.stderr)
        return 1

    print(f"Wrote {rel(out_csv)}: {len(df)} rows, {df['series_id'].nunique()} series, "
          f"{profile['periods']['first']}..{profile['periods']['last']}")
    print(f"Wrote {rel(out_meta)}")
    print(f"reference sha256: {csv_hash}")
    print(f"Values whose source text differs from the profile decimals rule (info): {format_report(df, profile)}")
    if args.force:
        print("NOTE: --force was used.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
