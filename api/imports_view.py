"""Import new data (decision D-060): save a user's CSV file so it can be checked by the normal pipeline.

Only quick pre-checks the load stage cannot make before it starts are done here (empty file, file
type, size, text encoding, missing columns). Every other rule (LD-01..05 load checks, DQ-01..05
quality checks) stays in aegis and gives its own messages when the run starts.

The uploaded bytes are saved unchanged as ``<folder>/<safe-name>_<YYYYMMDD-HHMMSS>.csv`` (never
overwritten) with a ``.meta.json`` next to it, in the same shape as the data engineer's meta files,
so the load stage can check the file hash (LD-03) and the data date (LD-05) exactly as for the
reference data. Settings: ``config/import_settings_v1.0.yaml`` (rule 2), overridable for tests by
the environment variables AEGIS_IMPORT_SETTINGS and AEGIS_IMPORTS_DIR.
SRS: FR-UI-01 (start a check), FR-LOAD (load checks in aegis), FR-EVD-08 (input copy in the run).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import yaml

from aegis.config import ConfigError, resolve_path

DEFAULT_SETTINGS = "config/import_settings_v1.0.yaml"
ENV_SETTINGS = "AEGIS_IMPORT_SETTINGS"
ENV_FOLDER = "AEGIS_IMPORTS_DIR"
META_SUFFIX = ".meta.json"
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*_\d{8}-\d{6}(?:-\d+)?$")
_REQUIRED_KEYS = ("folder", "allowed_extensions", "max_bytes", "encoding", "required_columns",
                  "max_name_chars", "template_rows", "template_dataset", "dataset_key")


class ImportRefused(Exception):
    """A pre-check refused the file; ``fields`` = [{field, message}] in plain English."""

    def __init__(self, fields: list[dict]):
        super().__init__("; ".join(f["message"] for f in fields))
        self.fields = fields


# --------------------------------------------------------------------------- settings
def load_import_settings() -> dict:
    """The import settings (config/import_settings_v1.0.yaml or AEGIS_IMPORT_SETTINGS), checked."""
    path = resolve_path(os.environ.get(ENV_SETTINGS) or DEFAULT_SETTINGS)
    if not path.is_file():
        raise ConfigError(f"The import settings file was not found: {path.name}.")
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"The import settings file {path.name} could not be read: {exc}") from None
    s = doc.get("import_settings") if isinstance(doc, dict) else None
    if not isinstance(s, dict):
        raise ConfigError(f"The import settings file {path.name} has no 'import_settings' section.")
    missing = [k for k in _REQUIRED_KEYS if k not in s]
    if missing:
        raise ConfigError(f"The import settings file {path.name} is missing: {', '.join(missing)}.")
    try:
        s["max_bytes"] = int(s["max_bytes"])
        s["max_name_chars"] = int(s["max_name_chars"])
        s["template_rows"] = int(s["template_rows"])
    except (TypeError, ValueError):
        raise ConfigError(f"In {path.name}, max_bytes, max_name_chars and template_rows must be "
                          "whole numbers.") from None
    s["allowed_extensions"] = [str(e).lower() for e in s["allowed_extensions"] or []]
    s["required_columns"] = [str(c) for c in s["required_columns"] or []]
    s["downloadable_datasets"] = [str(k) for k in s.get("downloadable_datasets") or []]
    s["file"] = path.name
    return s


def imports_dir(settings: dict) -> Path:
    """Folder of saved uploads (AEGIS_IMPORTS_DIR, else the settings folder). Never inside the
    sealed or raw data folders (rule 3, data/raw read-only)."""
    folder = resolve_path(os.environ.get(ENV_FOLDER) or settings["folder"])
    parts = [p.lower() for p in folder.parts]
    if "sealed" in parts or ("data" in parts and "raw" in parts):
        raise ConfigError("The import folder must not be inside a protected data folder (original downloads or answer key).")
    return folder


# --------------------------------------------------------------------------- pre-checks
def _decode(data: bytes, encoding: str) -> str:
    enc = encoding.lower().replace("_", "-")
    if enc in ("utf-8", "utf8"):
        return data.decode("utf-8-sig")  # BOM tolerated
    return data.decode(encoding)


def precheck(file_name: str, data: bytes, settings: dict) -> dict:
    """Quick checks before saving (D-060). Returns a summary of the file; raises ImportRefused."""
    name = file_name or ""
    if not name.strip():
        raise ImportRefused([{"field": "file", "message": "Please choose a file to import."}])
    if any(c in name for c in "/\\\x00:") or name.strip() in (".", "..") or ".." in name:
        raise ImportRefused([{"field": "file", "message": "The file name is not allowed: please use a plain "
                                                          "file name, without folders."}])
    ext = Path(name).suffix.lower()
    if ext not in settings["allowed_extensions"]:
        raise ImportRefused([{"field": "file", "message": "Only these file types can be imported: "
                                                          + ", ".join(settings["allowed_extensions"]) + "."}])
    if not data:
        raise ImportRefused([{"field": "file", "message": "The file is empty."}])
    if len(data) > settings["max_bytes"]:
        mb = settings["max_bytes"] / (1024 * 1024)
        limit = f"{round(mb, 1):g} MB" if mb >= 0.1 else f"{settings['max_bytes']} bytes"
        raise ImportRefused([{"field": "file", "message": f"The file is too big: the limit is {limit}."}])
    try:
        text = _decode(data, settings["encoding"])
    except (UnicodeDecodeError, LookupError):
        raise ImportRefused([{"field": "file", "message": f"The file could not be read as "
                                                          f"{settings['encoding'].upper()} text. Save it as "
                                                          f"CSV {settings['encoding'].upper()} and try again."}]) from None
    rows = list(csv.reader(io.StringIO(text, newline="")))
    while rows and not any(c.strip() for c in rows[-1]):
        rows.pop()
    if not rows or not any(c.strip() for c in rows[0]):
        raise ImportRefused([{"field": "file", "message": "The file is empty."}])
    header = [c.strip() for c in rows[0]]
    missing = [c for c in settings["required_columns"] if c not in header]
    if missing:
        raise ImportRefused([{"field": "columns", "message": "Missing column(s): " + ", ".join(missing)
                              + ". The file needs these columns: " + ", ".join(settings["required_columns"])
                              + " (see the template)."}])
    body = [r for r in rows[1:] if any(c.strip() for c in r)]
    if not body:
        raise ImportRefused([{"field": "file", "message": "The file has column names but no data rows."}])

    def col(n: str) -> list[str]:
        i = header.index(n)
        return [r[i].strip() for r in body if i < len(r) and r[i].strip()]

    countries = sorted(set(col("country"))) if "country" in header else []
    series = sorted(set(col("series"))) if "series" in header else []
    periods = sorted(set(col("period"))) if "period" in header else []
    return {"rows": len(body), "columns": header, "countries": countries, "series": series,
            "first_period": periods[0] if periods else None, "last_period": periods[-1] if periods else None}


def safe_stem(file_name: str, max_chars: int) -> str:
    """Original name without extension, reduced to letters, digits, '-' and '_'."""
    plain = unicodedata.normalize("NFKD", Path(file_name).stem).encode("ascii", "ignore").decode("ascii")
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", plain).strip("_-")
    return (stem[:max_chars].strip("_-") or "data")


# --------------------------------------------------------------------------- save / list
def save_import(file_name: str, data: bytes, uploaded_by: str, label: Optional[str], now: datetime,
                settings: dict) -> dict:
    """Pre-check, then save the bytes unchanged + the meta file. Never overwrites (exclusive create)."""
    info = precheck(file_name, data, settings)
    folder = imports_dir(settings)
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{safe_stem(file_name, settings['max_name_chars'])}_{now:%Y%m%d-%H%M%S}"
    ext = Path(file_name).suffix.lower()
    csv_path = meta_path = None
    for n in range(1, 100):
        import_id = base if n == 1 else f"{base}-{n}"
        cand, cand_meta = folder / f"{import_id}{ext}", folder / f"{import_id}{META_SUFFIX}"
        if cand.exists() or cand_meta.exists():
            continue
        try:
            with open(cand, "xb") as fh:
                fh.write(data)
        except FileExistsError:
            continue
        csv_path, meta_path = cand, cand_meta
        break
    if csv_path is None:
        raise ImportRefused([{"field": "file", "message": "The file could not be saved under a new name; "
                                                          "please try again in a second."}])
    digest = hashlib.sha256(data).hexdigest()
    meta = {
        "dataset_name": settings["dataset_key"],
        "version": f"{now:%Y%m%d-%H%M%S}",
        "schema_version": "1.0",
        "file_name": csv_path.name,
        "sha256": digest,
        "row_count": info["rows"],
        "columns": info["columns"],
        "created_at": now.isoformat(timespec="seconds"),
        "download_date": now.date().isoformat(),
        "sources": [{"dataset": "user upload", "file": file_name, "uploaded_by": uploaded_by}],
        "import_id": csv_path.stem,
        "label": label or None,
        "uploaded_by": uploaded_by,
        "countries": info["countries"],
        "series": info["series"],
        "periods": {"first": info["first_period"], "last": info["last_period"]},
        "generator": "api/imports_view.py (D-060)",
    }
    with open(meta_path, "x", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    return import_item(meta)


def import_item(meta: dict) -> dict:
    """One import as returned by POST and GET /api/imports."""
    periods = meta.get("periods") if isinstance(meta.get("periods"), dict) else {}
    src = (meta.get("sources") or [{}])[0] if isinstance(meta.get("sources"), list) else {}
    return {"import_id": meta.get("import_id"), "file_name": meta.get("file_name"),
            "original_name": src.get("file") if isinstance(src, dict) else None,
            "uploaded_by": meta.get("uploaded_by"), "uploaded_at": meta.get("created_at"),
            "label": meta.get("label"), "rows": meta.get("row_count"), "columns": meta.get("columns"),
            "countries": meta.get("countries") or [], "series": meta.get("series") or [],
            "first_period": periods.get("first"), "last_period": periods.get("last"),
            "sha256": meta.get("sha256")}


def list_imports(settings: dict) -> list[dict]:
    """Saved imports, newest first (from their meta files; a file without valid meta is skipped)."""
    folder = imports_dir(settings)
    if not folder.is_dir():
        return []
    out = []
    for m in folder.glob(f"*{META_SUFFIX}"):
        try:
            meta = json.loads(m.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(meta, dict) or meta.get("dataset_name") != settings["dataset_key"]:
            continue
        if not (folder / str(meta.get("file_name") or "")).is_file():
            continue
        out.append(import_item(meta))
    out.sort(key=lambda d: (d.get("uploaded_at") or "", d.get("import_id") or ""), reverse=True)
    return out


def find_import(import_id: str, settings: dict) -> Optional[tuple[Path, Path]]:
    """(data file, meta file) of an import, or None (unknown ID, bad characters, missing files)."""
    if not import_id or not _ID_RE.match(import_id):
        return None
    folder = imports_dir(settings)
    meta_path = folder / f"{import_id}{META_SUFFIX}"
    if not meta_path.is_file():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    data_path = folder / str(meta.get("file_name") or "")
    if not data_path.is_file() or data_path.parent.resolve() != folder.resolve():
        return None
    return data_path, meta_path


def downloadable_file(key: str, settings: dict, app_settings: Any) -> Optional[Path]:
    """The data file of dataset ``key`` if the settings allow its download (public data only), else
    None. Refused whatever the settings say: a key not in the app settings, a file under data/raw
    or the answer-key folder, or a missing file."""
    if key not in settings["downloadable_datasets"] or key not in app_settings.datasets:
        return None
    path = Path(app_settings.dataset_file(key)).resolve()
    parts = [x.lower() for x in path.parts]
    if "sealed" in parts or ("data" in parts and "raw" in parts) or path.suffix.lower() != ".csv":
        return None
    return path if path.is_file() else None


def import_names(run_dir: Path, stage1: Optional[dict] = None) -> dict:
    """Original and saved file names of a run on an imported file, read from the run's
    stage1_load.json (sources[0].file = original name, file_name = saved name). Read-only."""
    if stage1 is None:
        try:
            stage1 = json.loads((Path(run_dir) / "stage1_load.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            stage1 = {}
    stage1 = stage1 if isinstance(stage1, dict) else {}
    src = stage1.get("sources") if isinstance(stage1.get("sources"), list) else []
    first = src[0] if src and isinstance(src[0], dict) else {}
    return {"import_file_name": first.get("file"), "import_saved_name": stage1.get("file_name")}


def template_csv(settings: dict, app_settings: Any) -> str:
    """Header + the first ``template_rows`` data rows of the template dataset file, copied as is."""
    path = app_settings.dataset_file(settings["template_dataset"])
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        lines = []
        for line in fh:
            lines.append(line.rstrip("\r\n"))
            if len(lines) > settings["template_rows"]:
                break
    return "\n".join(lines) + "\n"


__all__ = ["ImportRefused", "load_import_settings", "imports_dir", "precheck", "save_import", "list_imports",
           "find_import", "template_csv", "import_item", "safe_stem", "downloadable_file", "import_names"]
