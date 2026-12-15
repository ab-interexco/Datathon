"""Folder persistence (D-083): restore, sync, change detection, size limit, excluded paths, shutdown flush,
off without DATABASE_URL, connection string never shown. Uses SQLite with the same SQL - never a real
database. Every test works in its own temporary project folder."""
from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path

import pytest
import yaml

from conftest import PROJECT_ROOT

from api import persist

SECRET_URL = "postgresql://neon_user:S3cretPassw0rd@ep-quiet-sky-123.eu-central-1.aws.neon.tech/aegis?sslmode=require"


@pytest.fixture
def s() -> dict:
    return persist.load_settings()


@pytest.fixture
def proj(tmp_path, monkeypatch) -> Path:
    root = tmp_path / "proj"
    (root / "runs" / "RUN-1").mkdir(parents=True)
    (root / "runs" / "RUN-1" / "reviews.jsonl").write_text('{"a": 1}\n', encoding="utf-8")
    (root / "users").mkdir()
    (root / "users" / "users.json").write_text('{"users": {}}', encoding="utf-8")
    (root / "users" / "session.key").write_bytes(b"k" * 32)
    (root / "governance").mkdir()
    (root / "governance" / "change_log.jsonl").write_text("{}\n", encoding="utf-8")
    (root / "config").mkdir()
    (root / "config" / "profile_bis_credit_v1.3.yaml").write_text("x: 1\n", encoding="utf-8")
    (root / "config" / "roles_v1.0.yaml").write_text("not kept\n", encoding="utf-8")
    (root / "data" / "sealed").mkdir(parents=True)
    (root / "data" / "sealed" / "errors.csv").write_text("secret answers\n", encoding="utf-8")
    (root / "data" / "imported").mkdir(parents=True)
    for var in ("AEGIS_RUNS_DIR", "AEGIS_USERS_DIR", "DATABASE_URL"):
        monkeypatch.delenv(var, raising=False)
    return root


def make(s: dict, root: Path, db_file: Path) -> persist.Persister:
    return persist.Persister(s, lambda: persist.SqliteDatabase(str(db_file), s["table"]), root)


def stored(db_file: Path, table: str = "aegis_files") -> dict[str, bytes]:
    con = sqlite3.connect(db_file)
    try:
        return {p: bytes(c).replace(b"\r\n", b"\n") for p, c in con.execute(f"SELECT path, content FROM {table}")}
    finally:
        con.close()


# --------------------------------------------------------------------------- settings
def test_D083_settings() -> None:
    s = persist.load_settings()
    assert s["database_url_env"] == "DATABASE_URL" and s["table"] == "aegis_files"
    assert {r["name"] for r in s["roots"]} == {"runs", "users", "governance", "data/imported", "reviewer_time"}
    assert {r.get("env") for r in s["roots"]} >= {"AEGIS_RUNS_DIR", "AEGIS_USERS_DIR"}
    assert s["files"] == ["config/profile_*.yaml"] and s["max_file_bytes"] > 0 and s["sync_interval_seconds"] > 0
    assert "pg8000==" in (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8")


def test_D083_off_without_database_url(monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert persist.enabled() is False
    persist.startup()  # nothing happens
    assert persist.status() == {"enabled": False, "restored": False, "last_sync_at": None, "files": 0, "bytes": 0,
                                "restored_at_start": 0, "uploaded_since_start": 0, "last_error": None}
    persist.flush(wait=True)
    persist.shutdown()


# --------------------------------------------------------------------------- sync, exclusions, limits
def test_D083_first_sync_uploads_kept_files_only(s, proj, tmp_path) -> None:
    db = tmp_path / "store.db"
    p = make(s, proj, db)
    p.start()
    try:
        got = stored(db)
        assert set(got) == {"runs/RUN-1/reviews.jsonl", "users/users.json", "governance/change_log.jsonl",
                            "config/profile_bis_credit_v1.3.yaml"}
        assert got["runs/RUN-1/reviews.jsonl"] == b'{"a": 1}\n'
        st = p.status()
        assert st["enabled"] and st["restored"] and st["files"] == 4 and st["last_error"] is None and st["last_sync_at"]
    finally:
        p.stop()


def test_D083_change_detection_and_new_files(s, proj, tmp_path) -> None:
    db = tmp_path / "store.db"
    p = make(s, proj, db)
    p.restore()
    assert p.sync_once() == 4
    assert p.sync_once() == 0  # nothing changed
    f = proj / "runs" / "RUN-1" / "reviews.jsonl"
    with open(f, "a", encoding="utf-8") as fh:
        fh.write('{"b": 2}\n')
    (proj / "runs" / "RUN-2").mkdir()
    (proj / "runs" / "RUN-2" / "manifest.json").write_text("{}", encoding="utf-8")
    assert p.sync_once() == 2
    assert stored(db)["runs/RUN-1/reviews.jsonl"].endswith(b'{"b": 2}\n')
    os.utime(f, None)  # touched, same content: read again, not uploaded
    assert p.sync_once() == 0


def test_D083_size_limit_and_exclusions(s, proj, tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO, logger="aegis.persist")
    s = dict(s, max_file_bytes=100)
    (proj / "runs" / "RUN-1" / "big.csv").write_bytes(b"x" * 101)
    (proj / "runs" / "RUN-1" / "x.tmp").write_text("tmp", encoding="utf-8")
    (proj / "runs" / "RUN-1" / "secrets.local.env").write_text("KEY=1", encoding="utf-8")
    db = tmp_path / "store.db"
    p = make(s, proj, db)
    p.restore()
    p.sync_once()
    p.sync_once()
    keys = set(stored(db))
    assert "runs/RUN-1/big.csv" not in keys and "runs/RUN-1/x.tmp" not in keys
    assert "runs/RUN-1/secrets.local.env" not in keys and "users/session.key" not in keys
    assert not any("sealed" in k for k in keys) and "config/roles_v1.0.yaml" not in keys
    big = [r for r in caplog.records if "big.csv" in r.getMessage()]
    assert len(big) == 1 and "larger than 100 bytes" in big[0].getMessage()  # one log line, not every pass
    for bad in ("data/sealed/errors.csv", "runs/../data/sealed/errors.csv", "../outside.txt", "users/session.key",
                "/etc/passwd", "C:/Windows/x", "config/roles_v1.0.yaml", "secrets.local.env"):
        assert p.physical(bad) is None, bad


# --------------------------------------------------------------------------- restore
def test_D083_restore_missing_or_different_files_on_a_fresh_disk(s, proj, tmp_path) -> None:
    db = tmp_path / "store.db"
    first = make(s, proj, db)
    first.restore()
    with open(proj / "runs" / "RUN-1" / "reviews.jsonl", "a", encoding="utf-8") as fh:
        fh.write('{"decision": "kept"}\n')
    (proj / "users" / "users.json").write_text('{"users": {"anna@x": {}}}', encoding="utf-8")
    first.sync_once()
    first.stop()
    # a new container: the image's files only (old reviews.jsonl), no users.json, no profile v1.3
    fresh = tmp_path / "fresh"
    (fresh / "runs" / "RUN-1").mkdir(parents=True)
    (fresh / "runs" / "RUN-1" / "reviews.jsonl").write_text('{"a": 1}\n', encoding="utf-8")
    image_copy = fresh / "governance"
    image_copy.mkdir()
    (image_copy / "change_log.jsonl").write_text("{}\n", encoding="utf-8")
    same_before = (image_copy / "change_log.jsonl").stat().st_mtime_ns
    second = make(s, fresh, db)
    assert second.restore() is True
    assert (fresh / "runs" / "RUN-1" / "reviews.jsonl").read_text(encoding="utf-8").endswith('{"decision": "kept"}\n')
    assert "anna@x" in (fresh / "users" / "users.json").read_text(encoding="utf-8")
    assert (fresh / "config" / "profile_bis_credit_v1.3.yaml").read_text(encoding="utf-8") == "x: 1\n"
    assert (image_copy / "change_log.jsonl").stat().st_mtime_ns == same_before  # identical: not rewritten
    assert second.status()["restored_at_start"] == 3
    assert second.sync_once() == 0  # nothing new to send back


def test_D083_env_overrides_for_runs_and_users(s, proj, tmp_path, monkeypatch) -> None:
    db = tmp_path / "store.db"
    make(s, proj, db).sync_once()
    elsewhere = tmp_path / "volume"
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(elsewhere / "runs"))
    monkeypatch.setenv("AEGIS_USERS_DIR", str(elsewhere / "users"))
    p = make(s, tmp_path / "empty_proj", db)
    p.restore()
    assert (elsewhere / "runs" / "RUN-1" / "reviews.jsonl").is_file()
    assert (elsewhere / "users" / "users.json").is_file()
    (elsewhere / "users" / "users_log.jsonl").write_text("{}\n", encoding="utf-8")
    p.sync_once()
    assert "users/users_log.jsonl" in stored(db)  # logical names stay the same


def test_D083_nothing_uploaded_before_a_successful_restore(s, proj, tmp_path) -> None:
    db = tmp_path / "store.db"
    calls = {"n": 0}

    def flaky() -> persist.Database:
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError(f"could not connect to {SECRET_URL}")
        return persist.SqliteDatabase(str(db), s["table"])

    p = persist.Persister(s, flaky, proj, SECRET_URL)
    assert p.restore() is False and p.status()["restored"] is False
    assert "could not be reached" in p.status()["last_error"]
    assert p.sync_once() == 4  # the next pass restores first, then uploads
    assert p.status()["restored"] is True and p.status()["last_error"] is None


def test_D083_shutdown_does_a_final_sync(s, proj, tmp_path) -> None:
    db = tmp_path / "store.db"
    s = dict(s, sync_interval_seconds=3600)  # the timer would not fire during the test
    p = make(s, proj, db)
    p.start()
    (proj / "governance" / "active_profile.jsonl").write_text('{"v": "1.3"}\n', encoding="utf-8")
    p.stop()
    assert stored(db)["governance/active_profile.jsonl"] == b'{"v": "1.3"}\n'


def test_D083_flush_wakes_the_background_sync(s, proj, tmp_path) -> None:
    import time

    db = tmp_path / "store.db"
    p = make(s, proj, db)
    p.s = dict(s, sync_interval_seconds=3600)
    p.start()
    try:
        (proj / "users" / "users_log.jsonl").write_text('{"action": "deleted"}\n', encoding="utf-8")
        p.flush(wait=False)
        deadline = time.monotonic() + 10
        while "users/users_log.jsonl" not in stored(db) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert "users/users_log.jsonl" in stored(db)
    finally:
        p.stop()


# --------------------------------------------------------------------------- URL and masking
def test_D083_url_parsing_and_ssl() -> None:
    a = persist.parse_url(SECRET_URL)
    assert a == {"user": "neon_user", "password": "S3cretPassw0rd", "host": "ep-quiet-sky-123.eu-central-1.aws.neon.tech",
                 "port": 5432, "database": "aegis", "ssl": True}
    assert persist.parse_url("postgres://u:p%40ss@h:6543/db")["password"] == "p@ss"
    assert persist.parse_url("postgres://u:p@h/db")["ssl"] is True  # SSL unless told otherwise
    assert persist.parse_url("postgresql://u:p@h/db?sslmode=disable")["ssl"] is False
    for bad in ("mysql://u:p@h/db", "postgres://h", "not a url", "postgres://u:p@h:notaport/db"):
        with pytest.raises(persist.PersistError) as e:
            persist.parse_url(bad)
        assert "DATABASE_URL" in str(e.value) and "u:p" not in str(e.value)


def test_D083_connection_string_never_shown(s, proj, tmp_path, caplog, monkeypatch) -> None:
    caplog.set_level(logging.DEBUG)
    assert "S3cretPassw0rd" not in persist.mask(f"boom {SECRET_URL} and S3cretPassw0rd", SECRET_URL)
    assert "neon.tech" not in persist.mask(f"error: {SECRET_URL}")

    def broken() -> persist.Database:
        raise RuntimeError(f"password authentication failed for {SECRET_URL} (S3cretPassw0rd)")

    p = persist.Persister(s, broken, proj, SECRET_URL)
    p.restore()
    p.sync_once()
    texts = [r.getMessage() for r in caplog.records] + [str(p.status())]
    for t in texts:
        assert "S3cretPassw0rd" not in t and "neon_user:" not in t, t
    # the real driver refuses a bad address without showing it
    with pytest.raises(persist.PersistError) as e:
        persist.PgDatabase("postgres://u:S3cretPassw0rd@", "aegis_files", 1)
    assert "S3cretPassw0rd" not in str(e.value)


# --------------------------------------------------------------------------- endpoint, app hooks
def test_D083_status_endpoint_admin_only(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from api.main import app
    from conftest import sign_in

    viewer = sign_in(TestClient(app, raise_server_exceptions=False), "qa.persist.viewer@example.com", roles=["viewer"])
    r = viewer.get("/api/persistence/status")
    assert r.status_code == 403 and "see the storage status" in r.json()["detail"]
    assert TestClient(app).get("/api/persistence/status").status_code == 401
    admin = sign_in(TestClient(app, raise_server_exceptions=False), "qa.persist.admin@example.com", roles=["admin"])
    r = admin.get("/api/persistence/status")
    assert r.status_code == 200 and r.json()["enabled"] is False and set(r.json()) == {
        "enabled", "restored", "last_sync_at", "files", "bytes", "restored_at_start", "uploaded_since_start",
        "last_error"}


def test_D083_app_startup_restores_and_shutdown_flushes(s, proj, tmp_path, monkeypatch) -> None:
    """startup() with an injected database (the app calls it with Postgres when DATABASE_URL is set)."""
    db = tmp_path / "store.db"
    seed = make(s, proj, db)
    seed.sync_once()
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    persist.startup(connect=lambda: persist.SqliteDatabase(str(db), s["table"]), project_root=fresh)
    try:
        assert persist.status()["enabled"] is True and persist.status()["restored_at_start"] == 4
        assert (fresh / "users" / "users.json").is_file()
        (fresh / "runs" / "RUN-1" / "evidence.json").write_text("{}", encoding="utf-8")
    finally:
        persist.shutdown()
    assert "runs/RUN-1/evidence.json" in stored(db)
    assert persist.status()["enabled"] is False


def test_D083_docker_and_render_files() -> None:
    render = yaml.safe_load((PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8"))
    env = {e["key"]: e for e in render["services"][0]["envVars"]}
    assert env["DATABASE_URL"].get("sync") is False and "value" not in env["DATABASE_URL"]
    assert "disk" not in render["services"][0]
    df = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "requirements.txt" in df


def test_D083_neon_url_shapes(caplog) -> None:
    caplog.set_level(logging.INFO, logger="aegis.persist")
    for host in ("ep-cool-name-a1b2c3d4.c-10.eu-central-1.aws.neon.tech",
                 "ep-cool-name-a1b2c3d4-pooler.c-10.eu-central-1.aws.neon.tech"):
        url = f"postgresql://neondb_owner:npg_S3cretValue@{host}/neondb?sslmode=require&channel_binding=require"
        a = persist.parse_url(url)
        assert a == {"user": "neondb_owner", "password": "npg_S3cretValue", "host": host, "port": 5432,
                     "database": "neondb", "ssl": True}
    logs = " ".join(r.getMessage() for r in caplog.records)
    assert "channel_binding" in logs and "npg_S3cretValue" not in logs and "require&" not in logs
