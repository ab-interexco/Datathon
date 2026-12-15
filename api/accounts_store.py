"""Storage of AEGIS accounts behind one small interface (V2, D-076 / D-078).

Everything the accounts module keeps - the people and their roles, the active flag, the per-person
session version, the append-only change log and the cookie signing key - goes through a store object.
Only :class:`FileStore` exists today (a git-ignored folder, ``users_dir`` of
config/accounts_settings_v1.0.yaml, overridable by the ``AEGIS_USERS_DIR`` environment variable so it
can sit on a Docker volume).

TODO (later, not now): a ``PostgresStore`` (for example Neon, connection string ``DATABASE_URL`` from
secrets.local.env) with the same five methods, selected by ``store: postgres`` in the accounts
settings. The endpoints and api/accounts.py would not change. No new dependency is added today.

Interface (what api/accounts.py uses):
- ``lock``                    re-entrant lock: hold it around read -> change -> write
- ``read() -> dict``          {"format": "aegis-users-1", "users": {email: user}} (do not modify in place)
- ``write(state)``            replace the whole state atomically
- ``append_log(record)``      add one line to the change log (never rewrites older lines)
- ``read_log() -> list``      every change-log record, oldest first
- ``session_key() -> bytes``  random key for signing session cookies, created once, never overwritten
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from aegis.config import ConfigError

FORMAT = "aegis-users-1"
USERS_FILE = "users.json"
LOG_FILE = "users_log.jsonl"
KEY_FILE = "session.key"
KEY_BYTES = 32

_stores: dict[str, "FileStore"] = {}
_stores_lock = threading.Lock()


class FileStore:
    """Accounts kept in one folder: users.json (current state), users_log.jsonl (append-only change
    log), session.key (cookie signing key). Writes are atomic (temporary file + replace)."""

    kind = "file"

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.users_path = self.folder / USERS_FILE
        self.log_path = self.folder / LOG_FILE
        self.key_path = self.folder / KEY_FILE
        self.lock = threading.RLock()
        self._cache: dict[str, Any] = {}
        self._key: bytes | None = None

    # ------------------------------------------------------------------ state
    def read(self) -> dict:
        try:
            st = self.users_path.stat()
        except OSError:
            return {"format": FORMAT, "users": {}}
        key = (st.st_mtime_ns, st.st_size)
        if self._cache.get("key") == key:
            return self._cache["value"]
        try:
            state = json.loads(self.users_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ConfigError(f"The users file could not be read ({self.users_path.name}): {exc}") from None
        if not isinstance(state, dict) or not isinstance(state.get("users"), dict):
            raise ConfigError(f"The users file {self.users_path.name} is not in the expected form.")
        self._cache = {"key": key, "value": state}
        return state

    def write(self, state: dict) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.users_path.with_name(f"{USERS_FILE}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(state, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        for attempt in range(20):  # Windows: a reader may hold the file for a moment
            try:
                os.replace(tmp, self.users_path)
                break
            except PermissionError:
                if attempt == 19:
                    tmp.unlink(missing_ok=True)
                    raise
                time.sleep(0.05)
        self._cache = {}

    # ------------------------------------------------------------------ change log
    def append_log(self, record: dict) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")

    def read_log(self) -> list[dict]:
        if not self.log_path.is_file():
            return []
        return [json.loads(line) for line in self.log_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    # ------------------------------------------------------------------ cookie key
    def session_key(self) -> bytes:
        if self._key is not None:
            return self._key
        with self.lock:
            if not self.key_path.is_file():
                self.folder.mkdir(parents=True, exist_ok=True)
                try:
                    with open(self.key_path, "xb") as fh:  # never overwrite an existing key
                        fh.write(secrets.token_bytes(KEY_BYTES))
                except FileExistsError:
                    pass
            data = self.key_path.read_bytes()
        if len(data) < KEY_BYTES:
            raise ConfigError(f"The session key file {self.key_path.name} is damaged: delete it (everybody "
                              "will have to sign in again).")
        self._key = data
        return data


def get_store(kind: str, folder: Path) -> FileStore:
    """The store named in the settings (``store``). One object per folder, so the lock is shared."""
    if kind != "file":
        raise ConfigError(f"The accounts store '{kind}' is not available yet: use 'file'.")
    key = str(Path(folder).resolve())
    with _stores_lock:
        if key not in _stores:
            _stores[key] = FileStore(Path(folder))
        return _stores[key]


__all__ = ["FileStore", "get_store", "FORMAT"]
