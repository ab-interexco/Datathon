"""QA for D-083 persistence (owner: qa-tester). SQLite test double only - never a real database.
Gaps beyond tests/test_persist.py: hostile rows in the store (paths outside the kept folders, secrets,
the answer key) are never written on restore; files outside the kept folders are never uploaded, even when
named like kept ones; the app without DATABASE_URL is unchanged (no thread, status off, no table)."""
from __future__ import annotations

import hashlib
import sqlite3
import threading
from pathlib import Path

import pytest

from conftest import PROJECT_ROOT
from api import persist
from test_persist import make, proj, s, stored  # noqa: F401 - fixtures reused

TestClient = pytest.importorskip("fastapi.testclient").TestClient

HOSTILE = ["../evil.txt", "runs/../../evil.txt", "runs/../api/evil.py", "/etc/evil", "C:/evil.txt",
           "users/session.key", "data/sealed/errors.csv", "runs/RUN-1/sealed_copy.csv", "runs/RUN-1/app.env",
           "runs/RUN-1/my_secret.txt", "api/main.py", "config/roles_v1.0.yaml", "aegis/__init__.py",
           "runs\\..\\..\\evil2.txt", "governance/../../evil3.txt", "config/profile_x/../../../evil4.yaml"]


def _plant(db_file: Path, rows: dict[str, bytes], table: str = "aegis_files") -> None:
    db = persist.SqliteDatabase(str(db_file), table)
    db.ensure_table()
    for p, c in rows.items():
        db.put(p, c, hashlib.sha256(c).hexdigest())
    db.close()


def test_D083_QA_hostile_rows_never_written_on_restore(s, proj, tmp_path) -> None:  # noqa: F811
    db = tmp_path / "store.db"
    _plant(db, {p: b"HOSTILE " + p.encode() for p in HOSTILE} | {"runs/RUN-1/ok.json": b"{}"})
    before = {q: q.read_bytes() for q in proj.rglob("*") if q.is_file()}
    outside_before = {q for q in tmp_path.rglob("*") if q.is_file()}
    pr = make(s, proj, db)
    assert pr.restore() is True
    assert (proj / "runs" / "RUN-1" / "ok.json").read_bytes() == b"{}"
    for q, data in before.items():
        assert q.read_bytes() == data, f"overwritten: {q}"
    new = {q for q in tmp_path.rglob("*") if q.is_file()} - outside_before
    assert new == {proj / "runs" / "RUN-1" / "ok.json"}, sorted(str(x) for x in new)
    assert pr.status()["restored_at_start"] == 1


def test_D083_QA_damaged_row_not_restored(s, proj, tmp_path) -> None:  # noqa: F811
    db = tmp_path / "store.db"
    _plant(db, {"runs/RUN-1/x.json": b"good"})
    con = sqlite3.connect(db)
    con.execute("UPDATE aegis_files SET content = ? WHERE path = ?", (b"tampered", "runs/RUN-1/x.json"))
    con.commit()
    con.close()
    pr = make(s, proj, db)
    assert pr.restore() is True
    assert not (proj / "runs" / "RUN-1" / "x.json").exists()


def test_D083_QA_never_uploads_secrets_sealed_or_outside_files(s, proj, tmp_path) -> None:  # noqa: F811
    (proj / "runs" / "RUN-1" / "deploy.env").write_text("DATABASE_URL=postgresql://u:p@h/db\n", encoding="utf-8")
    (proj / "runs" / "RUN-1" / "client_secret.json").write_text("{}", encoding="utf-8")
    (proj / "runs" / "RUN-1" / "sealed_register.csv").write_text("x", encoding="utf-8")
    (proj / "secrets.local.env").write_text("AEGIS_MODEL_API_KEY=aegis_sk_QAFAKE\n", encoding="utf-8")
    (proj / "api").mkdir()
    (proj / "api" / "main.py").write_text("x", encoding="utf-8")
    (proj / "users" / "session.key").write_bytes(b"k" * 32)
    db = tmp_path / "store.db"
    pr = make(s, proj, db)
    pr.restore()
    pr.sync_once()
    pr.stop()
    keys = set(stored(db))
    assert "runs/RUN-1/reviews.jsonl" in keys and "users/users.json" in keys
    bad = [k for k in keys if any(w in k.lower() for w in ("sealed", "secret", ".env", "session.key", "api/", "roles_"))]
    assert bad == [], bad
    blob = b"".join(stored(db).values())
    assert b"postgresql://" not in blob and b"aegis_sk" not in blob


def test_D083_QA_without_database_url_nothing_changes(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    persist.shutdown()
    before = {t.name for t in threading.enumerate()}
    from api.main import app
    from conftest import sign_in

    with TestClient(app, raise_server_exceptions=False) as c:
        assert "aegis-persist" not in {t.name for t in threading.enumerate()} - before
        sign_in(c, roles=["admin"])
        st = c.get("/api/persistence/status").json()
        assert st["enabled"] is False and st["files"] == 0 and st["last_error"] is None
        sign_in(c, email="qa.persist.viewer@example.com", roles=["viewer"])
        assert c.get("/api/persistence/status").status_code == 403
    assert TestClient(app, raise_server_exceptions=False).get("/api/persistence/status").status_code == 401
    persist.flush(wait=True)  # no-op when off
    assert persist.status()["enabled"] is False


def test_D083_QA_render_file_has_no_secret_values() -> None:
    import yaml

    doc = yaml.safe_load((PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8"))
    envs = {e["key"]: e for svc in doc["services"] for e in svc.get("envVars", [])}
    for k in ("DATABASE_URL", "AEGIS_MODEL_API_KEY"):
        assert "value" not in envs[k] and envs[k].get("sync") is False, k
    assert "value" not in envs["AEGIS_SESSION_SECRET"] or envs["AEGIS_SESSION_SECRET"].get("generateValue")
    text = (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "aegis_sk" not in text and "postgresql://" not in text.replace("postgresql://...", "")
