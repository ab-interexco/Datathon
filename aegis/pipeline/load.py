"""Stage 1 - Load: read a saved tidy dataset and run controls LD-01..LD-05.

SRS: FR-LOAD-01 (load the dataset named in the run request), FR-LOAD-02 (LD-01 required columns,
LD-02 types and formats, LD-03 hash vs dataset meta, LD-04 row count, LD-05 data age),
FR-LOAD-03 (stage1_load.json), FR-LOAD-04 (LD-01/02/03 FAIL -> run stops with FAILED_LOAD),
FR-EVD-08 (exact copy of the input + hash in input/), FR-EVD-12 (file written as soon as the stage
ends). Settings come from the profile (``load.*``) and the catalogue; nothing is hard-coded (NFR-01).

Values are read as text and parsed one by one: an empty cell stays a missing value (NaN), while text
that is not a number is an LD-02 failure (never silently turned into NaN).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from aegis import io_utils
from aegis.context import RunContext, rel_to_root
from aegis.models import CheckResult

STAGE_FILE = "stage1_load.json"
BLOCKING_CONTROLS = ("LD-01", "LD-02", "LD-03")  # FR-LOAD-04
MAX_AFFECTED_LISTED = 200  # keeps stage1_load.json readable on a badly corrupted file


@dataclass
class LoadOutput:
    """Result of stage 1. ``df`` has the required columns; ``value`` is float (NaN = empty cell)."""

    df: Optional[pd.DataFrame]
    checks: list[CheckResult]
    ok: bool
    sha256: Optional[str]
    rows: int
    meta: dict = field(default_factory=dict)
    failure_reason: str = ""


def _check(ctx: RunContext, control_id: str, result: str, detail: str,
           affected: Optional[list[dict]] = None) -> CheckResult:
    try:
        name = ctx.catalogue.control(control_id).name
    except KeyError:
        name = control_id
    return CheckResult(control_id=control_id, name=name, result=result, detail=detail,
                       affected=(affected or [])[:MAX_AFFECTED_LISTED])


def _read_meta(meta_file: Optional[Path]) -> tuple[dict, str]:
    """Dataset meta as a dict, plus a problem message ('' if fine)."""
    if meta_file is None:
        return {}, "no dataset description file (meta) was given"
    if not Path(meta_file).is_file():
        return {}, f"the dataset description file was not found: {rel_to_root(Path(meta_file))}"
    try:
        meta = io_utils.read_json(meta_file)
    except (OSError, ValueError) as exc:
        return {}, f"the dataset description file could not be read: {exc}"
    if not isinstance(meta, dict):
        return {}, "the dataset description file does not contain a set of named fields"
    return meta, ""


def _parse_value(text: str) -> tuple[Optional[float], bool]:
    """(value, ok). Empty text -> (None, True). Non-numeric or non-finite text -> (None, False)."""
    s = text.strip()
    if s == "":
        return None, True
    try:
        v = float(s)
    except ValueError:
        return None, False
    if not math.isfinite(v):
        return None, False
    return v, True


def _parse_date(text: Any) -> Optional[date]:
    if text is None:
        return None
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def stage_load(ctx: RunContext, dataset_file: str | Path, meta_file: str | Path | None) -> LoadOutput:
    """Run stage 1 on ``dataset_file`` (FR-LOAD-01..04) and write ``stage1_load.json``.

    The input file (and its meta, if any) is first copied into ``input/`` with its SHA-256, even when
    the file later fails a control, so the evidence pack always shows what was received.
    """
    profile = ctx.profile
    ls = profile.load
    dataset_file = Path(dataset_file)
    meta_path = Path(meta_file) if meta_file else None
    checks: list[CheckResult] = []
    load_ts = ctx.now_iso()

    # Saved input (FR-EVD-08): exact copy + .sha256
    _, digest = ctx.copy_input(dataset_file)
    if meta_path is not None and meta_path.is_file():
        ctx.copy_file(meta_path, f"input/{meta_path.name}")
    meta, meta_problem = _read_meta(meta_path)
    if meta_problem:
        ctx.warn("load", f"Dataset description: {meta_problem}")

    # ---- read as text
    df_text: Optional[pd.DataFrame] = None
    read_problem = ""
    try:
        df_text = pd.read_csv(dataset_file, dtype=str, keep_default_na=False, na_filter=False,
                              encoding="utf-8-sig")
    except UnicodeDecodeError:
        read_problem = "the file is not UTF-8 text"
    except pd.errors.EmptyDataError:
        read_problem = "the file is empty"
    except pd.errors.ParserError as exc:
        read_problem = f"the file is not a valid comma-separated file ({exc})"
    rows = 0 if df_text is None else int(len(df_text))

    # ---- LD-01 required columns
    required = list(ls.required_columns)
    if df_text is None:
        checks.append(_check(ctx, "LD-01", "FAIL", f"The file could not be read: {read_problem}."))
    else:
        cols = [str(c) for c in df_text.columns]
        missing = [c for c in required if c not in cols]
        extra = [c for c in cols if c not in required]
        if missing:
            checks.append(_check(
                ctx, "LD-01", "FAIL",
                f"{len(missing)} required column(s) missing: {', '.join(missing)}. "
                f"Columns found: {', '.join(cols)}.",
                [{"missing_column": c} for c in missing]))
        else:
            note = f" Extra columns ignored: {', '.join(extra)}." if extra else ""
            checks.append(_check(ctx, "LD-01", "PASS",
                                 f"All {len(required)} required columns are present.{note}"))

    # ---- LD-02 types and formats
    df: Optional[pd.DataFrame] = None
    ld01_ok = checks[-1].result == "PASS"
    if not ld01_ok:
        checks.append(_check(ctx, "LD-02", "FAIL",
                             "Not checked because the required columns are not available (LD-01)."))
    else:
        assert df_text is not None
        pattern = re.compile(ls.period_pattern)
        bad: list[dict] = []
        n_bad_period = n_bad_value = n_bad_id = 0
        values: list[Optional[float]] = []
        id_cols = [c for c in ("series_id", "country", "series") if c in required]
        for i, rec in enumerate(df_text[required].itertuples(index=False, name=None)):
            r = dict(zip(required, rec))
            row_no = i + 1
            if not pattern.match(r["period"]):
                n_bad_period += 1
                bad.append({"row": row_no, "series_id": r.get("series_id"), "field": "period",
                            "text": r["period"]})
            v, ok = _parse_value(r["value"])
            if not ok:
                n_bad_value += 1
                bad.append({"row": row_no, "series_id": r.get("series_id"),
                            "period": r["period"], "field": "value", "text": r["value"]})
            for c in id_cols:
                if r[c].strip() == "":
                    n_bad_id += 1
                    bad.append({"row": row_no, "period": r["period"], "field": c, "text": ""})
            values.append(v)
        if bad:
            checks.append(_check(
                ctx, "LD-02", "FAIL",
                f"{n_bad_period} badly formed period(s) (expected the form YYYY-Qn), "
                f"{n_bad_value} value(s) that are neither a number nor empty, "
                f"{n_bad_id} empty identifier(s).", bad))
        else:
            n_empty = sum(1 for v in values if v is None)
            checks.append(_check(
                ctx, "LD-02", "PASS",
                f"All {rows} periods are well formed and every value is a number or empty "
                f"({n_empty} empty value(s), checked in stage 2)."))
            df = df_text[required].copy()
            for c in required:
                if c != "value":
                    df[c] = df[c].astype(str)
            df["value"] = pd.Series([float("nan") if v is None else v for v in values],
                                    index=df.index, dtype="float64")

    # ---- LD-03 source integrity
    recorded = meta.get("sha256") if meta else None
    if not recorded:
        checks.append(_check(ctx, "LD-03", "FAIL",
                             f"No recorded file hash to compare with: {meta_problem or 'the dataset description has no sha256'}. "
                             f"Hash of the file received: {digest}."))
    elif str(recorded).lower() == digest:
        checks.append(_check(ctx, "LD-03", "PASS",
                             f"The file hash equals the recorded hash ({digest})."))
    else:
        checks.append(_check(ctx, "LD-03", "FAIL",
                             f"The file has changed since it was saved: hash received {digest}, "
                             f"hash recorded {recorded}."))

    # ---- LD-04 row count
    expected = int(ls.expected_rows)
    dev_pct = 100.0 * abs(rows - expected) / expected
    detail = (f"{rows} rows received, {expected} expected; difference {dev_pct:.2f}% "
              f"(tolerance {ls.row_tolerance_pct:g}%).")
    checks.append(_check(ctx, "LD-04", "PASS" if dev_pct <= ls.row_tolerance_pct else "WARN", detail))

    # ---- LD-05 data age
    run_date = ctx.started_at.date()
    dl_text = meta.get("download_date") if meta else None
    dl = _parse_date(dl_text)
    age_days: Optional[int] = None
    if dl is None:
        checks.append(_check(ctx, "LD-05", "WARN",
                             "The download date of the data is not recorded, so its age cannot be "
                             "checked."))
    else:
        age_days = (run_date - dl).days
        max_age = int(ls.max_data_age_days)
        if age_days < 0:
            checks.append(_check(ctx, "LD-05", "WARN",
                                 f"The download date {dl.isoformat()} is after the run date "
                                 f"{run_date.isoformat()}."))
        else:
            checks.append(_check(
                ctx, "LD-05", "PASS" if age_days <= max_age else "WARN",
                f"Data downloaded on {dl.isoformat()}, {age_days} day(s) before the run "
                f"(maximum {max_age})."))

    by_id = {c.control_id: c for c in checks}
    failed_blocking = [cid for cid in BLOCKING_CONTROLS if by_id[cid].result == "FAIL"]
    ok = not failed_blocking
    failure_reason = ""
    if failed_blocking:
        failure_reason = "; ".join(f"{cid}: {by_id[cid].detail}" for cid in failed_blocking)
    for c in checks:
        if c.result == "WARN":
            ctx.warn("load", f"{c.control_id} {c.name}: {c.detail}", control_id=c.control_id)

    # ---- stage1_load.json (FR-LOAD-03)
    sources = meta.get("sources") if isinstance(meta.get("sources"), list) else []
    source_urls = [s.get("url") for s in sources if isinstance(s, dict) and s.get("url")]
    if not source_urls:  # fall back to the profile's source list
        source_urls = [s.url for s in profile.sources]
    payload = {
        "run_id": ctx.run_id,
        "stage": "load",
        "dataset": ctx.request.dataset,
        "dataset_name": meta.get("dataset_name"),
        "dataset_version": meta.get("version"),
        "file_name": dataset_file.name,
        "input_copy": f"input/{dataset_file.name}",
        "meta_file": meta_path.name if meta_path is not None else None,
        "source_urls": source_urls,
        "sources": sources,
        "download_date": dl_text,
        "schema_version": meta.get("schema_version"),
        "sha256": digest,
        "recorded_sha256": recorded,
        "load_timestamp": load_ts,
        "row_count": rows,
        "expected_rows": expected,
        "data_age_days": age_days,
        "columns": [] if df_text is None else [str(c) for c in df_text.columns],
        "checks": checks,
        "ok": ok,
        "failure_reason": failure_reason,
    }
    ctx.write_json(STAGE_FILE, payload)
    return LoadOutput(df=df if ok else None, checks=checks, ok=ok, sha256=digest, rows=rows,
                      meta=meta, failure_reason=failure_reason)


__all__ = ["LoadOutput", "stage_load", "STAGE_FILE"]
