"""File helpers for AEGIS: hashing, JSON writing and append-only storage.

SRS: NFR-06 (append-only, never overwrite), FR-EVD-02 (SHA-256 hashes), FR-EVD-12 (each stage writes
its own file). Every writer here refuses to overwrite an existing file and raises FileExistsError.
JSON is written with sorted keys, UTF-8, indent 2 and "\\n" line endings so hashes are identical on
Windows and Linux.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import shutil
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

_CHUNK = 1024 * 1024


# --------------------------------------------------------------------------- hashing
def sha256_bytes(data: bytes) -> str:
    """SHA-256 hex digest of a bytes object."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    """SHA-256 hex digest of a file, read in chunks (FR-EVD-02, LD-03)."""
    h = hashlib.sha256()
    with open(Path(path), "rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------- JSON encoding
def _json_default(obj: Any) -> Any:
    """Convert objects json does not know (pydantic models, dates, paths, numpy values)."""
    # pydantic v2 models
    if hasattr(obj, "model_dump") and callable(obj.model_dump):
        return obj.model_dump(mode="json")
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return dataclasses.asdict(obj)
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Path):
        return obj.as_posix()
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (set, frozenset)):
        return sorted(obj)
    # numpy / pandas scalars and arrays (imported lazily: io_utils must stay light)
    mod = type(obj).__module__
    if mod.startswith("numpy"):
        if hasattr(obj, "tolist"):
            return obj.tolist()
        if hasattr(obj, "item"):
            return obj.item()
    if mod.startswith("pandas"):
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        if hasattr(obj, "to_dict"):
            return obj.to_dict()
    raise TypeError(f"Object of type {type(obj).__name__} cannot be written to JSON")


def _clean_floats(obj: Any) -> Any:
    """Replace NaN / infinity by None: strict JSON has no NaN (machine-readable evidence, FR-EVD-06)."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: _clean_floats(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_floats(v) for v in obj]
    return obj


def to_jsonable(obj: Any) -> Any:
    """Return a plain JSON-compatible structure (dicts, lists, str, numbers, None)."""
    return _clean_floats(json.loads(json.dumps(obj, default=_json_default, allow_nan=True)))


def dumps_json(obj: Any, *, indent: int | None = 2) -> str:
    """Deterministic JSON text: sorted keys, UTF-8 characters kept, NaN written as null."""
    return json.dumps(
        to_jsonable(obj),
        sort_keys=True,
        indent=indent,
        ensure_ascii=False,
        allow_nan=False,
        separators=None if indent is not None else (",", ":"),
    )


# --------------------------------------------------------------------------- writers (never overwrite)
def _prepare(path: str | Path) -> Path:
    p = Path(path)
    if p.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {p}")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def write_bytes_new(path: str | Path, data: bytes) -> Path:
    """Write bytes to a new file; raise FileExistsError if it already exists (NFR-06)."""
    p = _prepare(path)
    with open(p, "xb") as fh:  # "x" = exclusive create, safe against races
        fh.write(data)
    return p


def write_text_new(path: str | Path, text: str) -> Path:
    """Write UTF-8 text with "\\n" line endings to a new file; never overwrite (NFR-06)."""
    return write_bytes_new(path, text.replace("\r\n", "\n").encode("utf-8"))


def write_json_new(path: str | Path, obj: Any) -> Path:
    """Write JSON (sorted keys, UTF-8, indent 2, ensure_ascii=False) to a new file; never overwrite."""
    return write_text_new(path, dumps_json(obj, indent=2) + "\n")


def copy_file_new(src: str | Path, dst: str | Path) -> Path:
    """Copy a file byte-for-byte to a new path (keeps modification time); never overwrite (FR-EVD-08)."""
    src_p = Path(src)
    if not src_p.is_file():
        raise FileNotFoundError(f"File to copy not found: {src_p}")
    dst_p = _prepare(dst)
    with open(src_p, "rb") as fin, open(dst_p, "xb") as fout:
        shutil.copyfileobj(fin, fout, _CHUNK)
    shutil.copystat(src_p, dst_p)
    return dst_p


def append_jsonl(path: str | Path, obj: Any) -> Path:
    """Append one JSON record as a single line (append-only log, FR-REV-03, NFR-06)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    line = dumps_json(obj, indent=None)
    with open(p, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")
    return p


# --------------------------------------------------------------------------- readers
def read_json(path: str | Path) -> Any:
    """Read a UTF-8 JSON file."""
    with open(Path(path), "r", encoding="utf-8") as fh:
        return json.load(fh)


def read_jsonl(path: str | Path) -> list[Any]:
    """Read a JSON-lines file (blank lines ignored). Missing file -> empty list."""
    p = Path(path)
    if not p.exists():
        return []
    out: list[Any] = []
    with open(p, "r", encoding="utf-8") as fh:
        for n, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {n} of {p}: {exc}") from exc
    return out


def iter_files(root: str | Path) -> Iterable[Path]:
    """All files under a folder, sorted by relative POSIX path (stable order for manifests)."""
    r = Path(root)
    return sorted((p for p in r.rglob("*") if p.is_file()), key=lambda p: p.relative_to(r).as_posix())
