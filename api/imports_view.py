"""Import new data (decision D-060): save a user's CSV file so it can be checked by the normal pipeline.

V2 (settings v1.1): the files downloaded from the BIS data portal (flat CSV, WS_TC / WS_CREDIT_GAP, as
the .zip or the .csv inside, one or several in the same import) are converted by
``aegis.data.bis_flat`` into the AEGIS 7-column table with the active profile's series filters,
countries and periods, then saved like any import (``save_upload``). An AEGIS-format file is still
saved unchanged. A semicolon-separated file (French Excel) is refused with an explanation, not
converted: its decimals may also use a comma, so reading it silently could change the values.

Only quick pre-checks the load stage cannot make before it starts are done here (empty file, file
type, size, text encoding, missing columns). Every other rule (LD-01..05 load checks, DQ-01..05
quality checks) stays in aegis and gives its own messages when the run starts.

The uploaded bytes are saved unchanged as ``<folder>/<safe-name>_<YYYYMMDD-HHMMSS>.csv`` (never
overwritten) with a ``.meta.json`` next to it, in the same shape as the data engineer's meta files,
so the load stage can check the file hash (LD-03) and the data date (LD-05) exactly as for the
reference data. Settings: ``config/import_settings_v1.1.yaml`` (rule 2; v1.0 still readable: without
its ``bis`` section only one AEGIS-format .csv is accepted), overridable for tests by the environment
variables AEGIS_IMPORT_SETTINGS and AEGIS_IMPORTS_DIR.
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
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO, Optional

import yaml

from aegis.config import ConfigError, resolve_path
from aegis.data import bis_flat

DEFAULT_SETTINGS = "config/import_settings_v1.1.yaml"  # V2: BIS downloads, .zip, several files (v1.0 kept)
ENV_SETTINGS = "AEGIS_IMPORT_SETTINGS"
ENV_FOLDER = "AEGIS_IMPORTS_DIR"
META_SUFFIX = ".meta.json"
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*_\d{8}-\d{6}(?:-\d+)?$")
_REQUIRED_KEYS = ("folder", "allowed_extensions", "max_bytes", "encoding", "required_columns",
                  "max_name_chars", "template_rows", "template_dataset", "dataset_key")
_BIS_INT_KEYS = ("max_files", "max_zip_bytes", "max_csv_bytes", "max_unzipped_bytes", "max_zip_members",
                 "max_header_bytes")
NEITHER_FORMAT = ("This file is neither the AEGIS format nor a BIS download. Use the template, or the CSV/ZIP "
                  "file downloaded from the BIS data portal (WS_TC or WS_CREDIT_GAP).")
SEMICOLON = ("This file uses ';' as separator. Save it as 'CSV UTF-8 (comma delimited)' or use the template.")
AEGIS_ALONE = ("A file in the AEGIS format must be imported on its own. Several files can be imported "
               "together only when they are all BIS downloads.")


class ImportRefused(Exception):
    """A pre-check refused the file; ``fields`` = [{field, message}] in plain English."""

    def __init__(self, fields: list[dict]):
        super().__init__("; ".join(f["message"] for f in fields))
        self.fields = fields


# --------------------------------------------------------------------------- settings
def load_import_settings() -> dict:
    """The import settings (config/import_settings_v1.1.yaml or AEGIS_IMPORT_SETTINGS), checked."""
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
    bis = s.get("bis")
    if bis is not None:
        if not isinstance(bis, dict):
            raise ConfigError(f"In {path.name}, 'bis' must be a section.")
        missing = [k for k in _BIS_INT_KEYS if k not in bis]
        if missing:
            raise ConfigError(f"The import settings file {path.name} is missing bis: {', '.join(missing)}.")
        try:
            for k in _BIS_INT_KEYS:
                bis[k] = int(bis[k])
        except (TypeError, ValueError):
            raise ConfigError(f"In {path.name}, the bis limits must be whole numbers.") from None
        if min(bis[k] for k in _BIS_INT_KEYS) < 1:
            raise ConfigError(f"In {path.name}, the bis limits must be at least 1.")
        bis["series_words"] = {str(k): str(v) for k, v in (bis.get("series_words") or {}).items()}
    s["bis"] = bis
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


def _refuse(message: str, field: str = "file") -> ImportRefused:
    return ImportRefused([{"field": field, "message": message}])


def _limit_text(n: int) -> str:
    mb = n / (1024 * 1024)
    return f"{round(mb, 1):g} MB" if mb >= 0.1 else f"{n} bytes"


def check_name(file_name: str, settings: dict) -> str:
    """The file name is plain (no folders) and has an allowed extension; returns the extension."""
    name = file_name or ""
    if not name.strip():
        raise _refuse("Please choose a file to import.")
    if any(c in name for c in "/\\\x00:") or name.strip() in (".", "..") or ".." in name:
        raise _refuse("The file name is not allowed: please use a plain file name, without folders.")
    ext = Path(name).suffix.lower()
    if ext not in settings["allowed_extensions"]:
        raise _refuse("Only these file types can be imported: " + ", ".join(settings["allowed_extensions"]) + ".")
    return ext


def precheck(file_name: str, data: bytes, settings: dict) -> dict:
    """Quick checks before saving (D-060). Returns a summary of the file; raises ImportRefused."""
    check_name(file_name, settings)
    if not data:
        raise ImportRefused([{"field": "file", "message": "The file is empty."}])
    if len(data) > settings["max_bytes"]:
        raise _refuse(f"The file is too big: the limit is {_limit_text(settings['max_bytes'])}.")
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
def _write_new(folder: Path, base: str, ext: str, data: bytes) -> Path:
    """Write ``data`` under a new name (exclusive create, ``-2`` ... suffix when taken)."""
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
        return cand
    raise _refuse("The file could not be saved under a new name; please try again in a second.")


def _write_meta(path: Path, meta: dict) -> None:
    with open(path.with_name(path.stem + META_SUFFIX), "x", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def save_import(file_name: str, data: bytes, uploaded_by: str, label: Optional[str], now: datetime,
                settings: dict, profile: Any = None) -> dict:
    """One file given as bytes (kept for callers and tests): same as ``save_upload``."""
    return save_upload([(file_name, io.BytesIO(data))], uploaded_by, label, now, settings, profile)


def _active_profile() -> Any:
    from aegis.config import load_app_settings, load_profile
    from aegis.context import default_profile_path

    return load_profile(default_profile_path(load_app_settings()))


def _join_words(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def save_upload(files: list[tuple[str, BinaryIO]], uploaded_by: str, label: Optional[str], now: datetime,
                settings: dict, profile: Any = None) -> dict:
    """Pre-check the uploaded file(s), then save ONE import (never overwrites):
    - one AEGIS-format CSV (or a ZIP holding one): saved byte for byte, as in D-060;
    - one or several BIS downloads (.zip as downloaded, or the .csv inside): converted by
      aegis.data.bis_flat with the active profile (or ``profile``), streamed row by row, and the
      7-column result saved as the import's CSV. The originals are not kept (names, sizes and
      SHA-256 in the meta). ``files`` = [(file name, seekable binary file object)]; the caller
      keeps ownership of the file objects. Raises ImportRefused with plain-English messages."""
    bis = settings.get("bis")
    files = [(name or "", fh) for name, fh in files]
    if not files:
        raise _refuse("Please choose a file to import.")
    max_files = bis["max_files"] if bis else 1
    if len(files) > max_files:
        raise _refuse("Please import one file at a time." if max_files == 1
                      else f"You can import at most {max_files} files at once.")
    multi = len(files) > 1

    def named(name: str, message: str) -> str:
        return f"{name}: {message}" if multi else message

    uploads = []
    for name, fh in files:
        try:
            ext = check_name(name, settings)
        except ImportRefused as exc:
            raise _refuse(named(name, exc.fields[0]["message"])) from None
        size = bis_flat.file_size(fh)
        if size == 0:
            raise _refuse(named(name, "The file is empty."))
        if bis is None:
            limit = settings["max_bytes"]
        else:
            limit = bis["max_zip_bytes"] if ext == ".zip" else max(bis["max_csv_bytes"], settings["max_bytes"])
        if size > limit:
            raise _refuse(named(name, f"The file is too big: the limit is {_limit_text(limit)}."))
        uploads.append({"name": name, "fh": fh, "ext": ext, "size": size, "sha256": bis_flat.sha256_stream(fh)})
    seen: dict[str, str] = {}
    for u in uploads:
        if u["sha256"] in seen:
            raise _refuse(f"The same file was chosen twice: {seen[u['sha256']]} and {u['name']}.")
        seen[u["sha256"]] = u["name"]

    if bis is None:  # settings without the bis section (v1.0): one AEGIS-format CSV, as before
        u = uploads[0]
        u["fh"].seek(0)
        return _save_aegis(u, None, u["fh"].read(settings["max_bytes"] + 1), uploaded_by, label, now, settings)

    sources: list[tuple[dict, bis_flat.Source]] = []
    for u in uploads:
        try:
            if u["ext"] == ".zip":
                srcs = bis_flat.zip_sources(u["name"], u["fh"], bis["max_zip_members"], bis["max_unzipped_bytes"])
            else:
                srcs = [bis_flat.csv_source(u["name"], u["fh"])]
        except bis_flat.SourceError as exc:
            raise _refuse(str(exc)) from None
        sources.extend((u, src) for src in srcs)

    kinds = []
    for u, src in sources:
        shown = src.name if (multi or src.member) else u["name"]
        try:
            cells = bis_flat.first_line(src, bis["max_header_bytes"])
        except UnicodeDecodeError:
            raise _refuse(named(shown, f"The file could not be read as {settings['encoding'].upper()} text. Save it "
                                       f"as CSV {settings['encoding'].upper()} and try again.")) from None
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError, EOFError):
            raise _refuse(f"{src.name} could not be read from its ZIP file.") from None
        kind = "empty" if cells is None else bis_flat.sniff(cells, settings["required_columns"])
        if kind == "empty":
            raise _refuse(named(shown, "The file is empty.") if not src.member else f"{src.name} is empty.")
        if kind == "semicolon":
            raise _refuse(named(shown, SEMICOLON) if not src.member else f"{src.name}: {SEMICOLON}")
        if kind == "unknown":
            raise _refuse(named(shown, NEITHER_FORMAT) if not src.member else f"{src.name}: {NEITHER_FORMAT}")
        kinds.append(kind)

    if "aegis" in kinds:
        if len(sources) > 1:
            raise _refuse(AEGIS_ALONE)
        u, src = sources[0]
        if src.size > settings["max_bytes"]:
            raise _refuse(f"The file is too big: the limit is {_limit_text(settings['max_bytes'])}.")
        fh = src.opener()
        try:
            data = fh.read(settings["max_bytes"] + 1)
        finally:
            if src.close_after:
                fh.close()
        return _save_aegis(u, src.member, data, uploaded_by, label, now, settings)
    return _save_bis(sources, uploaded_by, label, now, settings, profile if profile is not None else _active_profile())


def _save_aegis(u: dict, member: Optional[str], data: bytes, uploaded_by: str, label: Optional[str],
                now: datetime, settings: dict) -> dict:
    """An AEGIS-format CSV: the bytes are saved unchanged (D-060)."""
    file_name = u["name"]
    info = precheck(file_name, data, settings)
    folder = imports_dir(settings)
    folder.mkdir(parents=True, exist_ok=True)
    ext = ".csv" if member else Path(file_name).suffix.lower()
    csv_path = _write_new(folder, f"{safe_stem(file_name, settings['max_name_chars'])}_{now:%Y%m%d-%H%M%S}", ext, data)
    notes = [f"The CSV file {member} inside {file_name} was imported."] if member else []
    meta = {
        "dataset_name": settings["dataset_key"],
        "version": f"{now:%Y%m%d-%H%M%S}",
        "schema_version": "1.0",
        "file_name": csv_path.name,
        "sha256": hashlib.sha256(data).hexdigest(),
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
        "source": "AEGIS file",
        "converted_from": [{"name": file_name, "member": member, "format": "aegis", "dataset": None,
                            "rows_read": info["rows"], "rows_kept": info["rows"], "sha256": u["sha256"]}],
        "notes": notes,
        "generator": "api/imports_view.py (D-060)",
    }
    _write_meta(csv_path, meta)
    return import_item(meta)


def _save_bis(sources: list[tuple[dict, "bis_flat.Source"]], uploaded_by: str, label: Optional[str],
              now: datetime, settings: dict, profile: Any) -> dict:
    """BIS downloads: stream-convert with the profile, then save the 7-column table as the import."""
    bis = settings["bis"]
    try:
        spec = bis_flat.ConvertSpec.from_profile(profile)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ConfigError(f"The active profile cannot be used to convert a BIS download: {exc}") from None
    results: list[tuple[dict, bis_flat.ConvertResult]] = []
    for u, src in sources:
        try:
            results.append((u, bis_flat.convert_source(src, spec)))
        except bis_flat.SourceError as exc:
            raise _refuse(str(exc)) from None
    by_ds: dict[str, str] = {}
    for u, r in results:
        if r.dataset in by_ds:
            raise _refuse(f"Two files are the same BIS dataset ({r.dataset}): {by_ds[r.dataset]} and "
                          f"{r.source.name}. Please choose only one of them.")
        by_ds[r.dataset] = r.source.name
    rows = bis_flat.tidy_table([r for _, r in results], spec)
    if not rows:
        raise _refuse("No row of the file matches the active profile (countries " + ", ".join(spec.countries)
                      + "; series " + ", ".join(r.name for r in spec.series)
                      + f"; periods {spec.first} to {spec.last}). Nothing was imported.")

    read = sum(r.rows_read for _, r in results)
    notes = [f"Converted from the BIS download{'s' if len(results) > 1 else ''}: {len(rows)} rows kept out of "
             f"{read} rows read (profile {spec.profile_id} version {spec.profile_version}: "
             f"{len(spec.countries)} countries, periods {spec.first} to {spec.last})."]
    present = [d for d in spec.datasets if d in by_ds]
    missing = [d for d in spec.datasets if d not in by_ds]
    words = bis.get("series_words") or {}
    if missing:
        found_w = [words.get(s, s.lower()) for d in present for s in spec.series_of(d)]
        miss_w = [words.get(s, s.lower()) for d in missing for s in spec.series_of(d)]
        notes.append(f"Only {_join_words(found_w)} series were found; the {_join_words(miss_w)} "
                     f"({', '.join(missing)}) {'was' if len(miss_w) == 1 else 'were'} not included.")
    found_ids = {r[0] for _, res in results for r in res.rows}
    expected = [f"{c}.{s}" for d in present for s in spec.series_of(d) for c in spec.countries]
    absent = [x for x in expected if x not in found_ids]
    if absent:
        notes.append(f"No rows were found for {', '.join(absent)}; the load and quality checks will report it.")
    bad = sum(r.bad_periods for _, r in results)
    if bad:
        notes.append(f"{bad} row(s) whose period is not a quarter (like 2010-Q1) were left out.")

    data = bis_flat.csv_bytes(rows, spec)
    folder = imports_dir(settings)
    folder.mkdir(parents=True, exist_ok=True)
    stem = safe_stem("bis_" + "_".join(present), settings["max_name_chars"])
    csv_path = _write_new(folder, f"{stem}_{now:%Y%m%d-%H%M%S}", ".csv", data)
    cols = list(spec.columns)
    i_c, i_s, i_p = cols.index("country"), cols.index("series"), cols.index("period")
    periods = sorted({r[i_p] for r in rows})
    converted = [{"name": u["name"], "member": r.source.member, "format": "bis_flat", "dataset": r.dataset,
                  "rows_read": r.rows_read, "rows_kept": r.rows_kept, "sha256": u["sha256"]} for u, r in results]
    src_path = getattr(profile, "source_path", None)
    meta = {
        "dataset_name": settings["dataset_key"],
        "version": f"{now:%Y%m%d-%H%M%S}",
        "schema_version": "1.0",
        "file_name": csv_path.name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "row_count": len(rows),
        "columns": cols,
        "created_at": now.isoformat(timespec="seconds"),
        "download_date": now.date().isoformat(),
        "sources": [{"dataset": "BIS download", "bis_dataset": r.dataset, "file": u["name"],
                     "member": r.source.member, "size_bytes": u["size"], "sha256": u["sha256"],
                     "rows_read": r.rows_read, "rows_kept": r.rows_kept, "uploaded_by": uploaded_by}
                    for u, r in results],
        "import_id": csv_path.stem,
        "label": label or None,
        "uploaded_by": uploaded_by,
        "countries": sorted({r[i_c] for r in rows}),
        "series": sorted({r[i_s] for r in rows}),
        "periods": {"first": periods[0], "last": periods[-1]},
        "source": "BIS download",
        "converted_from": converted,
        "notes": notes,
        "originals_kept": False,
        "converter": {"module": "aegis/data/bis_flat.py", "version": bis_flat.CONVERTER_VERSION},
        "profile": {"id": spec.profile_id, "version": spec.profile_version,
                    "file": Path(src_path).name if src_path else None,
                    "sha256": getattr(profile, "sha256", None)},
        "import_settings": {"file": settings.get("file"), "version": str(settings.get("version") or "")},
        "generator": "api/imports_view.py (D-060) + aegis/data/bis_flat.py",
    }
    _write_meta(csv_path, meta)
    return import_item(meta)


def import_item(meta: dict) -> dict:
    """One import as returned by POST and GET /api/imports. V2 adds ``original_names`` (every
    uploaded file), ``source`` ("AEGIS file" | "BIS download"), ``converted_from`` and ``notes``."""
    periods = meta.get("periods") if isinstance(meta.get("periods"), dict) else {}
    srcs = [x for x in meta.get("sources") or [] if isinstance(x, dict)] if isinstance(meta.get("sources"), list) else []
    src = srcs[0] if srcs else {}
    names: list[str] = []
    for x in srcs:
        if x.get("file") and x["file"] not in names:
            names.append(x["file"])
    conv = meta.get("converted_from") if isinstance(meta.get("converted_from"), list) else []
    return {"import_id": meta.get("import_id"), "file_name": meta.get("file_name"),
            "original_name": src.get("file"), "original_names": names,
            "uploaded_by": meta.get("uploaded_by"), "uploaded_at": meta.get("created_at"),
            "label": meta.get("label"), "rows": meta.get("row_count"), "columns": meta.get("columns"),
            "countries": meta.get("countries") or [], "series": meta.get("series") or [],
            "first_period": periods.get("first"), "last_period": periods.get("last"),
            "sha256": meta.get("sha256"), "source": meta.get("source") or "AEGIS file",
            "converted_from": conv, "notes": meta.get("notes") if isinstance(meta.get("notes"), list) else []}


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


__all__ = ["ImportRefused", "load_import_settings", "imports_dir", "precheck", "check_name", "save_import",
           "save_upload", "NEITHER_FORMAT", "SEMICOLON", "AEGIS_ALONE", "list_imports",
           "find_import", "template_csv", "import_item", "safe_stem", "downloadable_file", "import_names"]
