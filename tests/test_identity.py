"""The signed-in person in every record (D-065), now with V2 accounts (D-076).

- Every write that records a person takes it from the signed-in AEGIS account; client-sent person fields
  are ignored; without sign-in -> 401 "Please sign in first: type your email address on the sign-in page.".
- Public mode: other people's emails are masked in answers and downloads (JSON, CSV, ZIP); the signed-in
  person sees their own in full. Local mode shows emails in full.
The email-only sign-in, its cookie and the team passcode are gone (tests/test_accounts.py covers the new
sign-in, cookies, lockout and roles). Everything runs on scratch copies of the official runs
(AEGIS_RUNS_DIR); the real runs/ is never written.
"""
from __future__ import annotations

import io
import json
import shutil
import zipfile
from pathlib import Path

import pytest

from conftest import PROJECT_ROOT, QA_EMAIL, sign_in

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261214-152919-reference-539c"
BAD_EMAIL = "Please type a valid email address, for example name@company.com."
NOT_SIGNED_IN = "Please sign in first: type your email address on the sign-in page."
ANNA = "anna.reviewer@interexco.fr"
BOB = "bob.viewer@interexco.fr"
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
    anna = sign_in(TestClient(app, base_url=PUBLIC_HOST), ANNA)  # V2: roles, no passcode
    aid = _first_alert(anna)
    r = anna.post(f"/api/runs/{REF_ID}/reviews", json=_decision(aid))
    assert r.status_code == 201, r.text
    r = anna.post(f"/api/runs/{REF_ID}/close-review", json={"role": "reviewer"})
    assert r.status_code == 200, r.text
    return anna


def test_D065_public_mode_masks_other_peoples_emails(app, public) -> None:
    anna = _decide_and_close_as_anna(app)
    bob = sign_in(TestClient(app, base_url=PUBLIC_HOST), BOB)
    masked = "a***@interexco.fr"
    assert TestClient(app, base_url=PUBLIC_HOST).get(f"/api/runs/{REF_ID}/reviews").status_code == 401  # V2
    for who, client in (("bob", bob),):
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
    assert ANNA in bob.get(f"/api/runs/{REF_ID}/files/reviews.jsonl").text


def test_D076_public_writes_need_the_role_not_a_passcode(app, public) -> None:
    viewer = sign_in(TestClient(app, base_url=PUBLIC_HOST), BOB, roles=["viewer"])
    r = viewer.post(f"/api/runs/{REF_ID}/reviews", json=_decision(_first_alert(viewer)))
    assert r.status_code == 403 and "Your role does not allow you" in r.json()["detail"]
    anna = sign_in(TestClient(app, base_url=PUBLIC_HOST), ANNA)
    r = anna.post(f"/api/runs/{REF_ID}/reviews", json=_decision(_first_alert(anna)))
    assert r.status_code == 201, r.text
    assert anna.post("/api/unlock", json={"passcode": "x"}).status_code == 410


def test_D065_identity_settings_in_config() -> None:
    import yaml

    s = yaml.safe_load((PROJECT_ROOT / "config" / "identity_settings_v1.0.yaml").read_text(encoding="utf-8"))
    s = s["identity_settings"]
    assert s["cookie_name"] == "aegis_identity" and s["max_length"] == 254 and s["max_age_hours"] > 0
    assert s["mask_in_public_mode"] is True


def test_D065_real_runs_untouched() -> None:
    assert (RUNS / REF_ID / "reviews.jsonl").exists() is False or "anna.reviewer" not in \
        (RUNS / REF_ID / "reviews.jsonl").read_text(encoding="utf-8")
