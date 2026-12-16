"""BIS "flat" CSV downloads -> the AEGIS 7-column table (owner: data-engineer).

One place for the BIS format rules, used by ``scripts/build_reference.py`` (reference dataset) and by
the web import (``api/imports_view.py``, "Import new data"):

* headers look like ``BORROWERS_CTY:Borrowers' country`` -> keep the text before the first ":";
* codes look like ``FR: France`` -> keep the text before the first ": " (``TIME_PERIOD`` and
  ``OBS_VALUE`` are only trimmed, values stay exactly as in the source text);
* rows with an empty ``TIME_PERIOD`` are dropped;
* a row belongs to profile series S when its dataset is S's dataset and every filter of S matches;
  only the profile countries and the profile period window are kept.

The converter STREAMS: a file (or a ZIP member, opened as a stream, never extracted) is read row by
row with the csv module and only matching rows are kept (about 1,200 rows). The 75 MB WS_TC file is
never loaded in memory at once (peak about 1-2 MB, see tests/test_import_bis.py).

Which BIS dataset a file is: the code of its ``STRUCTURE_ID`` column (``BIS:WS_TC(2.0): Total credit``
-> ``WS_TC``); without that column, the one profile dataset whose filter columns are all present.

All settings (series filters, units, countries, periods, output columns) come from the profile;
the size guards come from the caller (import settings). Nothing here is use-case specific except the
BIS format itself (column names below).
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any, BinaryIO, Callable, Iterable, Optional

CONVERTER_VERSION = "1.0"

# BIS flat CSV format (not settings: these names are fixed by the BIS SDMX flat export)
PERIOD_COLUMN = "TIME_PERIOD"
VALUE_COLUMN = "OBS_VALUE"
COUNTRY_COLUMN = "BORROWERS_CTY"
STRUCTURE_COLUMN = "STRUCTURE_ID"
TEXT_COLUMNS = (PERIOD_COLUMN, VALUE_COLUMN)       # trimmed only, never split on ": "
BIS_MARKER_COLUMNS = (PERIOD_COLUMN, VALUE_COLUMN)  # a header with both = a BIS flat file

# The AEGIS table (SRS 7.1). The order written is the profile's load.required_columns.
FIELDS = ("series_id", "country", "series", "source_dataset", "unit", "period", "value")

_PERIOD_RE = re.compile(r"^(\d{4})-Q([1-4])$")
_DATAFLOW_RE = re.compile(r"^(?:[^:()]*:)?([A-Za-z0-9_]+)(?:\(|$)")
_CHUNK = 1 << 20


class SourceError(Exception):
    """A file cannot be converted; the message is plain English and names the file."""


# --------------------------------------------------------------------------- cleaning rules
def clean_header(name: str) -> str:
    """``FREQ:Frequency`` -> ``FREQ`` (text before the first ':', trimmed)."""
    return name.split(":", 1)[0].strip()


def clean_code(value: str) -> str:
    """``HU: Hungary`` -> ``HU`` (text before the first ': ', trimmed)."""
    return value.split(": ", 1)[0].strip()


def clean_cell(column: str, value: str) -> str:
    """Cleaned cell of a (cleaned) column: TIME_PERIOD / OBS_VALUE trimmed, other columns = code."""
    return value.strip() if column in TEXT_COLUMNS else clean_code(value)


def quarter_index(period: str) -> Optional[int]:
    """``2010-Q1`` -> 8040 (year * 4 + quarter - 1); None when not a quarter."""
    m = _PERIOD_RE.match(period)
    return int(m.group(1)) * 4 + int(m.group(2)) - 1 if m else None


def dataflow_id(structure_id: str) -> Optional[str]:
    """``BIS:WS_TC(2.0): Total credit`` -> ``WS_TC``; None when the text is not a dataflow."""
    m = _DATAFLOW_RE.match(clean_code(structure_id))
    return m.group(1) if m else None


# --------------------------------------------------------------------------- profile -> spec
@dataclass(frozen=True)
class SeriesRule:
    name: str
    dataset: str
    filters: tuple[tuple[str, str], ...]
    unit: str


@dataclass(frozen=True)
class ConvertSpec:
    """What to keep, read from a profile (YAML dict or aegis.config.Profile)."""

    series: tuple[SeriesRule, ...]
    countries: tuple[str, ...]
    first: str
    last: str
    columns: tuple[str, ...]
    profile_id: str
    profile_version: str

    @classmethod
    def from_profile(cls, profile: Any) -> "ConvertSpec":
        doc = profile if isinstance(profile, dict) else (getattr(profile, "raw", None)
                                                         or profile.model_dump(mode="json"))
        series = tuple(
            SeriesRule(name=str(name), dataset=str(s["dataset"]),
                       filters=tuple((str(k), str(v)) for k, v in s["filters"].items()), unit=str(s["unit"]))
            for name, s in doc["series"].items())
        columns = tuple(str(c) for c in doc["load"]["required_columns"])
        unknown = [c for c in columns if c not in FIELDS]
        if unknown:
            raise ValueError(f"The profile asks for column(s) the converter cannot fill: {', '.join(unknown)}.")
        return cls(series=series, countries=tuple(str(c) for c in doc["countries"]),
                   first=str(doc["periods"]["first"]), last=str(doc["periods"]["last"]), columns=columns,
                   profile_id=str(doc["profile"]["id"]), profile_version=str(doc["profile"]["version"]))

    @property
    def datasets(self) -> list[str]:
        """Profile datasets in the order of their first series."""
        out: list[str] = []
        for r in self.series:
            if r.dataset not in out:
                out.append(r.dataset)
        return out

    def series_of(self, dataset: str) -> list[str]:
        return [r.name for r in self.series if r.dataset == dataset]


# --------------------------------------------------------------------------- sources
@dataclass
class Source:
    """One CSV to read: an uploaded .csv, or one .csv member of an uploaded .zip."""

    file_name: str                       # the uploaded file name
    member: Optional[str]                # the member name inside the zip, else None
    size: int                            # uncompressed bytes
    opener: Callable[[], BinaryIO]       # a fresh binary stream positioned at the start
    close_after: bool = True             # False for the caller's own file object

    @property
    def name(self) -> str:
        return f"{self.file_name} ({self.member})" if self.member else self.file_name


def file_size(fh: BinaryIO) -> int:
    fh.seek(0, io.SEEK_END)
    size = fh.tell()
    fh.seek(0)
    return size


def sha256_stream(fh: BinaryIO) -> str:
    """SHA-256 of a seekable binary stream, read in chunks; the stream is put back at the start."""
    fh.seek(0)
    h = hashlib.sha256()
    for chunk in iter(lambda: fh.read(_CHUNK), b""):
        h.update(chunk)
    fh.seek(0)
    return h.hexdigest()


def csv_source(file_name: str, fh: BinaryIO) -> Source:
    """A plain .csv upload (the caller keeps ownership of ``fh``)."""
    def _open() -> BinaryIO:
        fh.seek(0)
        return fh
    return Source(file_name=file_name, member=None, size=file_size(fh), opener=_open, close_after=False)


def zip_sources(file_name: str, fh: BinaryIO, max_members: int, max_unzipped_bytes: int) -> list[Source]:
    """The .csv members of a zip, after the zip-bomb guards: at most ``max_members`` entries, the
    declared uncompressed size of the .csv members at most ``max_unzipped_bytes`` (the zip module
    never returns more bytes than declared, and checks the CRC at the end), no password.
    Folders, ``__MACOSX/`` entries and non-CSV members are ignored."""
    try:
        zf = zipfile.ZipFile(fh)
        infos = zf.infolist()
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError, EOFError):
        raise SourceError(f"{file_name} is not a valid ZIP file.") from None
    if len(infos) > max_members:
        raise SourceError(f"{file_name} contains too many files ({len(infos)}); the limit is {max_members}.")
    members = [i for i in infos if not i.is_dir() and i.filename.lower().endswith(".csv")
               and not i.filename.startswith("__MACOSX/")]
    if not members:
        raise SourceError(f"{file_name} contains no CSV file.")
    if any(i.flag_bits & 0x1 for i in members):
        raise SourceError(f"{file_name} is protected by a password; please use the file as downloaded.")
    total = sum(i.file_size for i in members)
    if total > max_unzipped_bytes:
        raise SourceError(f"{file_name} is too big once unzipped ({_mb(total)}); the limit is "
                          f"{_mb(max_unzipped_bytes)}.")
    return [Source(file_name=file_name, member=PurePosixPath(i.filename).name, size=i.file_size,
                   opener=lambda i=i: zf.open(i)) for i in members]


def _mb(n: int) -> str:
    mb = n / (1024 * 1024)
    return f"{round(mb, 1):g} MB" if mb >= 0.1 else f"{n} bytes"


# --------------------------------------------------------------------------- format detection
def first_line(source: Source, max_bytes: int) -> Optional[list[str]]:
    """The first non-blank line of a source, split as CSV (comma); None when the source is empty.
    Raises UnicodeDecodeError when it is not UTF-8 text (a byte order mark is tolerated)."""
    fh = source.opener()
    try:
        read = 0
        while read <= max_bytes:
            raw = fh.readline(max_bytes)
            if not raw:
                return None
            read += len(raw)
            if read == len(raw) and raw.startswith(b"\xef\xbb\xbf"):
                raw = raw[3:]
            text = raw.decode("utf-8")
            if text.strip():
                return next(csv.reader([text.rstrip("\r\n")]), [])
        return None
    finally:
        if source.close_after:
            fh.close()


def sniff(cells: list[str], aegis_columns: Iterable[str]) -> str:
    """``bis_flat`` (TIME_PERIOD and OBS_VALUE in the cleaned header), ``aegis`` (at least one AEGIS
    column: the AEGIS pre-check then names any missing one), ``semicolon`` (one cell with ';'), or
    ``unknown``."""
    cleaned = [clean_header(c) for c in cells]
    if all(m in cleaned for m in BIS_MARKER_COLUMNS):
        return "bis_flat"
    stripped = {c.strip() for c in cells}
    if any(c in stripped for c in aegis_columns):
        return "aegis"
    if len(cells) == 1 and ";" in cells[0]:
        return "semicolon"
    return "unknown"


# --------------------------------------------------------------------------- conversion
@dataclass
class ConvertResult:
    source: Source
    dataset: str
    rows_read: int = 0
    rows_kept: int = 0
    bad_periods: int = 0
    rows: list[tuple[str, ...]] = field(default_factory=list)


def _which_dataset(row: list[str], idx: dict[str, int], spec: ConvertSpec, name: str) -> str:
    known = spec.datasets
    if STRUCTURE_COLUMN in idx:
        ds = dataflow_id(row[idx[STRUCTURE_COLUMN]])
        if ds in known:
            return ds
        if ds:
            raise SourceError(f"{name} is the BIS dataset {ds}, which AEGIS does not use here. "
                              f"Use the BIS download(s) {' and '.join(known)}.")
    fits = [d for d in known
            if all(c in idx for r in spec.series if r.dataset == d for c, _ in r.filters)]
    if len(fits) == 1:
        return fits[0]
    raise SourceError(f"AEGIS could not tell which BIS dataset {name} is. Use the file(s) downloaded "
                      f"from the BIS data portal: {' and '.join(known)}.")


def convert_source(source: Source, spec: ConvertSpec) -> ConvertResult:
    """Stream one BIS flat CSV and keep the rows of the profile series, countries and periods."""
    name = source.name
    fh = source.opener()
    text = io.TextIOWrapper(fh, encoding="utf-8-sig", newline="")
    try:
        reader = csv.reader(text)
        header = next((r for r in reader if any(c.strip() for c in r)), None)
        if header is None:
            raise SourceError(f"{name} is empty.")
        cols = [clean_header(c) for c in header]
        idx: dict[str, int] = {}
        for i, c in enumerate(cols):
            idx.setdefault(c, i)
        for c in (COUNTRY_COLUMN, PERIOD_COLUMN, VALUE_COLUMN):
            if c not in idx:
                raise SourceError(f"{name} looks like a BIS download but has no {c} column.")
        i_cty, i_tp, i_val = idx[COUNTRY_COLUMN], idx[PERIOD_COLUMN], idx[VALUE_COLUMN]
        countries = set(spec.countries)
        lo, hi = quarter_index(spec.first), quarter_index(spec.last)
        width = len(cols)
        result: Optional[ConvertResult] = None
        rules: list[tuple[SeriesRule, list[tuple[int, str]]]] = []
        for row in reader:
            if not row:
                continue
            if len(row) < width:
                row = row + [""] * (width - len(row))
            if result is None:
                ds = _which_dataset(row, idx, spec, name)
                result = ConvertResult(source=source, dataset=ds)
                for r in spec.series:
                    if r.dataset != ds:
                        continue
                    missing = [c for c, _ in r.filters if c not in idx]
                    if missing:
                        raise SourceError(f"{name} has no column {', '.join(missing)}, needed for the "
                                          f"series {r.name}.")
                    rules.append((r, [(idx[c], v) for c, v in r.filters]))
            result.rows_read += 1
            tp = row[i_tp].strip()
            if not tp:
                continue
            cty = clean_code(row[i_cty])
            if cty not in countries:
                continue
            for rule, checks in rules:
                if all(clean_code(row[i]) == v for i, v in checks):
                    q = quarter_index(tp)
                    if q is None:
                        result.bad_periods += 1
                    elif lo <= q <= hi:
                        result.rows.append((f"{cty}.{rule.name}", cty, rule.name, result.dataset, rule.unit,
                                            tp, row[i_val].strip()))
        if result is None:
            raise SourceError(f"{name} has column names but no data rows.")
        result.rows_kept = len(result.rows)
        return result
    except UnicodeDecodeError:
        raise SourceError(f"{name} could not be read as UTF-8 text.") from None
    except csv.Error as exc:
        raise SourceError(f"{name} could not be read as a CSV file ({exc}).") from None
    except (zipfile.BadZipFile, EOFError, OSError, NotImplementedError, RuntimeError) as exc:
        raise SourceError(f"{name} could not be read from its ZIP file ({exc}).") from None
    finally:
        text.detach()
        if source.close_after:
            fh.close()


def tidy_table(results: Iterable[ConvertResult], spec: ConvertSpec) -> list[tuple[str, ...]]:
    """All kept rows, columns in the profile order, sorted by series_id then period (stable)."""
    order = [FIELDS.index(c) for c in spec.columns]
    rows = [r for res in results for r in res.rows]
    rows.sort(key=lambda r: (r[0], r[5]))
    return [tuple(r[i] for i in order) for r in rows]


def csv_bytes(rows: list[tuple[str, ...]], spec: ConvertSpec) -> bytes:
    """UTF-8 CSV, '\\n' line ends, minimal quoting: the format of data/reference/reference_v1.csv."""
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(spec.columns)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def convert_files(paths: Iterable[Any], spec: ConvertSpec, max_members: int = 10,
                  max_unzipped_bytes: int = 1 << 30) -> tuple[list[tuple[str, ...]], list[ConvertResult]]:
    """Convenience for scripts and tests: convert BIS files on disk (.zip as downloaded, or .csv)."""
    results, handles = [], []
    try:
        for p in paths:
            fh = open(p, "rb")
            handles.append(fh)
            name = str(PurePosixPath(str(p).replace("\\", "/")).name)
            srcs = (zip_sources(name, fh, max_members, max_unzipped_bytes) if name.lower().endswith(".zip")
                    else [csv_source(name, fh)])
            results.extend(convert_source(s, spec) for s in srcs)
    finally:
        for fh in handles:
            fh.close()
    return tidy_table(results, spec), results


__all__ = ["CONVERTER_VERSION", "COUNTRY_COLUMN", "PERIOD_COLUMN", "VALUE_COLUMN", "STRUCTURE_COLUMN",
           "TEXT_COLUMNS", "FIELDS", "SourceError", "clean_header", "clean_code", "clean_cell",
           "quarter_index", "dataflow_id", "SeriesRule", "ConvertSpec", "Source", "file_size",
           "sha256_stream", "csv_source", "zip_sources", "first_line", "sniff", "ConvertResult",
           "convert_source", "tidy_table", "csv_bytes", "convert_files"]
