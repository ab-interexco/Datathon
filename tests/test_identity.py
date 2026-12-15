"""Sign-in by email (D-065): identification, not proof of identity.

- POST /api/identity validates and normalises the email, sets a signed cookie; GET /api/identity,
  /api/session show it; sign-out clears it.
- Every write that records a person takes it from the cookie; client-sent person fields are ignored;
  without sign-in -> 401 "Please sign in with your email first.".
- Public mode: other people's emails are masked in answers and downloads (JSON, CSV, ZIP); the signed-in
  person sees their own in full. Local mode shows emails in full.
Everything runs on scratch copies of the official runs (AEGIS_RUNS_DIR); the real runs/ is never written.
"""
from __future__ import annotations

import io
import json
import shutil
import time
import zipfile
from pathlib import Path

import pytest

from conftest import PROJECT_ROOT, QA_EMAIL, sign_in

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261214-152919-reference-539c"
BAD_EMAIL = "Please type a valid email address, for example name@company.com."
NOT_SIGNED_IN = "Please sign in with your email first."
ANNA = "anna.reviewer@interexco.fr"
BOB = "bob.viewer@interexco.fr"
PASS = "qa-identity-passcode"
PUBLIC_HOST = "https://qa-identity.trycloudflare.com"


@pytest.fixture
def runs_copy(tmp_path, monkeypatch):
    runs = tmp_path / "qa_identity_runs"
    runs.mkdir()
    shutil.copytree(RUNS / REF_ID, runs / REF_ID)
    monkeypatch.delenv("AEGIS_APP_SETTINGS", raising=False)
    monkeypatch.delenv("AEGIS_PUBLIC_MODE", raising=False)
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    return runs


@pytest.fixture
def app(runs_copy):
    from api.main import app as the_app

    return the_app


@pytest.fixture
def public(monkeypatch, app):
    """Public mode in this process (the answer-key presence check is neutralised: the project folder
    has it; the real check is covered by tests/test_public_mode.py on an archive copy)."""
    from api import public_mode

    monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    monkeypatch.setenv("AEGIS_EDITOR_PASSCODE", PASS)
    monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
    public_mode._failures.clear()
    yield
    public_mode._failures.clear()


def _first_alert(c) -> str:
    return c.get(f"/api/runs/{REF_ID}/alerts").json()["alerts"][0]["alert_id"]


def _decision(aid: str, **over) -> dict:
    d = {"alert_id": aid, "status": "Expected movement", "reason": "QA identity", "why_valid": "Known event",
         "role": "reviewer"}
    d.update(over)
    return d


# --------------------------------------------------------------------------- sign-in itself
@pytest.mark.parametrize("raw,expected", [
    ("Anna.Reviewer@InterExco.FR", "anna.reviewer@interexco.fr"),
    ("  name@company.com  ", "name@company.com"),
    ("a.b+tag@sub.example.co.uk", "a.b+tag@sub.example.co.uk"),
])
def test_D065_valid_email_normalised_and_shown(app, raw, expected) -> None:
    c = TestClient(app)
    assert c.get("/api/identity").json() == {"signed_in": False, "email": None}
    r = c.post("/api/identity", json={"email": raw})
    assert r.status_code == 200 and r.json() == {"signed_in": True, "email": expected}
    sc = r.headers["set-cookie"]
    assert sc.startswith("aegis_identity=") and "HttpOnly" in sc and "SameSite=strict" in sc
    assert "Secure" not in sc  # local mode (http://localhost): Secure only in public mode
    assert c.get("/api/identity").json() == {"signed_in": True, "email": expected}
    assert c.get("/api/session").json()["email"] == expected


@pytest.mark.parametrize("bad", ["", "   ", "no-at-sign", "two@@at.com", "a@b", "a@b.", "a@.com", "@company.com",
                                 "name@company com", "na me@company.com", "x" * 250 + "@a.com", None, 5, ["a@b.com"]])
def test_D065_invalid_email_422_plain_message(app, bad) -> None:
    c = TestClient(app)
    r = c.post("/api/identity", json={"email": bad})
    assert r.status_code == 422, r.text
    assert r.json() == {"detail": BAD_EMAIL, "fields": [{"field": "email", "message": BAD_EMAIL}]}
    assert "set-cookie" not in r.headers
    assert c.get("/api/identity").json()["signed_in"] is False


def test_D065_sign_out_clears_cookie(app) -> None:
    c = sign_in(TestClient(app), ANNA)
    r = c.post("/api/identity/sign-out")
    assert r.status_code == 200 and r.json() == {"signed_in": False, "email": None}
    assert c.get("/api/identity").json() == {"signed_in": False, "email": None}


def test_D065_tampered_expired_or_foreign_cookie_is_not_a_sign_in(app, monkeypatch) -> None:
    import base64

    from api import identity, public_mode

    s = identity.load_settings()
    good, _ = identity.make_cookie(ANNA, s)
    enc, exp, sig = good.split(".")
    other = base64.urlsafe_b64encode(BOB.encode()).decode().rstrip("=")
    expired, _ = identity.make_cookie(ANNA, s, now=time.time() - 13 * 3600)
    monkeypatch.delenv("AEGIS_SESSION_SECRET", raising=False)
    saved = public_mode._RANDOM_SECRET
    public_mode._RANDOM_SECRET = b"another-secret-entirely-32-bytes!"
    try:
        foreign, _ = identity.make_cookie(ANNA, s)
    finally:
        public_mode._RANDOM_SECRET = saved
    bad = {"other email, same signature": f"{other}.{exp}.{sig}", "later expiry": f"{enc}.{int(exp) + 60}.{sig}",
           "signature flipped": f"{enc}.{exp}.{sig[:-1]}{'A' if sig[-1] != 'A' else 'B'}", "expired": expired,
           "other secret": foreign, "editor-cookie shape": f"{exp}.{sig}", "empty": "", "garbage": "a.b.c"}
    for label, value in bad.items():
        c = TestClient(app)
        c.cookies.set("aegis_identity", value)
        assert c.get("/api/identity").json()["signed_in"] is False, label
        r = c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(_first_alert(c)))
        assert r.status_code == 401 and r.json() == {"detail": NOT_SIGNED_IN}, label
    c = TestClient(app)
    c.cookies.set("aegis_identity", good)
    assert c.get("/api/identity").json() == {"signed_in": True, "email": ANNA}


# --------------------------------------------------------------------------- writes use the sign-in
WRITES = [
    ("POST", "/api/runs", {"dataset": "reference", "run_by": "x"}),
    ("POST", f"/api/runs/{REF_ID}/reviews", {"alert_id": "x", "status": "Deferred", "reviewer_id": "x"}),
    ("POST", f"/api/runs/{REF_ID}/close-review", {"closed_by": "x", "role": "reviewer"}),
    ("POST", f"/api/runs/{REF_ID}/replay", {"run_by": "x"}),
    ("POST", f"/api/runs/{REF_ID}/freeze", {"by": "x"}),
    ("POST", f"/api/runs/{REF_ID}/evaluate", {"by": "x"}),
    ("POST", "/api/reviewer-time/sessions", {"run_id": REF_ID, "reviewer_id": "x"}),
    ("POST", "/api/reviewer-time/sessions/RT-none/decisions", {}),
    ("POST", "/api/changes", {"param": "x", "value": 1, "requested_by": "x", "approved_by": "y", "role": "control_owner"}),
    ("POST", "/api/profiles/activate", {"version": "1.0", "by": "x", "reason": "x", "role": "control_owner"}),
]


@pytest.mark.parametrize("meth,path,body", WRITES)
def test_D065_every_person_write_401_without_sign_in(app, runs_copy, meth, path, body) -> None:
    before = sorted(p.relative_to(runs_copy).as_posix() for p in runs_copy.rglob("*"))
    r = TestClient(app).request(meth, path, json=body)
    assert r.status_code == 401 and r.json() == {"detail": NOT_SIGNED_IN}, (path, r.text)
    assert sorted(p.relative_to(runs_copy).as_posix() for p in runs_copy.rglob("*")) == before


def test_D065_import_401_without_sign_in(app, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AEGIS_IMPORTS_DIR", str(tmp_path / "imports"))
    r = TestClient(app).post("/api/imports", data={"uploaded_by": "x"},
                             files={"file": ("a.csv", b"series_id,country\n", "text/csv")})
    assert r.status_code == 401 and r.json() == {"detail": NOT_SIGNED_IN}
    assert not (tmp_path / "imports").exists()


def test_D065_client_person_fields_ignored(app, runs_copy) -> None:
    c = sign_in(TestClient(app), ANNA)
    aid = _first_alert(c)
    r = c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(aid, reviewer_id="mallory@evil.com"))
    assert r.status_code == 201, r.text
    assert r.json()["decision"]["reviewer_id"] == ANNA
    line = json.loads((runs_copy / REF_ID / "reviews.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert line["reviewer_id"] == ANNA and "mallory" not in json.dumps(line)
    # a decision without any reviewer_id in the body is complete (the sign-in fills it)
    r = c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(aid))
    assert r.status_code == 201 and r.json()["decision"]["reviewer_id"] == ANNA
    # freeze records the signed-in person, not "by"
    r = c.post(f"/api/runs/{REF_ID}/freeze", json={"by": "mallory@evil.com"})
    assert r.status_code == 200 and r.json()["frozen_by"] == ANNA


def test_D065_timing_session_participant_is_the_signed_in_person(app, tmp_path, monkeypatch) -> None:
    import yaml

    src = yaml.safe_load((PROJECT_ROOT / "config" / "app_settings_v1.0.yaml").read_text(encoding="utf-8"))
    rt_src = yaml.safe_load((PROJECT_ROOT / src["reviewer_time_settings"]).read_text(encoding="utf-8"))
    key = next(iter(rt_src))
    rt_src[key]["storage_dir"] = str(tmp_path / "rt")
    rt_file = tmp_path / "rt_settings.yaml"
    rt_file.write_text(yaml.safe_dump(rt_src), encoding="utf-8")
    src["reviewer_time_settings"] = str(rt_file)
    app_file = tmp_path / "app_settings.yaml"
    app_file.write_text(yaml.safe_dump(src), encoding="utf-8")
    monkeypatch.setenv("AEGIS_APP_SETTINGS", str(app_file))
    c = sign_in(TestClient(app), ANNA)
    r = c.post("/api/reviewer-time/sessions", json={"run_id": REF_ID, "reviewer_id": "someone-else", "n_alerts": 10})
    assert r.status_code == 201, r.text
    sess = r.json()
    assert sess["reviewer_id"] == ANNA
    sid = sess["session_id"]
    alert = c.get(f"/api/reviewer-time/sessions/{sid}/alerts", params={"format": "A"}).json()
    aid = (alert[0] if isinstance(alert, list) else alert["alerts"][0])["alert_id"]
    other = sign_in(TestClient(app), BOB)
    r = other.post(f"/api/reviewer-time/sessions/{sid}/decisions",
                   json={"format": "A", "alert_id": aid, "status": "Deferred", "seconds": 5})
    assert r.status_code == 403
    assert r.json()["detail"] == "This timing session belongs to another person: only they can record its decisions."


# --------------------------------------------------------------------------- masking
def _decide_and_close_as_anna(app) -> TestClient:
    anna = sign_in(TestClient(app, base_url=PUBLIC_HOST), ANNA)
    assert anna.post("/api/unlock", json={"passcode": PASS}).status_code == 200
    aid = _first_alert(anna)
    r = anna.post(f"/api/runs/{REF_ID}/reviews", json=_decision(aid))
    assert r.status_code == 201, r.text
    r = anna.post(f"/api/runs/{REF_ID}/close-review", json={"role": "reviewer"})
    assert r.status_code == 200, r.text
    return anna


def test_D065_public_mode_masks_other_peoples_emails(app, public) -> None:
    anna = _decide_and_close_as_anna(app)
    bob = sign_in(TestClient(app, base_url=PUBLIC_HOST), BOB)
    anon = TestClient(app, base_url=PUBLIC_HOST)
    masked = "a***@interexco.fr"
    for who, client in (("bob", bob), ("anonymous", anon)):
        texts = {
            "reviews": client.get(f"/api/runs/{REF_ID}/reviews").text,
            "alert reviews": client.get(f"/api/runs/{REF_ID}/alerts/{_first_alert(client)}/reviews").text,
            "alerts.csv": client.get(f"/api/runs/{REF_ID}/alerts.csv").text,
            "feedback.csv": client.get(f"/api/runs/{REF_ID}/feedback.csv").text,
            "reviews.jsonl file": client.get(f"/api/runs/{REF_ID}/files/reviews.jsonl").text,
        }
        for name, text in texts.items():
            assert ANNA not in text, (who, name)
        assert masked in texts["reviews"] and masked in texts["reviews.jsonl file"], who
        z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/runs/{REF_ID}/evidence/2/download?include=manifest").content))
        joined = b"".join(z.read(n) for n in z.namelist())
        assert ANNA.encode() not in joined, who
        assert masked.encode() in joined, who
    # the signed-in person sees their own address in full, everywhere
    assert ANNA in anna.get(f"/api/runs/{REF_ID}/reviews").text
    assert ANNA in anna.get(f"/api/runs/{REF_ID}/files/reviews.jsonl").text
    z = zipfile.ZipFile(io.BytesIO(anna.get(f"/api/runs/{REF_ID}/evidence/2/download?include=manifest").content))
    assert ANNA.encode() in b"".join(z.read(n) for n in z.namelist())
    assert anna.get("/api/identity").json()["email"] == ANNA
    assert anna.get("/api/session").json()["email"] == ANNA


def test_D065_local_mode_shows_emails_in_full(app, runs_copy) -> None:
    anna = sign_in(TestClient(app), ANNA)
    assert anna.post(f"/api/runs/{REF_ID}/reviews", json=_decision(_first_alert(anna))).status_code == 201
    bob = sign_in(TestClient(app), BOB)
    assert ANNA in bob.get(f"/api/runs/{REF_ID}/reviews").text
    assert ANNA in TestClient(app).get(f"/api/runs/{REF_ID}/files/reviews.jsonl").text


def test_D065_public_sign_in_needs_no_passcode_but_writes_do(app, public) -> None:
    c = TestClient(app, base_url=PUBLIC_HOST)
    r = c.post("/api/identity", json={"email": ANNA})
    assert r.status_code == 200 and "Secure" in r.headers["set-cookie"]
    r = c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(_first_alert(c)))
    assert r.status_code == 401 and "Unlock editing" in r.json()["detail"]  # passcode still needed
    assert c.post("/api/unlock", json={"passcode": PASS}).status_code == 200
    assert c.post(f"/api/runs/{REF_ID}/reviews", json=_decision(_first_alert(c))).status_code == 201


def test_D065_public_brake_on_invalid_emails(app, public) -> None:
    seq = [TestClient(app, base_url=PUBLIC_HOST).post("/api/identity", json={"email": "bad"},
                                                      headers={"CF-Connecting-IP": "10.7.7.7"}).status_code
           for _ in range(6)]
    assert seq == [422, 422, 422, 422, 429, 429]
    r = TestClient(app, base_url=PUBLIC_HOST).post("/api/identity", json={"email": ANNA},
                                                   headers={"CF-Connecting-IP": "10.7.7.7"})
    assert r.status_code == 429 and r.json()["detail"].startswith("Too many attempts. Please wait")
    ok = TestClient(app, base_url=PUBLIC_HOST).post("/api/identity", json={"email": ANNA},
                                                    headers={"CF-Connecting-IP": "10.7.7.8"})
    assert ok.status_code == 200
    # the passcode brake is a separate counter
    from api import public_mode

    assert public_mode.blocked_for("10.7.7.7", public_mode.load_settings()) == 0


def test_D065_identity_settings_in_config() -> None:
    import yaml

    s = yaml.safe_load((PROJECT_ROOT / "config" / "identity_settings_v1.0.yaml").read_text(encoding="utf-8"))
    s = s["identity_settings"]
    assert s["cookie_name"] == "aegis_identity" and s["max_length"] == 254 and s["max_age_hours"] > 0
    assert s["mask_in_public_mode"] is True


def test_D065_real_runs_untouched() -> None:
    assert (RUNS / REF_ID / "reviews.jsonl").exists() is False or "anna.reviewer" not in \
        (RUNS / REF_ID / "reviews.jsonl").read_text(encoding="utf-8")
