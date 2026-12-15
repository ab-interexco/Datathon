"""Folder persistence for hosts with a temporary disk (V2, decision D-083).

When the environment variable named in config/persistence_settings_v1.0.yaml (``DATABASE_URL``) holds a
Postgres connection string (e.g. Neon), the files AEGIS writes under the persisted roots (runs/, users/,
governance/, data/imported/, reviewer_time/, plus config/profile_*.yaml) are copied into ONE table and
put back on disk when the app starts. Without the variable nothing happens: the app works exactly as on
the team PC. No endpoint or storage code changes: this layer only copies files.

- Startup (before the app serves anything): every stored file is restored where the disk copy is missing
  or differs (sha256). Nothing is uploaded before a restore succeeded, so an old disk copy (e.g. the
  image's) never overwrites newer stored data.
- Sync: a background thread uploads new or changed files every ``sync_interval_seconds`` (size + mtime,
  then sha256); ``flush()`` wakes it at once (called after every successful API write and when a job
  ends); ``shutdown()`` does a final synchronous sync (FastAPI shutdown = SIGTERM from the host).
- Never kept: data/sealed, secrets (users/session.key, *.env, ...), temporary files, files larger than
  ``max_file_bytes`` (a log line says so). Files are never deleted from the table.
- The connection string never appears in a log, an answer or an error (``mask``).

Table: ``aegis_files(path TEXT PRIMARY KEY, content BYTEA, sha256 TEXT, size BIGINT, updated_at TIMESTAMPTZ)``.
Database access goes through :class:`Database` (Postgres via pg8000 - pure Python - or SQLite for tests:
same SQL).
"""
from __future__ import annotations

import atexit
import fnmatch
import hashlib
import logging
import os
import re
import ssl
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import parse_qs, unquote, urlsplit

import yaml

from aegis.config import ConfigError, resolve_path

log = logging.getLogger("aegis.persist")

DEFAULT_SETTINGS = "config/persistence_settings_v1.0.yaml"
ENV_SETTINGS = "AEGIS_PERSISTENCE_SETTINGS"
_TABLE_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
_URL_RE = re.compile(r"postgres(?:ql)?://\S+", re.IGNORECASE)

# plain-English messages
NOT_REACHED = "The storage database could not be reached ({kind}). Files are kept on disk and sent again later."
BAD_URL = "The storage database address (DATABASE_URL) is not a valid postgres:// address."
NO_DRIVER = "The storage database driver (pg8000) is not installed."


class PersistError(Exception):
    """A plain-English persistence problem (never holds the connection string)."""


# =========================================================================== settings, URL, masking
def load_settings(path: Optional[str] = None) -> dict:
    p = resolve_path(path or os.environ.get(ENV_SETTINGS) or DEFAULT_SETTINGS)
    try:
        doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"The persistence settings file {p.name} could not be read: {exc}") from None
    s = doc.get("persistence_settings") if isinstance(doc, dict) else None
    if not isinstance(s, dict):
        raise ConfigError(f"The persistence settings file {p.name} has no 'persistence_settings' section.")
    for key in ("database_url_env", "table", "sync_interval_seconds", "max_file_bytes", "roots", "files",
                "exclude", "connect_timeout_seconds"):
        if key not in s:
            raise ConfigError(f"The persistence settings file {p.name} is missing: {key}.")
    if not _TABLE_RE.match(str(s["table"])):
        raise ConfigError(f"The persistence settings file {p.name}: the table name is not valid.")
    return s


def database_url(s: Optional[dict] = None) -> str:
    s = s or load_settings()
    return os.environ.get(str(s["database_url_env"]), "").strip()


def enabled(s: Optional[dict] = None) -> bool:
    try:
        return bool(database_url(s))
    except ConfigError:
        return False


def mask(text: Any, url: str = "") -> str:
    """Remove any connection string (and its password) from a text."""
    out = str(text)
    if url:
        out = out.replace(url, "postgres://***")
        try:
            pw = unquote(urlsplit(url).password or "")
        except ValueError:
            pw = ""
        if len(pw) >= 3:
            out = out.replace(pw, "***")
    return _URL_RE.sub("postgres://***", out)


def parse_url(url: str) -> dict:
    """postgres:// or postgresql:// URL -> pg8000 arguments (+ ssl). SSL is on unless sslmode=disable."""
    try:
        u = urlsplit(url)
        port = u.port or 5432
    except ValueError:
        raise PersistError(BAD_URL) from None
    if u.scheme.lower() not in ("postgres", "postgresql") or not u.hostname or not u.path.strip("/"):
        raise PersistError(BAD_URL)
    q = {k.lower(): v[-1] for k, v in parse_qs(u.query).items()}
    sslmode = (q.get("sslmode") or "require").lower()
    ignored = sorted(k for k in q if k != "sslmode")
    if ignored:  # e.g. Neon's channel_binding=require: pg8000 binds the channel itself over SSL
        log.info("Persistence: connection options ignored (names only): %s", ", ".join(ignored))
    return {"user": unquote(u.username or ""), "password": unquote(u.password or ""), "host": u.hostname,
            "port": port, "database": unquote(u.path.lstrip("/")), "ssl": sslmode != "disable"}


# =========================================================================== database interface
class Database:
    """The five operations the persister needs. Same SQL for Postgres and SQLite (named :params)."""

    blob_type = "BYTEA"
    time_type = "TIMESTAMPTZ"

    def __init__(self, table: str):
        if not _TABLE_RE.match(table):
            raise PersistError("The storage table name is not valid.")
        self.table = table

    def _run(self, sql: str, **params: Any) -> list:  # pragma: no cover - implemented below
        raise NotImplementedError

    def ensure_table(self) -> None:
        self._run(f"CREATE TABLE IF NOT EXISTS {self.table} (path TEXT PRIMARY KEY, content {self.blob_type} "
                  f"NOT NULL, sha256 TEXT NOT NULL, size BIGINT NOT NULL, updated_at {self.time_type} NOT NULL)")

    def list_files(self) -> dict[str, tuple[str, int]]:
        return {r[0]: (r[1], int(r[2])) for r in self._run(f"SELECT path, sha256, size FROM {self.table}")}

    def get(self, path: str) -> Optional[bytes]:
        rows = self._run(f"SELECT content FROM {self.table} WHERE path = :path", path=path)
        return bytes(rows[0][0]) if rows else None

    def put(self, path: str, content: bytes, sha256: str) -> None:
        self._run(f"INSERT INTO {self.table} (path, content, sha256, size, updated_at) "
                  f"VALUES (:path, :content, :sha, :size, CURRENT_TIMESTAMP) "
                  f"ON CONFLICT (path) DO UPDATE SET content = excluded.content, sha256 = excluded.sha256, "
                  f"size = excluded.size, updated_at = excluded.updated_at",
                  path=path, content=content, sha=sha256, size=len(content))

    def close(self) -> None:
        pass


class PgDatabase(Database):
    """Postgres through pg8000 (pure Python; SSL for Neon)."""

    def __init__(self, url: str, table: str, timeout: float):
        super().__init__(table)
        try:
            import pg8000.native as pg
        except ImportError:
            raise PersistError(NO_DRIVER) from None
        a = parse_url(url)
        ctx = ssl.create_default_context() if a["ssl"] else None
        try:
            self.conn = pg.Connection(a["user"], password=a["password"], host=a["host"], port=a["port"],
                                      database=a["database"], ssl_context=ctx, timeout=timeout)
        except Exception as exc:  # noqa: BLE001 - never show the URL
            raise PersistError(NOT_REACHED.format(kind=type(exc).__name__)) from None

    def _run(self, sql: str, **params: Any) -> list:
        return self.conn.run(sql, **params) or []

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:  # noqa: BLE001
            pass


class SqliteDatabase(Database):
    """SQLite with the same SQL (unit tests; never used by the app)."""

    blob_type = "BLOB"
    time_type = "TEXT"

    def __init__(self, path: str, table: str = "aegis_files"):
        import sqlite3

        super().__init__(table)
        self.conn = sqlite3.connect(path, check_same_thread=False)

    def _run(self, sql: str, **params: Any) -> list:
        cur = self.conn.execute(sql, params)
        rows = cur.fetchall()
        self.conn.commit()
        return rows

    def close(self) -> None:
        self.conn.close()


# =========================================================================== persister
def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Persister:
    """Copies files between the persisted roots and the database."""

    def __init__(self, s: dict, connect: Callable[[], Database], project_root: Path, url: str = ""):
        self.s, self.connect, self.root, self.url = s, connect, Path(project_root), url
        self.lock = threading.RLock()
        self.db: Optional[Database] = None
        self.remote: dict[str, tuple[str, int]] = {}
        self.index: dict[str, tuple[int, int, str]] = {}
        self.restored = False
        self.last_sync_at: Optional[str] = None
        self.last_error: Optional[str] = None
        self.restored_files = 0
        self.uploads = 0
        self._skipped_big: set[str] = set()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    # ------------------------------------------------------------------ paths
    def roots(self) -> list[tuple[str, Path]]:
        out = []
        for r in self.s["roots"]:
            name = str(r["name"]).strip("/")
            env = str(r.get("env") or "")
            real = os.environ.get(env, "").strip() if env else ""
            p = Path(real) if real else self.root / name
            out.append((name, p if p.is_absolute() else self.root / p))
        return out

    def excluded(self, logical: str) -> bool:
        low = logical.lower()
        if ".." in Path(low).parts or low.startswith("/") or ":" in low:
            return True
        return any(fnmatch.fnmatchcase(low, str(p).lower()) for p in self.s["exclude"])

    def physical(self, logical: str) -> Optional[Path]:
        """Disk path of a logical path, or None when it is not under a persisted root / file pattern."""
        if self.excluded(logical):
            return None
        for name, real in self.roots():
            if logical.startswith(name + "/"):
                rest = logical[len(name) + 1:]
                p = (real / rest).resolve()
                return p if p.is_relative_to(real.resolve()) else None
        if any(fnmatch.fnmatchcase(logical, str(pat)) for pat in self.s["files"]) and "/" in logical:
            p = (self.root / logical).resolve()
            return p if p.is_relative_to(self.root.resolve()) else None
        return None

    def scan(self) -> dict[str, Path]:
        found: dict[str, Path] = {}
        for name, real in self.roots():
            if not real.is_dir():
                continue
            for dirpath, _dirs, files in os.walk(real):
                for f in files:
                    p = Path(dirpath) / f
                    logical = f"{name}/{p.relative_to(real).as_posix()}"
                    if not self.excluded(logical):
                        found[logical] = p
        for pat in self.s["files"]:
            for p in self.root.glob(str(pat)):
                logical = p.relative_to(self.root).as_posix()
                if p.is_file() and not self.excluded(logical):
                    found[logical] = p
        return found

    # ------------------------------------------------------------------ database
    def _db(self) -> Database:
        if self.db is None:
            db = self.connect()
            db.ensure_table()
            self.db = db
        return self.db

    def _fail(self, exc: Exception, what: str) -> None:
        msg = str(exc) if isinstance(exc, PersistError) else NOT_REACHED.format(kind=type(exc).__name__)
        self.last_error = mask(msg, self.url)
        log.warning("Persistence: %s failed: %s", what, mask(f"{type(exc).__name__}: {exc}", self.url))
        if self.db is not None:
            self.db.close()
            self.db = None

    # ------------------------------------------------------------------ restore
    def restore(self) -> bool:
        """Put every stored file back on disk where it is missing or differs. True when done."""
        with self.lock:
            try:
                db = self._db()
                self.remote = db.list_files()
                count = 0
                for logical, (sha, _size) in sorted(self.remote.items()):
                    p = self.physical(logical)
                    if p is None:
                        log.info("Persistence: stored file %s is not under a persisted folder: not restored", logical)
                        continue
                    if p.is_file():
                        data = p.read_bytes()
                        if _sha(data) == sha:
                            st = p.stat()
                            self.index[logical] = (st.st_mtime_ns, st.st_size, sha)
                            continue
                    content = db.get(logical)
                    if content is None or _sha(content) != sha:
                        log.warning("Persistence: stored file %s is damaged: not restored", logical)
                        continue
                    p.parent.mkdir(parents=True, exist_ok=True)
                    tmp = p.with_name(p.name + f".{os.getpid()}.restore.tmp")
                    tmp.write_bytes(content)
                    os.replace(tmp, p)
                    st = p.stat()
                    self.index[logical] = (st.st_mtime_ns, st.st_size, sha)
                    count += 1
                self.restored, self.restored_files, self.last_error = True, count, None
                log.info("Persistence: %d file(s) restored from the storage database", count)
                return True
            except Exception as exc:  # noqa: BLE001
                self._fail(exc, "restore")
                return False

    # ------------------------------------------------------------------ sync
    def sync_once(self) -> int:
        """Upload new or changed files. Never before a successful restore. Returns files uploaded."""
        with self.lock:
            if not self.restored and not self.restore():
                return 0
            uploaded = 0
            try:
                limit = int(self.s["max_file_bytes"])
                for logical, p in sorted(self.scan().items()):
                    try:
                        st = p.stat()
                    except OSError:
                        continue
                    prev = self.index.get(logical)
                    if prev and prev[:2] == (st.st_mtime_ns, st.st_size):
                        continue
                    if st.st_size > limit:
                        if logical not in self._skipped_big:
                            log.warning("Persistence: %s is larger than %d bytes: not kept", logical, limit)
                            self._skipped_big.add(logical)
                        continue
                    data = p.read_bytes()
                    sha = _sha(data)
                    if self.remote.get(logical, ("", 0))[0] != sha:
                        self._db().put(logical, data, sha)
                        self.remote[logical] = (sha, len(data))
                        uploaded += 1
                    self.index[logical] = (st.st_mtime_ns, st.st_size, sha)
                self.last_sync_at, self.last_error = _now(), None
                self.uploads += uploaded
            except Exception as exc:  # noqa: BLE001
                self._fail(exc, "sync")
            return uploaded

    # ------------------------------------------------------------------ thread
    def start(self) -> None:
        self.restore()
        self.sync_once()
        self._thread = threading.Thread(target=self._loop, name="aegis-persist", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        interval = float(self.s["sync_interval_seconds"])
        while not self._stop.is_set():
            self._wake.wait(interval)
            self._wake.clear()
            if self._stop.is_set():
                break
            self.sync_once()

    def flush(self, wait: bool = True) -> None:
        if wait:
            self.sync_once()
        else:
            self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=30)
        self.sync_once()  # final sync (host stop / sleep)
        with self.lock:
            if self.db is not None:
                self.db.close()
                self.db = None

    def status(self) -> dict:
        return {"enabled": True, "restored": self.restored, "last_sync_at": self.last_sync_at,
                "files": len(self.remote), "bytes": sum(size for _sha, size in self.remote.values()),
                "restored_at_start": self.restored_files, "uploaded_since_start": self.uploads,
                "last_error": self.last_error}


# =========================================================================== app hooks
_persister: Optional[Persister] = None
_hook_lock = threading.Lock()


def startup(connect: Optional[Callable[[], Database]] = None, project_root: Optional[Path] = None) -> None:
    """Restore then start syncing - only when DATABASE_URL is set. Never stops the app from starting."""
    global _persister
    from aegis.config import PROJECT_ROOT

    with _hook_lock:
        if _persister is not None:
            return
        try:
            s = load_settings()
        except ConfigError as exc:
            log.warning("Persistence is off: %s", exc)
            return
        url = database_url(s)
        if not url and connect is None:
            return
        if connect is None:
            def connect() -> Database:  # noqa: E306
                return PgDatabase(url, str(s["table"]), float(s["connect_timeout_seconds"]))
        _persister = Persister(s, connect, project_root or Path(PROJECT_ROOT), url)
        _persister.start()
        atexit.register(shutdown)


def flush(wait: bool = False) -> None:
    """Send changed files now (wait=True) or wake the background sync (default). No-op when off."""
    p = _persister
    if p is not None:
        p.flush(wait=wait)


def shutdown() -> None:
    """Final synchronous sync and stop (FastAPI shutdown, SIGTERM, interpreter exit). Idempotent."""
    global _persister
    with _hook_lock:
        p, _persister = _persister, None
    if p is not None:
        p.stop()
        log.info("Persistence: final sync done")


def status() -> dict:
    p = _persister
    if p is None:
        return {"enabled": False, "restored": False, "last_sync_at": None, "files": 0, "bytes": 0,
                "restored_at_start": 0, "uploaded_since_start": 0, "last_error": None}
    return p.status()


def check() -> int:
    """``python -m api.persist``: connect with DATABASE_URL, create the table if missing and print what is
    stored (rows, bytes). Changes no file. Never prints the connection string."""
    try:
        s = load_settings()
    except ConfigError as exc:
        print(exc)
        return 1
    url = database_url(s)
    if not url:
        print(f"{s['database_url_env']} is not set: persistence is off (files stay on this disk only).")
        return 1
    try:
        db = PgDatabase(url, str(s["table"]), float(s["connect_timeout_seconds"]))
        db.ensure_table()
        rows = db.list_files()
        db.close()
    except PersistError as exc:
        print(mask(exc, url))
        return 1
    except Exception as exc:  # noqa: BLE001
        print(mask(NOT_REACHED.format(kind=type(exc).__name__), url))
        return 1
    print(f"Storage database reached. Table {s['table']}: {len(rows)} file(s), "
          f"{sum(size for _sha, size in rows.values())} bytes.")
    return 0


__all__ = ["Database", "PgDatabase", "SqliteDatabase", "Persister", "PersistError", "load_settings", "enabled",
           "database_url", "parse_url", "mask", "startup", "flush", "shutdown", "status"]

if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    sys.exit(check())
