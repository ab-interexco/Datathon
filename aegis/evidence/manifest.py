"""Evidence manifest: index of every file of a run with format, SHA-256, size, time and status.

SRS: FR-EVD-02 (manifest: relative path, format, SHA-256, created_at, status), FR-EVD-10 / EV-03
(integrity re-check against the manifest), NFR-06 (append-only: logs may grow, never change).
Technical design section 6 ("File index" component of brief Appendix B).

Statuses of a manifest entry:
    OK        file present and hashed when the evidence version was built
    MISSING   file expected by the checklist but absent (sha256 null)
"""
from __future__ import annotations

import hashlib
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Iterable, Optional

from aegis import io_utils

STATUS_OK = "OK"
STATUS_MISSING = "MISSING"

_FORMATS = {
    ".json": "json",
    ".jsonl": "jsonl",
    ".csv": "csv",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".html": "html",
    ".pdf": "pdf",
    ".md": "markdown",
    ".sha256": "sha256",
    ".txt": "text",
}

# Brief Appendix B component of a run file (used by the report and the UI; technical design §6).
_COMPONENTS = [
    ("run.json", "Run identity"),
    ("input/", "Input"),
    ("stage1_load.json", "Input"),
    ("config_snapshot/", "Configuration"),
    ("model_evidence.json", "Model"),
    ("stage3_detect.json", "Model"),
    ("execution_log.jsonl", "Execution"),
    ("stage2_quality.json", "Execution"),
    ("stage2_clean.csv", "Execution"),
    ("stage4_alerts.json", "Alerts"),
    ("stage4_alerts.csv", "Alerts"),
    ("reviews.jsonl", "Review"),
    ("ai_suggestions.jsonl", "Review"),  # AI reviewer assistant log (D-070, D-071)
    ("model_opinions.jsonl", "Review"),  # experimental model opinion log (D-074)
    ("frozen.json", "Evaluation"),
    ("evaluation.", "Evaluation"),
    ("replay_", "Reproducibility"),
]
_EVIDENCE_COMPONENTS = {
    "manifest.json": "File index",
    "completeness.json": "File index",
    "environment.json": "Reproducibility",
    "reproduce.md": "Reproducibility",
    "summary_metrics.json": "Output",
    "alerts_dataset.csv": "Output",
    "report.html": "Output",
    "report.pdf": "Output",
    "an08_alert.json": "Alerts",
}

_SKIP_SUFFIXES = (".tmp",)
_SKIP_PARTS = ("__pycache__",)


def file_format(rel: str) -> str:
    """Format label from the file extension (json, jsonl, csv, yaml, html, markdown, sha256 ...)."""
    suffix = Path(rel).suffix.lower()
    return _FORMATS.get(suffix, suffix.lstrip(".") or "file")


def component_for(rel: str) -> str:
    """Brief Appendix B component a run file belongs to (plain label)."""
    parts = rel.split("/")
    if parts[0].startswith("evidence_v"):
        name = parts[-1]
        return _EVIDENCE_COMPONENTS.get(name, "Output")
    for prefix, comp in _COMPONENTS:
        if rel.startswith(prefix):
            return comp
    return "Other"


def file_time(path: Path, tz: Optional[tzinfo]) -> str:
    """Last write time of the file (file-system time), ISO 8601 in the profile time zone."""
    ts = path.stat().st_mtime
    dt = datetime.fromtimestamp(ts, tz) if tz is not None else datetime.fromtimestamp(ts).astimezone()
    return dt.isoformat(timespec="seconds")


def sha256_prefix(path: Path, n_bytes: int) -> str:
    """SHA-256 of the first n_bytes of a file (append-only check of logs, NFR-06)."""
    h = hashlib.sha256()
    remaining = int(n_bytes)
    with open(path, "rb") as fh:
        while remaining > 0:
            chunk = fh.read(min(1024 * 1024, remaining))
            if not chunk:
                break
            h.update(chunk)
            remaining -= len(chunk)
    return h.hexdigest()


def list_run_files(run_dir: Path, exclude_prefixes: Iterable[str] = ()) -> list[str]:
    """Relative POSIX paths of all files of a run (sorted), skipping temp files and the excluded
    prefixes (e.g. the evidence version being built)."""
    run_dir = Path(run_dir)
    excl = tuple(exclude_prefixes)
    out: list[str] = []
    for p in io_utils.iter_files(run_dir):
        rel = p.relative_to(run_dir).as_posix()
        if rel.endswith(_SKIP_SUFFIXES) or any(s in rel.split("/") for s in _SKIP_PARTS):
            continue
        if excl and rel.startswith(excl):
            continue
        out.append(rel)
    return out


def entry_for(run_dir: Path, rel: str, tz: Optional[tzinfo]) -> dict:
    """Manifest entry of one existing file (FR-EVD-02)."""
    p = Path(run_dir) / rel
    return {
        "path": rel,
        "format": file_format(rel),
        "component": component_for(rel),
        "sha256": io_utils.sha256_file(p),
        "size_bytes": p.stat().st_size,
        "created_at": file_time(p, tz),
        "status": STATUS_OK,
    }


def missing_entry(rel: str, label: str = "") -> dict:
    """Manifest entry of an expected file that is absent."""
    return {
        "path": rel,
        "format": file_format(rel),
        "component": component_for(rel),
        "sha256": None,
        "size_bytes": None,
        "created_at": None,
        "status": STATUS_MISSING,
        "note": label or "Expected file not found",
    }


def compare_entry(run_dir: Path, entry: dict, append_only: Iterable[str] = ()) -> dict:
    """Re-check one manifest entry against the file on disk (EV-03).

    Returns {path, result, detail} with result one of:
      OK (hash equal), CHANGED (hash differs), MISSING (file gone), APPENDED (append-only file grew
      but its original bytes are unchanged), EXPECTED_MISSING (was already missing at build time).
    """
    rel = entry.get("path", "")
    p = Path(run_dir) / rel
    if entry.get("status") == STATUS_MISSING:
        if p.exists():
            return {"path": rel, "result": "ADDED_LATER",
                    "detail": "Was missing when the evidence was built; present now."}
        return {"path": rel, "result": "EXPECTED_MISSING",
                "detail": "Already missing when the evidence was built."}
    if not p.is_file():
        return {"path": rel, "result": "MISSING", "detail": "File no longer exists."}
    recorded = entry.get("sha256")
    current = io_utils.sha256_file(p)
    if current == recorded:
        return {"path": rel, "result": "OK", "detail": "Hash matches."}
    size = entry.get("size_bytes")
    if Path(rel).name in set(append_only) and isinstance(size, int) and p.stat().st_size > size:
        if sha256_prefix(p, size) == recorded:
            return {"path": rel, "result": "APPENDED",
                    "detail": (f"Append-only log grew from {size} to {p.stat().st_size} bytes; "
                               "the recorded part is unchanged.")}
    return {"path": rel, "result": "CHANGED",
            "detail": f"Hash differs: recorded {str(recorded)[:12]}..., now {current[:12]}..."}


__all__ = [
    "STATUS_OK",
    "STATUS_MISSING",
    "file_format",
    "component_for",
    "file_time",
    "sha256_prefix",
    "list_run_files",
    "entry_for",
    "missing_entry",
    "compare_entry",
]
