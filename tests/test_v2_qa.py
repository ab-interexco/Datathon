"""QA gate for V2 (D-074 ... D-080; docs/API.md sections 14-15). Owner: qa-tester.

Complements tests/test_accounts.py and tests/test_model_service.py (pipeline-engineer). Safety:
- scratch users folder + scratch accounts settings with the REAL rules (fixtures of test_accounts);
- the model service is ALWAYS a fake (httpx.MockTransport); the key is a fake "aegis_sk_QAFAKE..." value in
  AEGIS_MODEL_API_KEY and the settings copy names a scratch secrets file, so secrets.local.env is never read;
- runs are scratch copies of official runs; the real runs/, users/, governance/, config/ are never written.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import quote

import pytest
import yaml

from conftest import PROJECT_ROOT
from test_accounts import SUPER, add_person, app, env, login, superadmin  # noqa: F401 - fixtures reused

fastapi_testclient = pytest.importorskip("fastapi.testclient")
httpx = pytest.importorskip("httpx")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261214-152919-reference-539c"  # the run test_accounts.env copies
FAKE_KEY = "aegis_sk_QAFAKE_not_a_real_key_0000000000"
KEY_RE = re.compile(rb"aegis_sk", re.I)
PUBLIC = "https://qa-v2.trycloudflare.com"

pytestmark = pytest.mark.skipif(not (RUNS / REF_ID).is_dir(), reason="official run not present")


def _fill(path: str) -> str:
    return (path.replace("{run_id}", REF_ID).replace("{alert_id:path}", "AN03-FR-GAP-2020Q2-M2")
            .replace("{alert_id}", "AN03-FR-GAP-2020Q2-M2").replace("{change_id}", "CHG-QA-0")
            .replace("{session_id}", "RT-QA-0").replace("{email}", quote("x@societe-generale.fr"))
            .replace("{job_id}", "JOB-QA").replace("{version}", "1"))


# --------------------------------------------------------------------------- 1. permissions (fail closed)
def test_V2_viewer_gets_403_on_every_write_route_and_anonymous_401(env, app, superadmin) -> None:  # noqa: F811
    from api import accounts

    viewer = add_person(app, superadmin, "qa.viewer@societe-generale.fr", ["viewer"])
    anon = TestClient(app, raise_server_exceptions=False)
    roles = accounts.load_roles()
    checked = 0
    for route in accounts.all_routes(app):
        if not route.path.startswith("/api/") or route.path in accounts.CATCH_ALL_ROUTES:
            continue
        for m in sorted((getattr(route, "methods", None) or set()) & accounts.WRITE_METHODS):
            key = f"{m} {route.path}"
            if key in roles["_open"]:
                continue
            url = _fill(route.path)
            r = viewer.request(m, url, json={})
            if key in roles["_signed_in"]:
                assert r.status_code != 403, key
            else:
                assert r.status_code == 403, (key, r.status_code, r.text[:200])
                assert "Ask an administrator" in r.json()["detail"] or "not given to any role" in r.json()["detail"], key
            assert anon.request(m, url, json={}).status_code == 401, key
            checked += 1
    assert checked >= 15
    for path in ("/api/runs/{run_id}/quality/model-opinion", "/api/admin/users"):  # GETs behind a permission
        assert viewer.get(_fill(path)).status_code == 403, path
    assert viewer.get("/api/model-service/status?check=true").status_code == 403
    assert viewer.get("/api/model-service/status").status_code == 200  # a plain read


# --------------------------------------------------------------------------- 2. administrators
def test_V2_admin_rules_superadmin_protected_no_self_edit(env, app, superadmin) -> None:  # noqa: F811
    adm2 = add_person(app, superadmin, "qa.admin2@societe-generale.fr", ["admin"])
    add_person(app, superadmin, "qa.admin3@societe-generale.fr", ["admin"])
    add_person(app, superadmin, "qa.rev@societe-generale.fr", ["reviewer"])
    me = quote("qa.admin2@societe-generale.fr")
    patch = lambda c, who, body: c.patch(f"/api/admin/users/{quote(who)}", json=body)  # noqa: E731
    # a (non-super) administrator
    assert patch(adm2, "qa.admin2@societe-generale.fr", {"roles": ["admin", "reviewer"]}).status_code == 403
    assert adm2.patch(f"/api/admin/users/{me}", json={"active": False}).status_code == 403
    assert patch(adm2, "qa.rev@societe-generale.fr", {"roles": ["reviewer", "admin"]}).status_code == 403
    assert patch(adm2, "qa.admin3@societe-generale.fr", {"active": False}).status_code == 403
    assert patch(adm2, "qa.admin3@societe-generale.fr", {"roles": ["viewer"]}).status_code == 403
    assert patch(adm2, SUPER, {"active": False}).status_code == 403
    assert patch(adm2, SUPER, {"roles": ["viewer"]}).status_code == 403
    r = adm2.post("/api/admin/users", json={"email": "qa.new@societe-generale.fr", "roles": ["admin"]})
    assert r.status_code == 403
    r = adm2.post("/api/admin/users", json={"email": "qa.new@societe-generale.fr", "roles": ["reviewer"]})
    assert r.status_code == 201, r.text
    assert patch(adm2, "qa.rev@societe-generale.fr", {"roles": ["analyst"]}).status_code == 200
    # the superadmin
    assert patch(superadmin, SUPER, {"active": False}).status_code == 403
    assert patch(superadmin, SUPER, {"roles": ["viewer"]}).status_code == 403
    assert patch(superadmin, "qa.admin3@societe-generale.fr", {"active": False}).status_code == 200
    # wrong domain / not an email / duplicate
    for email, code in (("qa@example.com", 422), ("qa@societe-generale.fr.evil.com", 422),
                        ("qa@sub.societe-generale.fr", 422), ("not an email", 422), ("qa.new@societe-generale.fr", 409)):
        assert superadmin.post("/api/admin/users", json={"email": email, "roles": ["viewer"]}).status_code == code, email
    log = (env["users"] / "users_log.jsonl").read_text(encoding="utf-8").splitlines()
    assert all(json.loads(x)["by"] for x in log if json.loads(x)["action"] != "signed_in")


# --------------------------------------------------------------------------- 3. changes apply at once
def test_V2_role_change_and_deactivation_apply_at_once(env, app, superadmin) -> None:  # noqa: F811
    rev = add_person(app, superadmin, "qa.anna@societe-generale.fr", ["reviewer"])
    other = login(app, "qa.anna@societe-generale.fr")  # a second browser of the same person
    aid = json.loads((env["runs"] / REF_ID / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"][0]["alert_id"]
    body = {"alert_id": aid, "status": "Expected movement", "reason": "QA", "why_valid": "QA"}
    assert rev.post(f"/api/runs/{REF_ID}/reviews", json=body).status_code == 201
    who = quote("qa.anna@societe-generale.fr")
    assert superadmin.patch(f"/api/admin/users/{who}", json={"roles": ["viewer"]}).status_code == 200
    assert rev.post(f"/api/runs/{REF_ID}/reviews", json=body).status_code == 403  # same cookie, at once
    assert rev.get("/api/auth/me").json()["roles"] == ["viewer"]
    assert superadmin.patch(f"/api/admin/users/{who}", json={"active": False}).status_code == 200
    for c in (rev, other):
        assert c.get("/api/runs").status_code == 401
        assert c.post(f"/api/runs/{REF_ID}/reviews", json=body).status_code == 401
    assert TestClient(app, raise_server_exceptions=False).post(
        "/api/auth/login", json={"email": "qa.anna@societe-generale.fr"}).status_code == 403
    assert superadmin.patch(f"/api/admin/users/{who}", json={"active": True, "roles": ["reviewer"]}).status_code == 200
    assert rev.get("/api/runs").status_code == 401, "an old session came back after reactivation"
    assert login(app, "qa.anna@societe-generale.fr").post(f"/api/runs/{REF_ID}/reviews", json=body).status_code == 201


# --------------------------------------------------------------------------- 4. sign-in brake
def test_V2_sign_in_brake_local_and_public(env, app, superadmin, monkeypatch) -> None:  # noqa: F811
    from api import accounts, public_mode

    n = int(accounts.load_settings()["login_max_failures"])
    c = TestClient(app, raise_server_exceptions=False)
    codes = [c.post("/api/auth/login", json={"email": f"nobody{i}@societe-generale.fr"}).status_code for i in range(n)]
    assert codes[:n - 1] == [403] * (n - 1) and codes[n - 1] == 429  # the n-th refused attempt starts the wait
    r = c.post("/api/auth/login", json={"email": SUPER})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0  # even a good address while blocked
    assert "Please wait" in r.json()["detail"]
    accounts.reset_brake()
    # local mode: X-Forwarded-For is ignored unless the proxy is trusted -> forging it does not help
    codes = [c.post("/api/auth/login", json={"email": f"x{i}@societe-generale.fr"},
                    headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code for i in range(n)]
    assert codes[n - 1] == 429
    accounts.reset_brake()
    monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
    pub = TestClient(app, base_url=PUBLIC, raise_server_exceptions=False)
    codes = [pub.post("/api/auth/login", json={"email": f"y{i}@societe-generale.fr"},
                      headers={"CF-Connecting-IP": "203.0.113.7"}).status_code for i in range(n)]
    assert codes[n - 1] == 429


def test_D25_forged_connection_headers_do_not_bypass_the_brake_public(env, app, monkeypatch) -> None:  # noqa: F811
    from api import accounts, public_mode

    n = int(accounts.load_settings()["login_max_failures"])
    monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
    pub = TestClient(app, base_url=PUBLIC, raise_server_exceptions=False)
    codes = [pub.post("/api/auth/login", json={"email": f"z{i}@societe-generale.fr"},
                      headers={"X-Forwarded-For": f"198.51.100.{i}"}).status_code for i in range(5 * n)]
    assert 429 in codes, "50 refused sign-ins from rotating forged addresses were never slowed down"


# --------------------------------------------------------------------------- 5. public mode: masking
def test_V2_public_mode_masking_still_holds(env, app, superadmin, monkeypatch) -> None:  # noqa: F811
    from api import public_mode

    superadmin.post("/api/admin/users", json={"email": "anna.martin@societe-generale.fr", "roles": ["reviewer"]})
    superadmin.post("/api/admin/users", json={"email": "bob.viewer@societe-generale.fr", "roles": ["viewer"]})
    monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
    anna = login(app, "anna.martin@societe-generale.fr", base_url=PUBLIC)
    bob = login(app, "bob.viewer@societe-generale.fr", base_url=PUBLIC)
    aid = json.loads((env["runs"] / REF_ID / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"][0]["alert_id"]
    r = anna.post(f"/api/runs/{REF_ID}/reviews", json={"alert_id": aid, "status": "Expected movement",
                                                        "reason": "QA masking", "why_valid": "QA"})
    assert r.status_code == 201, r.text
    assert "anna.martin@societe-generale.fr" in anna.get(f"/api/runs/{REF_ID}/reviews").text  # own address in full
    for path in (f"/api/runs/{REF_ID}/reviews", f"/api/runs/{REF_ID}/alerts/{quote(aid, safe='')}/reviews",
                 f"/api/runs/{REF_ID}/files/reviews.jsonl", f"/api/runs/{REF_ID}/feedback.csv"):
        t = bob.get(path)
        assert t.status_code == 200, path
        assert "anna.martin@societe-generale.fr" not in t.text and "nna.martin@" not in t.text, path
    t = bob.get(f"/api/runs/{REF_ID}/files/reviews.jsonl", headers={"Range": "bytes=0-80"})
    assert "anna.martin@" not in t.text
    assert bob.get("/api/admin/users").status_code == 403


# --------------------------------------------------------------------------- 6. model opinion (fake service)
@pytest.fixture
def ms(env, app, superadmin, monkeypatch, tmp_path):  # noqa: F811
    from api import model_service
    from test_model_service import FakeService

    doc = yaml.safe_load((PROJECT_ROOT / "config" / "model_service_settings_v1.1.yaml").read_text(encoding="utf-8"))
    doc["model_service_settings"]["secrets_file"] = str(tmp_path / "qa_no_secrets.env")  # never the real file
    sp = tmp_path / "qa_ms.yaml"
    sp.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    for k in ("AEGIS_MODEL_SERVICE_URL", "AEGIS_MODEL_SERVICE_PREFIX"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AEGIS_MODEL_SERVICE_SETTINGS", str(sp))
    monkeypatch.setenv("AEGIS_MODEL_API_KEY", FAKE_KEY)
    fake = FakeService()
    monkeypatch.setattr(model_service, "make_transport", lambda: httpx.MockTransport(fake.handler))
    model_service._models_cache.clear()
    yield fake
    model_service._models_cache.clear()


def test_V2_model_opinion_needs_the_permission_local_and_public(env, app, superadmin, ms, monkeypatch) -> None:  # noqa: F811
    from api import public_mode

    aid = json.loads((env["runs"] / REF_ID / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"][0]["alert_id"]
    url = f"/api/runs/{REF_ID}/alerts/{quote(aid, safe='')}/model-opinion"
    for suffix in ("loc", "pub"):  # accounts added BEFORE public mode is switched on (the admin client is local)
        for role in ("viewer", "approver", "reviewer", "analyst"):
            r = superadmin.post("/api/admin/users", json={"email": f"qa.{role}.{suffix}@societe-generale.fr", "roles": [role]})
            assert r.status_code == 201, r.text
    for public in (False, True):
        if public:
            monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
            monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
        base = PUBLIC if public else "http://testserver"
        suffix = "pub" if public else "loc"
        for role, code in (("viewer", 403), ("approver", 403), ("reviewer", 200), ("analyst", 200)):
            email = f"qa.{role}.{suffix}@societe-generale.fr"
            c = login(app, email, base_url=base)
            n = len(ms.calls)
            r = c.get(url)
            assert r.status_code == code, (public, role, r.text[:200])
            if code == 403:
                assert len(ms.calls) == n, "the service was called without the permission"
        assert TestClient(app, base_url=base, raise_server_exceptions=False).get(url).status_code == 401


def test_V2_no_model_key_in_answers_logs_run_files_zip_and_verify_after_more_calls(env, app, superadmin, ms, caplog) -> None:  # noqa: F811
    from test_model_service import PLAUS

    caplog.set_level(logging.DEBUG)
    rev = add_person(app, superadmin, "qa.ms@societe-generale.fr", ["reviewer"])
    # the service echoes the key back in its answers and its errors
    ms.answers["/aegis/predict/plausibility"] = {**PLAUS, "echo": FAKE_KEY, "note": f"key {FAKE_KEY}"}
    run = env["runs"] / REF_ID
    alerts = json.loads((run / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"]
    ids = [a["alert_id"] for a in alerts if a.get("country")][:3]
    bodies = [rev.get("/api/model-service/status").content, rev.get("/api/model-service/status?check=true").content]
    bodies.append(rev.get(f"/api/runs/{REF_ID}/alerts/{quote(ids[0], safe='')}/model-opinion").content)
    bodies.append(rev.get(f"/api/runs/{REF_ID}/quality/model-opinion").content)
    assert all(c["key"] == FAKE_KEY for c in ms.calls), "the key must reach the (fake) service in X-Api-Key"
    r = rev.post(f"/api/runs/{REF_ID}/close-review", json={})
    assert r.status_code == 200, r.text
    log_after_close = (run / "model_opinions.jsonl").read_bytes()
    latest = max(int(p.name.split("_v")[1]) for p in run.glob("evidence_v*"))
    man = json.loads((run / f"evidence_v{latest}" / "manifest.json").read_text(encoding="utf-8"))
    assert any(f.get("path") == "model_opinions.jsonl" for f in man["files"])
    # more calls after the close, one of them failing with the key in the error text
    ms.answers["/aegis/predict/controls"] = httpx.Response(500, text=f"boom {FAKE_KEY}")
    for aid in ids[1:]:
        bodies.append(rev.get(f"/api/runs/{REF_ID}/alerts/{quote(aid, safe='')}/model-opinion").content)
    grown = (run / "model_opinions.jsonl").read_bytes()
    assert grown.startswith(log_after_close) and len(grown) > len(log_after_close)  # append-only
    for v in range(1, latest + 1):
        res = rev.post(f"/api/runs/{REF_ID}/verify", json={"version": v}).json()
        assert res.get("intact") is True, (v, res)
    z = rev.get(f"/api/runs/{REF_ID}/evidence/{latest}/download?include=manifest")
    assert z.status_code == 200
    with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
        for name in zf.namelist():
            assert not KEY_RE.search(zf.read(name)), name
    bodies += [rev.get(f"/api/runs/{REF_ID}/files/model_opinions.jsonl").content,
               rev.get(f"/api/runs/{REF_ID}/evidence").content]
    for b in bodies:
        assert not KEY_RE.search(b), b[:200]
    assert "aegis_sk" not in caplog.text.lower()
    for p in run.rglob("*"):
        if p.is_file():
            assert not KEY_RE.search(p.read_bytes()), p
    # a rewritten opinion log (a byte inside the part recorded at Close review) breaks Verify
    (run / "model_opinions.jsonl").write_bytes(b"[" + grown[1:])
    assert rev.post(f"/api/runs/{REF_ID}/verify", json={}).json().get("intact") is not True


# --------------------------------------------------------------------------- 7. repository and image
def test_V2_users_folder_git_and_docker_ignored() -> None:
    r = subprocess.run(["git", "-C", str(PROJECT_ROOT), "check-ignore", "-q", "users/users.json"])
    assert r.returncode == 0, "users/ is not git-ignored"
    r = subprocess.run(["git", "-C", str(PROJECT_ROOT), "check-ignore", "-q", "secrets.local.env"])
    assert r.returncode == 0, "secrets.local.env is not git-ignored"
    lines = [x.strip() for x in (PROJECT_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()]
    assert "users/" in lines or "users" in lines or "/users" in lines
    assert any(x.startswith("secrets") or x in ("*.env", "*.local.env") for x in lines), ".dockerignore: secrets"
    tracked = subprocess.run(["git", "-C", str(PROJECT_ROOT), "ls-files", "users"], capture_output=True, text=True).stdout
    assert tracked.strip() == ""
    docker = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "secrets.local.env" not in docker and not re.search(r"COPY\s+users", docker)


def test_V2_no_model_key_in_tracked_or_new_files() -> None:
    out = subprocess.run(["git", "-C", str(PROJECT_ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         capture_output=True).stdout.decode("utf-8")
    hits = []
    for rel in (x for x in out.split("\0") if x):
        if rel.startswith(("data/sealed", "users/")) or rel == "secrets.local.env":
            continue
        p = PROJECT_ROOT / rel
        if p.is_file() and p.stat().st_size < 5_000_000:
            data = p.read_bytes()
            for m in re.finditer(rb"aegis_sk[A-Za-z0-9_\-]{8,}", data):
                if b"QAFAKE" not in m.group(0) and b"FAKE" not in m.group(0).upper():
                    hits.append(rel)
    assert hits == [], f"a real-looking key in: {sorted(set(hits))}"


# --------------------------------------------------------------------------- 8. evidence of the v1 runs
@pytest.mark.parametrize("rid", ["RUN-20261214-152919-reference-539c", "RUN-20261214-152922-test-592b",
                                 "RUN-20261214-152928-reference-7c3d", "RUN-20261215-145947-reference-0bb2",
                                 "RUN-20261215-150002-reference-6b69", "RUN-20261215-145950-test-4bf3"])
def test_V2_v1_official_runs_still_verify(rid, tmp_path) -> None:
    if not (RUNS / rid).is_dir():
        pytest.skip("run not present")
    copy = tmp_path / "qa_runs" / rid
    shutil.copytree(RUNS / rid, copy)
    envv = dict(os.environ, AEGIS_RUNS_DIR=str(copy.parent), PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, "-m", "aegis", "verify", str(copy), "--json"], cwd=PROJECT_ROOT, env=envv,
                       capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert p.returncode == 0, p.stdout + p.stderr
    assert json.loads(p.stdout[p.stdout.find("{"):]).get("intact") is True


# --------------------------------------------------------------------------- 9. D-080 deployment
def test_V2_D080_public_mode_hosts_end_to_end(env, app, superadmin, monkeypatch) -> None:  # noqa: F811
    from api import public_mode

    superadmin.post("/api/admin/users", json={"email": "qa.host@societe-generale.fr", "roles": ["reviewer"]})
    monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
    monkeypatch.delenv("AEGIS_ALLOWED_HOSTS", raising=False)
    own = "https://aegis.qa-team.fr"
    for host in ("https://evil.example.com", own):
        c = TestClient(app, base_url=host, raise_server_exceptions=False)
        assert c.get("/api/health").status_code == 400, host
        r = c.post("/api/auth/login", json={"email": "qa.host@societe-generale.fr"})
        assert r.status_code == 400 and "set-cookie" not in {k.lower() for k in r.headers}, host
    monkeypatch.setenv("AEGIS_ALLOWED_HOSTS", "aegis.qa-team.fr")
    assert TestClient(app, base_url="https://evil.example.com", raise_server_exceptions=False).get("/api/health").status_code == 400
    assert TestClient(app, base_url="https://aegis.qa-team.fr.evil.com", raise_server_exceptions=False).get("/api/health").status_code == 400
    c = TestClient(app, base_url=own, raise_server_exceptions=False)
    assert c.get("/api/runs").status_code == 401  # anonymous visitors cannot read (V2)
    r = c.post("/api/auth/login", json={"email": "qa.host@societe-generale.fr"})
    assert r.status_code == 200 and "secure" in r.headers.get("set-cookie", "").lower()
    r = c.get("/api/runs")
    assert r.status_code == 200
    h = {k.lower(): v for k, v in r.headers.items()}
    assert h.get("x-frame-options") == "DENY" and "frame-ancestors 'none'" in h.get("content-security-policy", "")
    assert h.get("x-content-type-options") == "nosniff"
    rr = c.get(f"/api/runs/{REF_ID}/files/stage4_alerts.json", headers={"Range": "bytes=0-10"})
    assert rr.status_code == 200 and "accept-ranges" not in {k.lower() for k in rr.headers}
    assert c.post("/api/unlock", json={"passcode": "x"}).status_code == 410
    s = c.get("/api/session").json()
    assert s["public_mode"] is True and s["passcode_set"] is None and "passcode" not in str(s.get("banner")).lower()
    assert s["settings_changes_enabled"] is True  # D-080: allowed online, protected by four-eyes


def test_V2_D080_deploy_v11_is_the_default_without_passcode_keys() -> None:
    from api import public_mode

    assert public_mode.DEFAULT_SETTINGS.endswith("deploy_settings_v1.1.yaml")
    s = public_mode.load_settings()
    assert s.get("settings_changes_enabled_online") is True
    for k in ("editor_passcode_env", "writes_require_passcode", "brake_global_max_failures", "read_only_posts"):
        assert k not in s, k
    assert "passcode" not in str(s.get("banner_text")).lower()


def test_V2_D080_ignore_files_and_writable_image() -> None:
    for rel in (".env", "deploy/.env", "users/users.json", "secrets.local.env"):
        assert subprocess.run(["git", "-C", str(PROJECT_ROOT), "check-ignore", "-q", rel]).returncode == 0, rel
    assert subprocess.run(["git", "-C", str(PROJECT_ROOT), "check-ignore", "-q", "deploy/.env.example"]).returncode != 0
    lines = {x.strip() for x in (PROJECT_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()}
    assert {".env", "deploy/.env", "users/"} <= lines
    docker = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    chown = next(x for x in docker.splitlines() if "chown" in x)
    assert "users" in chown and "config" in chown and "governance" in chown
    assert re.search(r"^USER\s+(?!root)\w+", docker, re.M), "the container must not run as root"


# --------------------------------------------------------------------------- 10. D-081 delete an account
def _has_delete(app) -> bool:  # noqa: F811
    from api import accounts

    return any(r.path == "/api/admin/users/{email}" and "DELETE" in (getattr(r, "methods", None) or set())
               for r in accounts.all_routes(app))


def test_V2_D081_delete_protections_sign_out_log_and_re_add(env, app, superadmin) -> None:  # noqa: F811
    if not _has_delete(app):
        pytest.skip("D-081 DELETE /api/admin/users/{email} not built yet")
    adm2 = add_person(app, superadmin, "qa.del.admin2@societe-generale.fr", ["admin"])
    add_person(app, superadmin, "qa.del.admin3@societe-generale.fr", ["admin"])
    rev = add_person(app, superadmin, "qa.del.rev@societe-generale.fr", ["reviewer"])
    rev2 = login(app, "qa.del.rev@societe-generale.fr")  # a second browser of the same person
    viewer = add_person(app, superadmin, "qa.del.viewer@societe-generale.fr", ["viewer"])
    d = lambda c, who: c.delete(f"/api/admin/users/{quote(who)}")  # noqa: E731
    # protections
    assert d(viewer, "qa.del.rev@societe-generale.fr").status_code == 403          # no users.manage
    assert d(TestClient(app, raise_server_exceptions=False), "qa.del.rev@societe-generale.fr").status_code == 401
    assert d(superadmin, SUPER).status_code == 403                                  # superadmin never deleted
    assert d(adm2, SUPER).status_code == 403
    assert d(adm2, "qa.del.admin2@societe-generale.fr").status_code == 403          # nobody deletes themselves
    assert d(adm2, "qa.del.admin3@societe-generale.fr").status_code == 403          # only the superadmin deletes an admin
    assert d(superadmin, "nobody.here@societe-generale.fr").status_code == 404
    # a decision recorded before the deletion keeps the email
    aid = json.loads((env["runs"] / REF_ID / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"][0]["alert_id"]
    body = {"alert_id": aid, "status": "Expected movement", "reason": "QA delete", "why_valid": "QA"}
    assert rev.post(f"/api/runs/{REF_ID}/reviews", json=body).status_code == 201
    reviews_before = (env["runs"] / REF_ID / "reviews.jsonl").read_bytes()
    # an administrator (not super) deletes a non-admin; the person is signed out everywhere at once
    r = d(adm2, "qa.del.rev@societe-generale.fr")
    assert r.status_code == 200, r.text
    for c in (rev, rev2):
        assert c.get("/api/runs").status_code == 401
        assert c.post(f"/api/runs/{REF_ID}/reviews", json=body).status_code == 401
    r = TestClient(app, raise_server_exceptions=False).post("/api/auth/login", json={"email": "qa.del.rev@societe-generale.fr"})
    assert r.status_code == 403 and "no access" in r.json()["detail"]
    people = [u["email"] for u in superadmin.get("/api/admin/users").json()["users"]]
    assert "qa.del.rev@societe-generale.fr" not in people
    assert (env["runs"] / REF_ID / "reviews.jsonl").read_bytes() == reviews_before  # audit trail kept
    assert "qa.del.rev@societe-generale.fr" in reviews_before.decode("utf-8")
    log = [json.loads(x) for x in (env["users"] / "users_log.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    dele = [x for x in log if "delet" in str(x.get("action", "")).lower()]
    assert len(dele) == 1 and dele[0].get("by") == "qa.del.admin2@societe-generale.fr", dele
    assert any(x.get("action") in ("created", "added", "user_added") or "add" in str(x.get("action")) or "creat" in str(x.get("action"))
               for x in log if x.get("email") == "qa.del.rev@societe-generale.fr"), "the creation entry was lost"
    log_before = (env["users"] / "users_log.jsonl").read_bytes()
    assert d(adm2, "qa.del.rev@societe-generale.fr").status_code == 404           # already gone
    # the superadmin can delete an admin
    assert d(superadmin, "qa.del.admin3@societe-generale.fr").status_code == 200
    # re-adding works; the old sessions stay dead, a new sign-in works
    again = add_person(app, superadmin, "qa.del.rev@societe-generale.fr", ["viewer"])
    assert again.get("/api/auth/me").json()["roles"] == ["viewer"]
    assert rev.get("/api/runs").status_code == 401, "an old session came back after re-adding"
    assert (env["users"] / "users_log.jsonl").read_bytes().startswith(log_before), "users log rewritten"


# --------------------------------------------------------------------------- 11. D-25 re-test (QA)
def test_D25_QA_trusted_proxy_cloudflare_and_overall_limit(env, app, superadmin, monkeypatch) -> None:  # noqa: F811
    from api import accounts, public_mode

    n = int(accounts.load_settings()["login_max_failures"])
    total = int(accounts.load_settings()["login_max_failures_all"])
    monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
    pub = lambda: TestClient(app, base_url=PUBLIC, raise_server_exceptions=False)  # noqa: E731
    bad = lambda c, i, h: c.post("/api/auth/login", json={"email": f"g{i}@societe-generale.fr"}, headers=h).status_code  # noqa: E731
    # 1. no trust configured: rotating CF-Connecting-IP AND X-Forwarded-For are ignored
    for k in ("AEGIS_TRUST_PROXY", "AEGIS_TRUST_CLOUDFLARE"):
        monkeypatch.delenv(k, raising=False)
    accounts.reset_brake()
    codes = [bad(pub(), i, {"CF-Connecting-IP": f"198.51.100.{i}", "X-Forwarded-For": f"203.0.113.{i}"}) for i in range(n)]
    assert codes[-1] == 429, codes
    # 2. Caddy in front (AEGIS_TRUST_PROXY=1, one hop): the entry appended by Caddy (right-most) counts;
    #    the client-written left entries do not
    monkeypatch.setenv("AEGIS_TRUST_PROXY", "1")
    accounts.reset_brake()
    codes = [bad(pub(), i, {"X-Forwarded-For": f"10.{i}.0.1, 192.0.2.10"}) for i in range(n)]
    assert codes[-1] == 429, codes  # same real client, forged left parts -> braked
    r = pub().post("/api/auth/login", json={"email": SUPER}, headers={"X-Forwarded-For": "192.0.2.11"})
    assert r.status_code == 200, r.text  # another real client is not blocked by the first one
    r = pub().post("/api/auth/login", json={"email": SUPER}, headers={"X-Forwarded-For": "1.2.3.4, 192.0.2.10"})
    assert r.status_code == 429  # the blocked client cannot escape by writing a left entry
    # 3. Cloudflare in front (AEGIS_TRUST_CLOUDFLARE=1): CF-Connecting-IP counts per client
    monkeypatch.delenv("AEGIS_TRUST_PROXY", raising=False)
    monkeypatch.setenv("AEGIS_TRUST_CLOUDFLARE", "1")
    accounts.reset_brake()
    codes = [bad(pub(), i, {"CF-Connecting-IP": "198.51.100.77"}) for i in range(n)]
    assert codes[-1] == 429
    assert pub().post("/api/auth/login", json={"email": SUPER}, headers={"CF-Connecting-IP": "198.51.100.78"}).status_code == 200
    # 4. overall limit: rotating trusted addresses are still stopped after login_max_failures_all
    accounts.reset_brake()
    codes = [bad(pub(), i, {"CF-Connecting-IP": f"100.64.{i // 250}.{i % 250}"}) for i in range(total + 1)]
    assert 429 in codes and codes.index(429) <= total, (codes.count(403), total)
    accounts.reset_brake()
