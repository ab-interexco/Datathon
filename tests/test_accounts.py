"""V2 accounts and roles (D-076, D-078): sign-in by email for people an administrator added, one
superadmin created automatically, roles, four-eyes. No passwords, no links, no tokens.

Every test runs on its OWN scratch users folder and a scratch copy of config/accounts_settings_v1.0.yaml
with the REAL rules (allowed domain societe-generale.fr only, superadmin admin@societe-generale.fr), a
scratch copy of one official run (AEGIS_RUNS_DIR) and, for the four-eyes tests, a scratch governance
store. The real users/, runs/, governance/ and config/ are never written.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
from urllib.parse import quote

import pytest
import yaml

from conftest import PROJECT_ROOT, ensure_user

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261214-152919-reference-539c"
SUPER = "admin@societe-generale.fr"
REAL_SETTINGS = PROJECT_ROOT / "config" / "accounts_settings_v1.1.yaml"   # default since D-088
ROLES_FILE = PROJECT_ROOT / "config" / "roles_v1.1.yaml"
NOT_SIGNED_IN = "Please sign in first: type your email address on the sign-in page."
NO_ACCESS = "This email has no access to AEGIS. Ask your administrator."
USER_KEYS = {"email", "roles", "permissions", "active", "is_superadmin", "created_at", "created_by", "updated_at",
             "updated_by", "last_sign_in_at"}
DAY = 86400

pytestmark = pytest.mark.skipif(not (RUNS / REF_ID).is_dir(), reason="official run not present")


# --------------------------------------------------------------------------- fixtures
@pytest.fixture
def env(tmp_path, monkeypatch):
    """Scratch users folder + real account rules + scratch run copy + scratch governance store."""
    from api import accounts, public_mode

    data = yaml.safe_load(REAL_SETTINGS.read_text(encoding="utf-8"))
    data["accounts_settings"]["users_dir"] = (tmp_path / "users").as_posix()
    settings = tmp_path / "accounts.yaml"
    settings.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    runs = tmp_path / "runs"
    shutil.copytree(RUNS / REF_ID, runs / REF_ID)
    gov = yaml.safe_load((PROJECT_ROOT / "config" / "governance_v1.0.yaml").read_text(encoding="utf-8"))
    gov["governance"]["storage_dir"] = (tmp_path / "governance").as_posix()
    gov_file = tmp_path / "gov.yaml"
    gov_file.write_text(yaml.safe_dump(gov), encoding="utf-8")
    app_set = yaml.safe_load((PROJECT_ROOT / "config" / "app_settings_v1.0.yaml").read_text(encoding="utf-8"))
    app_set["runs_dir"] = runs.as_posix()
    app_set["default_profile"] = "config/profile_bis_credit_v1.0.yaml"
    app_set["governance_settings"] = gov_file.as_posix()
    app_file = tmp_path / "app.yaml"
    app_file.write_text(yaml.safe_dump(app_set, allow_unicode=True), encoding="utf-8")
    monkeypatch.setenv("AEGIS_ACCOUNTS_SETTINGS", str(settings))
    monkeypatch.setenv("AEGIS_USERS_DIR", str(tmp_path / "users"))
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    monkeypatch.setenv("AEGIS_APP_SETTINGS", str(app_file))
    for var in ("AEGIS_PUBLIC_MODE", "AEGIS_TRUST_PROXY", "AEGIS_SESSION_SECRET"):
        monkeypatch.delenv(var, raising=False)
    public_mode._failures.clear()
    accounts.reset_brake()
    yield {"tmp": tmp_path, "users": tmp_path / "users", "runs": runs, "gov": tmp_path / "governance",
           "gov_file": gov_file, "settings": settings, "data": data}
    public_mode._failures.clear()
    accounts.reset_brake()


@pytest.fixture
def app(env):
    from api.main import app as the_app

    return the_app


def login(app, email: str, base_url: str = "http://testserver", **headers) -> TestClient:
    """A new browser (TestClient) that signs in by typing ``email``."""
    c = TestClient(app, base_url=base_url, raise_server_exceptions=False)
    r = c.post("/api/auth/login", json={"email": email}, headers=headers or None)
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def superadmin(app):
    """The superadmin: it exists automatically (D-078), so typing its address signs in."""
    return login(app, SUPER)


def add_person(app, admin: TestClient, email: str, roles: list[str]) -> TestClient:
    r = admin.post("/api/admin/users", json={"email": email, "roles": roles})
    assert r.status_code == 201, r.text
    return login(app, email)


def _users_json(env) -> dict:
    return json.loads((env["users"] / "users.json").read_text(encoding="utf-8"))


def _log_text(env) -> str:
    p = env["users"] / "users_log.jsonl"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def _set_cookie(r) -> str:
    return "; ".join(v for k, v in r.headers.multi_items() if k.lower() == "set-cookie")


# --------------------------------------------------------------------------- settings
def test_D078_settings_hold_the_user_rules() -> None:
    s = yaml.safe_load(REAL_SETTINGS.read_text(encoding="utf-8"))["accounts_settings"]
    assert s["superadmin_email"].lower() == SUPER
    assert s["allowed_domains"] == ["societe-generale.fr"]
    assert s["session_days"] == 30 and s["session_sliding"] is True and s["admin_requires_link"] is False
    assert s["store"] == "file" and s["users_dir_env"] == "AEGIS_USERS_DIR"
    assert s["trust_proxy_headers"] is False and s["trust_proxy_env"] == "AEGIS_TRUST_PROXY"
    assert s["login_max_failures"] >= 1 and s["login_window_minutes"] > 0 and s["sign_in_note"]
    assert not any(w in k for k in s for w in ("password", "token", "link_", "lockout")), "D-078: no secrets"
    r = yaml.safe_load(ROLES_FILE.read_text(encoding="utf-8"))["roles_settings"]
    assert set(r["roles"]) == {"viewer", "reviewer", "analyst", "approver", "admin"}
    assert r["roles"]["viewer"]["permissions"] == [] and r["roles"]["admin"]["permissions"] == ["*"]
    assert "assist.use" not in r["permissions"] and "model.ask" not in r["permissions"]
    assert "model_opinion.ask" in r["roles"]["reviewer"]["permissions"]
    assert "model_opinion.ask" in r["roles"]["analyst"]["permissions"]
    assert r["endpoint_permissions"]["GET /api/model-service/status?check=true"] == "model_opinion.ask"
    for line in (PROJECT_ROOT / ".gitignore", PROJECT_ROOT / ".dockerignore"):
        assert "users/" in line.read_text(encoding="utf-8").splitlines(), line.name


def test_D088_roles_v11_is_wording_only() -> None:
    """roles v1.1 = v1.0 with new user-facing words only; accounts settings v1.1 = v1.0 + roles_file v1.1."""
    from api import accounts

    v10 = yaml.safe_load((PROJECT_ROOT / "config" / "roles_v1.0.yaml").read_text(encoding="utf-8"))["roles_settings"]
    v11 = yaml.safe_load(ROLES_FILE.read_text(encoding="utf-8"))["roles_settings"]
    assert (v10["version"], v11["version"]) == ("1.0", "1.1")
    assert set(v11["permissions"]) == set(v10["permissions"])
    assert {k: v["permissions"] for k, v in v11["roles"].items()} == {k: v["permissions"] for k, v in v10["roles"].items()}
    assert {k: v["label"] for k, v in v11["roles"].items()} == {k: v["label"] for k, v in v10["roles"].items()}
    for k in v10:
        if k not in ("version", "permissions", "roles"):
            assert v11[k] == v10[k], k                          # endpoint map, signed-in / open lists, admin role ...
    texts = list(v11["permissions"].values()) + [r["description"] for r in v11["roles"].values()]
    assert not [t for t in texts if "practice" in t.lower() or "answer card" in t.lower()]
    assert v11["permissions"]["practice.freeze"] == "lock the results of a validation check"
    assert v11["permissions"]["practice.evaluate"] == "compare a validation check with the sealed list of known issues"
    changed = {k for k in v10["permissions"] if v10["permissions"][k] != v11["permissions"][k]}
    assert changed == {"practice.freeze", "practice.evaluate"}
    assert [k for k in v10["roles"] if v10["roles"][k]["description"] != v11["roles"][k]["description"]] == ["analyst"]
    a10 = yaml.safe_load((PROJECT_ROOT / "config" / "accounts_settings_v1.0.yaml").read_text(encoding="utf-8"))
    a11 = yaml.safe_load(REAL_SETTINGS.read_text(encoding="utf-8"))
    a10, a11 = a10["accounts_settings"], a11["accounts_settings"]
    assert a10["roles_file"] == "config/roles_v1.0.yaml" and a11["roles_file"] == "config/roles_v1.1.yaml"
    assert {k: v for k, v in a11.items() if k not in ("version", "roles_file")} == \
        {k: v for k, v in a10.items() if k not in ("version", "roles_file")}
    assert accounts.DEFAULT_SETTINGS.endswith("accounts_settings_v1.1.yaml")


def test_D078_admin_requires_link_true_is_refused(env) -> None:
    from api import accounts
    from aegis.config import ConfigError

    env["data"]["accounts_settings"]["admin_requires_link"] = True
    env["settings"].write_text(yaml.safe_dump(env["data"]), encoding="utf-8")
    os.utime(env["settings"], (1, 1))  # new modification time -> re-read
    with pytest.raises(ConfigError, match="admin_requires_link must be false"):
        accounts.load_settings()


def test_D076_every_write_route_is_mapped_fail_closed(app) -> None:
    from api import accounts

    r = accounts.load_roles()
    mapped = set(r["_plain"]) | r["_signed_in"] | r["_open"]
    writes = {f"{m} {route.path}" for route in accounts.all_routes(app) for m in (getattr(route, "methods", None) or [])
              if route.path.startswith("/api/") and route.path not in accounts.CATCH_ALL_ROUTES
              and m in accounts.WRITE_METHODS}
    assert writes and not (writes - mapped), sorted(writes - mapped)
    assert {k for k in writes if k.startswith("DELETE ")} == {"DELETE /api/admin/users/{email}"}  # D-081 only


def test_D078_store_is_one_swappable_interface(env) -> None:
    from api import accounts, accounts_store

    st = accounts.store()
    assert isinstance(st, accounts_store.FileStore) and st.folder == env["users"]  # AEGIS_USERS_DIR honoured
    for name in ("read", "write", "append_log", "read_log", "session_key", "lock"):
        assert hasattr(st, name), name
    from aegis.config import ConfigError

    with pytest.raises(ConfigError, match="not available yet"):
        accounts_store.get_store("postgres", env["users"])


# --------------------------------------------------------------------------- superadmin, CLI
def test_D078_superadmin_exists_automatically(env, app) -> None:
    assert not (env["users"] / "users.json").exists()
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/auth/login", json={"email": "  Admin@Societe-Generale.fr "})
    assert r.status_code == 200, r.text
    me = r.json()
    assert me == {"signed_in": True, "email": SUPER, "roles": ["admin"], "permissions": me["permissions"],
                  "is_superadmin": True, "can_manage_users": True}
    assert "users.manage" in me["permissions"] and "model_opinion.ask" in me["permissions"]
    u = _users_json(env)["users"][SUPER]
    assert u["created_by"] == "system (first start)" and u["active"] is True and u["last_sign_in_at"]
    log = [json.loads(x) for x in _log_text(env).splitlines()]
    assert [x["action"] for x in log] == ["user_added", "signed_in"]


def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "aegis", "users", *args], cwd=PROJECT_ROOT, env=dict(os.environ),
                          capture_output=True, text=True, timeout=120)


def test_D078_cli_list_add_init(env, app) -> None:
    out = _cli("init-superadmin")
    assert out.returncode == 0 and "created" in out.stdout and SUPER in out.stdout, out.stderr
    assert "already exists" in _cli("init-superadmin").stdout
    out = _cli("add", "Ana.Lyst@societe-generale.fr", "--roles", "analyst,reviewer")
    assert out.returncode == 0 and "ana.lyst@societe-generale.fr" in out.stdout, out.stderr
    out = _cli("add", "viewer.only@societe-generale.fr")
    assert out.returncode == 0 and "roles: viewer" in out.stdout
    out = _cli("add", "x@example.com", "--roles", "viewer")
    assert out.returncode == 1 and "@societe-generale.fr" in out.stderr
    out = _cli("add", "ana.lyst@societe-generale.fr", "--roles", "viewer")
    assert out.returncode == 1 and "already has an account" in out.stderr
    out = _cli("list")
    assert out.returncode == 0 and "[superadmin]" in out.stdout and "ana.lyst@societe-generale.fr" in out.stdout
    rows = json.loads(_cli("list", "--json").stdout)
    assert [u["email"] for u in rows][0] == SUPER and len(rows) == 3
    ana = login(app, "ana.lyst@societe-generale.fr")
    assert ana.get("/api/auth/me").json()["roles"] == ["analyst", "reviewer"]
    by = {json.loads(x)["email"]: json.loads(x)["by"] for x in _log_text(env).splitlines()
          if json.loads(x)["action"] == "user_added"}
    assert by["ana.lyst@societe-generale.fr"] == "command line"


# --------------------------------------------------------------------------- sign-in by email
@pytest.mark.parametrize("email", ["nobody@societe-generale.fr", "someone@example.com", "not-an-email",
                                   SUPER + ".evil.com", "x" * 600])
def test_D078_login_refuses_emails_without_access(env, app, email) -> None:
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/auth/login", json={"email": email})
    assert r.status_code == 403 and r.json()["detail"] == NO_ACCESS and "set-cookie" not in r.headers
    assert r.json()["fields"][0]["field"] == "email"
    assert c.get("/api/runs").status_code == 401
    for bad in ({}, {"email": ""}, {"email": "   "}, {"email": None}, {"email": 5}):
        r = c.post("/api/auth/login", json=bad)
        assert r.status_code == 422 and r.json()["detail"] == "Please type your email address.", bad


def test_D078_deactivated_person_cannot_sign_in_and_is_signed_out_at_once(env, app, superadmin) -> None:
    rev = add_person(app, superadmin, "rev@societe-generale.fr", ["reviewer"])
    assert rev.get("/api/auth/me").json()["roles"] == ["reviewer"]
    r = superadmin.patch(f"/api/admin/users/{quote('rev@societe-generale.fr')}", json={"roles": ["viewer"]})
    assert r.status_code == 200 and r.json()["message"] == "Roles of rev@societe-generale.fr saved. They apply at once."
    assert rev.get("/api/auth/me").json()["roles"] == ["viewer"]
    assert rev.post(f"/api/runs/{REF_ID}/close-review", json={}).status_code == 403
    r = superadmin.patch(f"/api/admin/users/{quote('rev@societe-generale.fr')}", json={"active": False})
    assert r.status_code == 200 and r.json()["user"]["active"] is False
    assert "signed out everywhere" in r.json()["message"]
    assert rev.get("/api/runs").status_code == 401 and rev.get("/api/auth/me").status_code == 401
    r = TestClient(app, raise_server_exceptions=False).post("/api/auth/login", json={"email": "rev@societe-generale.fr"})
    assert r.status_code == 403 and r.json()["detail"] == NO_ACCESS
    users = superadmin.get("/api/admin/users").json()["users"]
    assert any(u["email"] == "rev@societe-generale.fr" and u["active"] is False for u in users)  # deactivated, not deleted
    r = superadmin.patch(f"/api/admin/users/{quote('rev@societe-generale.fr')}", json={"active": True})
    assert r.status_code == 200 and r.json()["message"] == "rev@societe-generale.fr is active again."
    assert rev.get("/api/runs").status_code == 401  # the old session stays ended
    assert login(app, "rev@societe-generale.fr").get("/api/auth/me").json()["roles"] == ["viewer"]
    actions = [json.loads(x)["action"] for x in _log_text(env).splitlines()]
    assert "deactivated" in actions and "reactivated" in actions and "roles_changed" in actions


def test_D078_sign_in_brake_per_connection(env, app, superadmin, monkeypatch) -> None:
    from api import accounts

    s = accounts.load_settings()
    n, window = int(s["login_max_failures"]), float(s["login_window_minutes"])
    c = TestClient(app, raise_server_exceptions=False)
    codes = [c.post("/api/auth/login", json={"email": f"guess{i}@societe-generale.fr"}).status_code
             for i in range(n + 2)]
    assert codes[:n - 1] == [403] * (n - 1) and codes[n - 1:] == [429] * 3
    r = c.post("/api/auth/login", json={"email": SUPER})  # even a good address waits
    assert r.status_code == 429 and "Please wait" in r.json()["detail"] and int(r.headers["Retry-After"]) > 0
    assert superadmin.get("/api/runs").status_code == 200  # already signed in: not affected
    # behind a trusted proxy, another connection (X-Forwarded-For) is counted apart
    r = c.post("/api/auth/login", json={"email": SUPER}, headers={"X-Forwarded-For": "203.0.113.7"})
    assert r.status_code == 429  # proxy headers ignored while the proxy is not trusted
    monkeypatch.setenv("AEGIS_TRUST_PROXY", "1")
    r = c.post("/api/auth/login", json={"email": SUPER}, headers={"X-Forwarded-For": "203.0.113.7"})
    assert r.status_code == 200
    monkeypatch.delenv("AEGIS_TRUST_PROXY")
    real = accounts.clock()
    monkeypatch.setattr(accounts, "clock", lambda: real + window * 60 + 1)
    assert c.post("/api/auth/login", json={"email": SUPER}).status_code == 200  # the window has passed


# --------------------------------------------------------------------------- cookie, session
def test_D078_cookie_flags_lax_httponly_secure_on_https(env, app, monkeypatch) -> None:
    r = TestClient(app).post("/api/auth/login", json={"email": SUPER})
    sc = _set_cookie(r).lower()
    assert "httponly" in sc and "samesite=lax" in sc and "secure" not in sc and "max-age=2592000" in sc
    r = TestClient(app).post("/api/auth/login", json={"email": SUPER}, headers={"X-Forwarded-Proto": "https"})
    assert "secure" not in _set_cookie(r).lower()  # proxy not trusted
    monkeypatch.setenv("AEGIS_TRUST_PROXY", "true")
    r = TestClient(app).post("/api/auth/login", json={"email": SUPER}, headers={"X-Forwarded-Proto": "https"})
    assert "secure" in _set_cookie(r).lower()
    monkeypatch.delenv("AEGIS_TRUST_PROXY")
    r = TestClient(app, base_url="https://testserver").post("/api/auth/login", json={"email": SUPER})
    assert "secure" in _set_cookie(r).lower()


def test_D078_session_30_days_sliding(env, app, superadmin, monkeypatch) -> None:
    from api import accounts

    s = accounts.load_settings()
    p = add_person(app, superadmin, "p@societe-generale.fr", ["viewer"])
    first = p.cookies.get(s["cookie_name"])
    real = accounts.clock()
    monkeypatch.setattr(accounts, "clock", lambda: real + 30)
    r = p.get("/api/runs")
    assert r.status_code == 200 and s["cookie_name"] not in _set_cookie(r)  # not renewed within the first hour
    monkeypatch.setattr(accounts, "clock", lambda: real + 29 * DAY)
    r = p.get("/api/runs")
    assert r.status_code == 200 and _set_cookie(r).startswith(s["cookie_name"] + "=")  # renewed on use
    monkeypatch.setattr(accounts, "clock", lambda: real + 31 * DAY)
    assert p.get("/api/runs").status_code == 200  # the renewed session still runs
    old = TestClient(app, raise_server_exceptions=False)
    old.cookies.set(s["cookie_name"], first)
    assert old.get("/api/runs").status_code == 401  # the first cookie ended after 30 days
    monkeypatch.setattr(accounts, "clock", lambda: real + 70 * DAY)
    assert p.get("/api/runs").status_code == 401  # not used for 30 days: sign in again


def test_D076_logout_and_tampered_cookie(env, app, superadmin) -> None:
    from api import accounts

    p = add_person(app, superadmin, "p@societe-generale.fr", ["viewer"])
    s = accounts.load_settings()
    value = p.cookies.get(s["cookie_name"])
    enc, sv, exp, sig = value.split(".")
    forged_email = base64.urlsafe_b64encode(SUPER.encode()).decode().rstrip("=")
    for bad in (f"{forged_email}.{sv}.{exp}.{sig}", f"{enc}.{int(sv) + 1}.{exp}.{sig}",
                f"{enc}.{sv}.{int(exp) + 999}.{sig}", "garbage", ""):
        c = TestClient(app, raise_server_exceptions=False)
        c.cookies.set(s["cookie_name"], bad)
        assert c.get("/api/runs").status_code == 401, bad
    other_browser = TestClient(app, raise_server_exceptions=False)
    other_browser.cookies.set(s["cookie_name"], value)
    assert other_browser.get("/api/runs").status_code == 200
    r = p.post("/api/auth/logout")
    assert r.json() == {"signed_in": False, "email": None}
    assert other_browser.get("/api/runs").status_code == 401  # sign-out ends every session


def test_D078_sessions_survive_a_restart_with_the_store_key(env, app, superadmin, monkeypatch) -> None:
    from api import accounts, accounts_store, public_mode

    p = add_person(app, superadmin, "p@societe-generale.fr", ["viewer"])
    key = env["users"] / "session.key"
    assert key.is_file() and len(key.read_bytes()) == 32
    before = key.read_bytes()
    monkeypatch.setattr(public_mode, "_RANDOM_SECRET", b"a-new-start-gives-a-new-random-sec")
    monkeypatch.setattr(accounts_store, "_stores", {})  # a new process
    assert p.get("/api/runs").status_code == 200
    assert key.read_bytes() == before  # never overwritten
    for text in (_log_text(env), (env["users"] / "users.json").read_text(encoding="utf-8"),
                 p.get("/api/admin/users").text, p.get("/api/session").text):
        assert before.hex() not in text
    monkeypatch.setenv("AEGIS_SESSION_SECRET", "qa-secret-from-the-environment-0123456789")
    assert p.get("/api/runs").status_code == 401  # the environment secret wins


def test_D078_session_payload_has_sign_in_note(env, app) -> None:
    s = TestClient(app).get("/api/session").json()
    assert s["signed_in"] is False and s["sign_in_note"].startswith("Type the email address")


# --------------------------------------------------------------------------- domain, email
@pytest.mark.parametrize("email", ["someone@example.com", "x@evil.societe-generale.fr",
                                   "x@societe-generale.fr.evil.com", "x@societe-generale.com", "not-an-email",
                                   "", "a b@societe-generale.fr"])
def test_D076_wrong_domain_refused(env, superadmin, email) -> None:
    r = superadmin.post("/api/admin/users", json={"email": email, "roles": ["viewer"]})
    assert r.status_code == 422, r.text
    assert r.json()["fields"][0]["field"] == "email"
    assert "@societe-generale.fr" in r.json()["detail"]
    assert email.strip().lower() not in _users_json(env)["users"] or not email


def test_D078_add_person_lower_cased_no_link_and_access_management_shape(env, app, superadmin) -> None:
    r = superadmin.post("/api/admin/users", json={"email": "  Jane.Doe@Societe-Generale.FR ",
                                                  "roles": ["reviewer", "analyst"]})
    assert r.status_code == 201, r.text
    body = r.json()
    assert set(body) == {"user", "message"}  # no link, no token (D-078)
    assert body["message"] == "jane.doe@societe-generale.fr can now sign in to AEGIS by typing this email address."
    assert set(body["user"]) == USER_KEYS
    assert body["user"]["email"] == "jane.doe@societe-generale.fr" and body["user"]["active"] is True
    assert body["user"]["roles"] == ["reviewer", "analyst"] and body["user"]["last_sign_in_at"] is None
    assert "reviews.decide" in body["user"]["permissions"] and "runs.start" in body["user"]["permissions"]
    users = superadmin.get("/api/admin/users").json()
    assert set(users) == {"users", "roles", "permissions", "admin_role", "default_roles", "allowed_domains",
                          "superadmin_email", "can_grant_admin", "you", "session_days"}
    assert [u["email"] for u in users["users"]] == [SUPER, "jane.doe@societe-generale.fr"]  # superadmin first
    assert users["allowed_domains"] == ["societe-generale.fr"] and users["superadmin_email"] == SUPER
    assert users["can_grant_admin"] is True and users["you"] == SUPER and users["session_days"] == 30
    assert users["default_roles"] == ["viewer"] and users["admin_role"] == "admin"
    assert [x["name"] for x in users["roles"]] == ["viewer", "reviewer", "analyst", "approver", "admin"]
    for role in users["roles"]:
        assert set(role) == {"name", "label", "description", "permissions"} and len(role["description"]) > 20
    assert users["permissions"]["model_opinion.ask"] == "ask the experimental models for an opinion"
    jane = TestClient(app, raise_server_exceptions=False)
    assert jane.post("/api/auth/login", json={"email": "JANE.DOE@societe-generale.fr"}).status_code == 200
    r = superadmin.post("/api/admin/users", json={"email": "jane.doe@societe-generale.fr", "roles": ["viewer"]})
    assert r.status_code == 409
    r = superadmin.post("/api/admin/users", json={"email": "bob@societe-generale.fr", "roles": []})
    assert r.status_code == 422 and r.json()["detail"] == "Choose at least one role."
    r = superadmin.post("/api/admin/users", json={"email": "bob@societe-generale.fr", "roles": ["boss"]})
    assert r.status_code == 422 and "Unknown role" in r.json()["detail"]


# --------------------------------------------------------------------------- superadmin, admin role
def test_D076_superadmin_is_protected(env, app, superadmin) -> None:
    r = superadmin.patch(f"/api/admin/users/{quote(SUPER)}", json={"active": False})
    assert r.status_code == 403 and r.json()["detail"] == "The superadmin account cannot be deactivated."
    r = superadmin.patch(f"/api/admin/users/{quote(SUPER)}", json={"roles": ["viewer"]})
    assert r.status_code == 403 and r.json()["detail"] == "The superadmin always keeps the administrator role."
    other = add_person(app, superadmin, "second.admin@societe-generale.fr", ["admin"])
    for body in ({"active": False}, {"roles": ["viewer"]}):
        r = other.patch(f"/api/admin/users/{quote(SUPER)}", json=body)
        assert r.status_code == 403, body
    assert other.get("/api/admin/users").json()["can_grant_admin"] is False
    u = _users_json(env)["users"][SUPER]
    assert u["active"] is True and u["roles"] == ["admin"]


def test_D076_only_the_superadmin_grants_or_removes_admin(env, app, superadmin) -> None:
    admin2 = add_person(app, superadmin, "admin.two@societe-generale.fr", ["admin"])
    add_person(app, superadmin, "admin.three@societe-generale.fr", ["admin"])
    add_person(app, superadmin, "rev@societe-generale.fr", ["reviewer"])
    only = "Only the superadmin can give or remove the administrator role."
    r = admin2.post("/api/admin/users", json={"email": "new@societe-generale.fr", "roles": ["admin"]})
    assert r.status_code == 403 and r.json()["detail"] == only
    r = admin2.patch(f"/api/admin/users/{quote('rev@societe-generale.fr')}", json={"roles": ["reviewer", "admin"]})
    assert r.status_code == 403 and r.json()["detail"] == only
    r = admin2.patch(f"/api/admin/users/{quote('admin.three@societe-generale.fr')}", json={"roles": ["viewer"]})
    assert r.status_code == 403 and r.json()["detail"] == only
    r = admin2.patch(f"/api/admin/users/{quote('admin.three@societe-generale.fr')}", json={"active": False})
    assert r.status_code == 403
    r = admin2.patch(f"/api/admin/users/{quote('admin.two@societe-generale.fr')}", json={"roles": ["viewer"]})
    assert r.status_code == 403 and "your own" in r.json()["detail"]
    # an admin manages non-admin people
    r = admin2.patch(f"/api/admin/users/{quote('rev@societe-generale.fr')}", json={"roles": ["reviewer", "analyst"]})
    assert r.status_code == 200 and r.json()["user"]["roles"] == ["reviewer", "analyst"]
    r = admin2.post("/api/admin/users", json={"email": "viewer@societe-generale.fr", "roles": ["viewer"]})
    assert r.status_code == 201
    # the superadmin can do it
    r = superadmin.patch(f"/api/admin/users/{quote('rev@societe-generale.fr')}", json={"roles": ["admin"]})
    assert r.status_code == 200 and r.json()["user"]["roles"] == ["admin"]
    r = superadmin.patch(f"/api/admin/users/{quote('admin.three@societe-generale.fr')}", json={"roles": ["viewer"]})
    assert r.status_code == 200
    log = [json.loads(x) for x in _log_text(env).splitlines()]
    changed = [x for x in log if x["action"] == "roles_changed"]
    assert changed and all(x["by"] for x in changed)
    assert any(x["email"] == "rev@societe-generale.fr" and x["by"] == SUPER and x["details"]["new"] == ["admin"]
               for x in changed)


def test_D076_admin_endpoints_need_users_manage(env, app, superadmin) -> None:
    rev = add_person(app, superadmin, "rev@societe-generale.fr", ["reviewer", "analyst", "approver"])
    anon = TestClient(app, raise_server_exceptions=False)
    calls = [("get", "/api/admin/users", None), ("post", "/api/admin/users", {"email": "a@societe-generale.fr",
                                                                              "roles": ["viewer"]}),
             ("patch", f"/api/admin/users/{quote(SUPER)}", {"active": False}),
             ("delete", f"/api/admin/users/{quote(SUPER)}", None)]
    for meth, path, body in calls:
        kw = {"json": body} if body is not None else {}
        assert getattr(anon, meth)(path, **kw).status_code == 401, path
        r = getattr(rev, meth)(path, **kw)
        assert r.status_code == 403 and "manage people" in r.json()["detail"], path


# --------------------------------------------------------------------------- permissions per endpoint
def _concrete(template: str) -> str:
    return (template.replace("{run_id}", REF_ID).replace("{alert_id:path}", "QA-ALERT")
            .replace("{session_id}", "RT-QA").replace("{change_id}", "CHG-QA")
            .replace("{email}", quote("someone@societe-generale.fr")))


def test_D076_every_mapped_endpoint_401_anonymous_403_without_permission(env, app, superadmin) -> None:
    from api import accounts

    r = accounts.load_roles()
    viewer = add_person(app, superadmin, "viewer@societe-generale.fr", ["viewer"])
    anon = TestClient(app, raise_server_exceptions=False)
    reviews = env["runs"] / REF_ID / "reviews.jsonl"
    before = reviews.read_bytes() if reviews.exists() else b""
    checked = 0
    for key, perm in r["endpoint_permissions"].items():
        meth, rest = key.split(" ", 1)
        template, _, query = rest.partition("?")
        if not any(getattr(rt, "path", None) == template for rt in accounts.all_routes(app)):
            continue  # an address of a feature that is not installed
        path = _concrete(template) + (f"?{query}" if query else "")
        a = anon.request(meth, path, json={} if meth != "GET" else None)
        assert a.status_code == 401 and a.json()["detail"] == NOT_SIGNED_IN, (key, a.status_code)
        v = viewer.request(meth, path, json={} if meth != "GET" else None)
        assert v.status_code == 403, (key, v.status_code, v.text)
        assert v.json()["detail"].startswith("Your role does not allow you to " + r["permissions"][perm]), key
        checked += 1
    assert checked >= 18
    # the model-service status is a plain read without ?check=true
    assert viewer.get("/api/model-service/status").status_code == 200
    assert (reviews.read_bytes() if reviews.exists() else b"") == before
    assert not any(p.name.startswith("RUN-") and p.name != REF_ID for p in env["runs"].iterdir())


def _fake_request(app, method: str, path: str, cookie: str | None):
    from starlette.requests import Request

    headers = [(b"host", b"testserver")]
    if cookie:
        headers.append((b"cookie", cookie.encode("ascii")))
    path, _, query = path.partition("?")
    return Request({"type": "http", "method": method, "path": path, "raw_path": path.encode(), "root_path": "",
                    "query_string": query.encode(), "headers": headers, "app": app, "scheme": "http",
                    "server": ("testserver", 80), "client": ("127.0.0.1", 1)})


def test_D076_each_role_gets_exactly_its_permissions(env, app) -> None:
    """authorize() decision for every (role, mapped endpoint) pair = the roles file."""
    from api import accounts

    r = accounts.load_roles()
    s = accounts.load_settings()
    for role in r["roles"]:
        email = f"role.{role}@societe-generale.fr"
        if role == r["admin_role"]:
            email = SUPER  # exists automatically
        else:
            ensure_user(email, [role])
        u = accounts.get_user(email)
        cookie = f"{s['cookie_name']}={accounts.make_cookie(u, s)[0]}"
        perms = set(accounts.permissions_of([role], r))
        for key, perm in r["endpoint_permissions"].items():
            meth, rest = key.split(" ", 1)
            template, _, query = rest.partition("?")
            if not any(getattr(rt, "path", None) == template for rt in accounts.all_routes(app)):
                continue
            got = accounts.authorize(_fake_request(app, meth, _concrete(template) + (f"?{query}" if query else ""),
                                                   cookie))
            if perm in perms:
                assert got is None, (role, key, got)
            else:
                assert got is not None and got[0] == 403, (role, key, got)
        # reading and the read-only verify are open to every signed-in role
        assert accounts.authorize(_fake_request(app, "GET", "/api/runs", cookie)) is None
        assert accounts.authorize(_fake_request(app, "POST", f"/api/runs/{REF_ID}/verify", cookie)) is None
        assert accounts.authorize(_fake_request(app, "GET", "/api/model-service/status?check=false", cookie)) is None
        got = accounts.authorize(_fake_request(app, "GET", "/api/model-service/status?check=1", cookie))
        assert (got is None) == ("model_opinion.ask" in perms), (role, got)
    assert set(accounts.permissions_of(["reviewer"], r)) >= {"model_opinion.ask"}
    assert set(accounts.permissions_of(["analyst"], r)) >= {"model_opinion.ask"}
    assert "model_opinion.ask" not in accounts.permissions_of(["viewer", "approver"], r)
    assert accounts.authorize(_fake_request(app, "GET", "/api/runs", None)) == (401, NOT_SIGNED_IN)
    assert accounts.authorize(_fake_request(app, "GET", "/api/health", None)) is None


def test_D076_reviewer_records_decision_as_signed_in_person(env, app, superadmin) -> None:
    rev = add_person(app, superadmin, "rev@societe-generale.fr", ["reviewer"])
    aid = rev.get(f"/api/runs/{REF_ID}/alerts").json()["alerts"][0]["alert_id"]
    body = {"alert_id": aid, "status": "Expected movement", "reason": "QA", "why_valid": "Known event",
            "reviewer_id": "somebody.else@societe-generale.fr", "role": "viewer"}  # both ignored
    r = rev.post(f"/api/runs/{REF_ID}/reviews", json=body)
    assert r.status_code == 201, r.text
    last = json.loads((env["runs"] / REF_ID / "reviews.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert last["reviewer_id"] == "rev@societe-generale.fr"
    assert rev.post(f"/api/runs/{REF_ID}/verify").status_code == 200


def test_D076_reads_need_a_signed_in_account(env, app, superadmin) -> None:
    anon = TestClient(app, raise_server_exceptions=False)
    for path in ("/api/runs", f"/api/runs/{REF_ID}", f"/api/runs/{REF_ID}/alerts", "/api/changes",
                 f"/api/runs/{REF_ID}/evidence"):
        r = anon.get(path)
        assert r.status_code == 401 and r.json()["detail"] == NOT_SIGNED_IN, path
    assert anon.get("/api/health").status_code == 200
    s = anon.get("/api/session").json()
    assert s["signed_in"] is False and s["can_edit"] is False and s["roles"] == [] and s["passcode_set"] is None
    assert anon.get("/api/auth/me").status_code == 401
    viewer = add_person(app, superadmin, "viewer@societe-generale.fr", ["viewer"])
    assert viewer.get("/api/runs").status_code == 200
    s = viewer.get("/api/session").json()
    assert s["signed_in"] is True and s["email"] == "viewer@societe-generale.fr" and s["can_edit"] is False
    assert viewer.get("/api/identity").json() == {"signed_in": True, "email": "viewer@societe-generale.fr"}


def test_D078_old_identity_address_signs_in_like_login_passcode_gone(env, app, superadmin) -> None:
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/identity", json={"email": "x@societe-generale.fr"})  # never added
    assert r.status_code == 403 and r.json()["detail"] == NO_ACCESS and "set-cookie" not in r.headers
    assert c.get("/api/runs").status_code == 401
    superadmin.post("/api/admin/users", json={"email": "x@societe-generale.fr", "roles": ["viewer"]})
    r = c.post("/api/identity", json={"email": "x@societe-generale.fr"})
    assert r.status_code == 200 and r.json()["email"] == "x@societe-generale.fr"
    assert c.get("/api/runs").status_code == 200
    assert c.post("/api/identity/sign-out").json() == {"signed_in": False, "email": None}
    assert c.get("/api/runs").status_code == 401
    assert c.post("/api/unlock", json={"passcode": "x"}).status_code == 410
    assert c.post("/api/lock").status_code == 410
    for gone in ("/api/auth/accept-invite", "/api/auth/my-link", f"/api/admin/users/{quote(SUPER)}/sign-in-link",
                 f"/api/admin/users/{quote(SUPER)}/reset-link"):
        assert superadmin.post(gone, json={}).status_code in (404, 405), gone  # no links (D-078)


# --------------------------------------------------------------------------- four-eyes
def _waiting_change(env, cid: str, requested_by: str, result: str = "PASS", version: str = "1.1") -> dict:
    rec = {"change_id": cid, "at": "2026-12-15T10:00:00+01:00", "requested_by": requested_by, "approved_by": None,
           "reason": "QA four-eyes", "param": "detection.robust_z.threshold", "old_value": 3.5, "new_value": 4.0,
           "profile_id": "bis_credit", "old_version": "1.0", "new_version": version,
           "old_file": "config/profile_bis_credit_v1.0.yaml", "new_file": f"config/profile_bis_credit_v{version}.yaml",
           "non_regression": {"result": result}, "activated": False}
    env["gov"].mkdir(parents=True, exist_ok=True)
    with open(env["gov"] / "change_log.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


def test_D076_four_eyes_requester_cannot_approve(env, app, superadmin) -> None:
    ana = add_person(app, superadmin, "ana@societe-generale.fr", ["analyst", "approver"])
    appr = add_person(app, superadmin, "appr@societe-generale.fr", ["approver"])
    rev = add_person(app, superadmin, "rev@societe-generale.fr", ["reviewer"])
    _waiting_change(env, "CHG-QA-1", "ana@societe-generale.fr")
    rows = appr.get("/api/changes").json()
    assert rows[0]["approval"] == {"status": "waiting", "by": None, "at": None, "reason": None}
    r = ana.post("/api/changes/CHG-QA-1/approve", json={"reason": "mine"})
    assert r.status_code == 403 and "four-eyes" in r.json()["detail"]
    r = superadmin.post("/api/changes/CHG-QA-1/approve", json={})  # admin, but four-eyes still applies to others
    assert r.status_code == 200, r.text  # the superadmin did not request it
    assert r.json()["decision"] == "approved" and r.json()["by"] == SUPER and r.json()["activated"] is True
    active = [json.loads(x) for x in (env["gov"] / "active_profile.jsonl").read_text(encoding="utf-8").splitlines()]
    assert active[-1]["change_id"] == "CHG-QA-1" and active[-1]["set_by"] == SUPER
    assert active[-1]["path"].endswith("profile_bis_credit_v1.1.yaml")
    assert appr.post("/api/changes/CHG-QA-1/approve").status_code == 409  # already decided
    rows = appr.get("/api/changes").json()
    assert rows[0]["approval"]["status"] == "approved" and rows[0]["approval"]["by"] == SUPER
    # reject: reason required, approver must differ, viewer/reviewer refused
    _waiting_change(env, "CHG-QA-2", "ana@societe-generale.fr")
    assert rev.post("/api/changes/CHG-QA-2/reject", json={"reason": "x"}).status_code == 403
    r = appr.post("/api/changes/CHG-QA-2/reject", json={"reason": ""})
    assert r.status_code == 422 and r.json()["fields"][0]["field"] == "reason"
    r = appr.post("/api/changes/CHG-QA-2/reject", json={"reason": "Not justified"})
    assert r.status_code == 200 and r.json()["decision"] == "rejected" and r.json()["activated"] is False
    # failed non-regression cannot be approved; unknown change 404
    _waiting_change(env, "CHG-QA-3", "ana@societe-generale.fr", result="FAIL")
    r = appr.post("/api/changes/CHG-QA-3/approve")
    assert r.status_code == 409 and "non-regression" in r.json()["detail"]
    assert appr.post("/api/changes/CHG-NOPE/approve").status_code == 404
    # rollback needs settings.approve
    r = ana.post("/api/profiles/activate", json={"version": "1.0", "reason": "roll back"})
    assert r.status_code == 200
    r = rev.post("/api/profiles/activate", json={"version": "1.0", "reason": "roll back"})
    assert r.status_code == 403


def test_D076_settings_request_never_activates(env, app, superadmin, monkeypatch) -> None:
    """POST /api/changes passes activate=False and approved_by=None to the change job."""
    from api import jobs

    seen = {}

    class FakeJob:
        job_id, status = "JOB-QA", "RUNNING"

    def fake_start(kwargs, runs_root):
        seen.update(kwargs)
        return FakeJob()

    monkeypatch.setattr(jobs.registry, "start_change", fake_start)
    ana = add_person(app, superadmin, "ana@societe-generale.fr", ["analyst"])
    r = ana.post("/api/changes", json={"param": "detection.robust_z.threshold", "value": "4", "reason": "QA",
                                       "activate": True, "approved_by": "ana@societe-generale.fr"})
    assert r.status_code == 202, r.text
    assert seen["activate"] is False and seen["approved_by"] is None
    assert seen["requested_by"] == "ana@societe-generale.fr"
    appr = add_person(app, superadmin, "appr@societe-generale.fr", ["approver"])
    assert appr.post("/api/changes", json={"param": "x", "value": "1", "reason": "r"}).status_code == 403


# --------------------------------------------------------------------------- public mode
def test_D076_public_mode_secure_cookie_roles_and_unmasked_people_list(env, app, superadmin, monkeypatch) -> None:
    from api import public_mode

    superadmin.post("/api/admin/users", json={"email": "anna@societe-generale.fr", "roles": ["reviewer"]})
    monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
    host = "https://qa-accounts.trycloudflare.com"
    anon = TestClient(app, base_url=host, raise_server_exceptions=False)
    assert anon.get("/api/runs").status_code == 401
    assert anon.post(f"/api/runs/{REF_ID}/reviews", json={}).status_code == 401
    adm = TestClient(app, base_url=host, raise_server_exceptions=False)
    r = adm.post("/api/auth/login", json={"email": SUPER})
    sc = _set_cookie(r).lower()
    assert r.status_code == 200 and "secure" in sc and "httponly" in sc and "samesite=lax" in sc
    s = adm.get("/api/session").json()
    assert s["public_mode"] is True and s["can_edit"] is True and s["passcode_set"] is None
    people = adm.get("/api/admin/users").json()["users"]
    assert "anna@societe-generale.fr" in [u["email"] for u in people]  # administrators see full addresses
    rev = login(app, "anna@societe-generale.fr", base_url=host)
    assert rev.get("/api/admin/users").status_code == 403
    assert rev.get("/api/auth/me").json()["email"] == "anna@societe-generale.fr"
    r = adm.post("/api/changes", json={})  # D-080: settings changes allowed online (accounts + four-eyes)
    assert r.status_code == 422, r.text  # reaches the form checks
    # with Cloudflare in front (AEGIS_TRUST_CLOUDFLARE=1) the brake counts the Cloudflare client address
    monkeypatch.setenv("AEGIS_TRUST_CLOUDFLARE", "1")
    bad = TestClient(app, base_url=host, raise_server_exceptions=False)
    from api import accounts

    n = int(accounts.load_settings()["login_max_failures"])
    codes = [bad.post("/api/auth/login", json={"email": f"g{i}@societe-generale.fr"},
                      headers={"CF-Connecting-IP": "203.0.113.9"}).status_code for i in range(n)]
    assert codes[-1] == 429
    r = bad.post("/api/auth/login", json={"email": SUPER}, headers={"CF-Connecting-IP": "203.0.113.10"})
    assert r.status_code == 200


# --------------------------------------------------------------------------- deploy settings v1.1 (D-080)
DEPLOY_V10 = PROJECT_ROOT / "config" / "deploy_settings_v1.0.yaml"
DEPLOY_V11 = PROJECT_ROOT / "config" / "deploy_settings_v1.1.yaml"
RETIRED_PASSCODE_KEYS = {"writes_require_passcode", "editor_passcode_env", "session_hours", "cookie_name",
                         "cookie_secure", "brake_max_failures", "brake_wait_seconds", "brake_global_max_failures",
                         "read_only_posts"}


def test_D080_deploy_v11_is_v10_plus_the_listed_changes_and_the_default() -> None:
    from api import public_mode

    v10 = yaml.safe_load(DEPLOY_V10.read_text(encoding="utf-8"))["deploy_settings"]
    v11 = yaml.safe_load(DEPLOY_V11.read_text(encoding="utf-8"))["deploy_settings"]
    head = subprocess.run(["git", "show", "HEAD:config/deploy_settings_v1.0.yaml"], cwd=PROJECT_ROOT,
                          capture_output=True, text=True, encoding="utf-8")
    if head.returncode == 0:
        assert yaml.safe_load(head.stdout) == {"deploy_settings": v10}, "v1.0 must stay unchanged"
    assert v10["settings_changes_enabled_online"] is False and v11["settings_changes_enabled_online"] is True
    assert v11["version"] == "1.1" and v11["allowed_hosts_env"] == "AEGIS_ALLOWED_HOSTS"
    assert not (RETIRED_PASSCODE_KEYS & set(v11))
    changed = {"version", "settings_changes_enabled_online", "banner_text"}
    for k, v in v10.items():
        if k not in RETIRED_PASSCODE_KEYS | changed:
            assert v11[k] == v, k  # every other protection is kept as in v1.0
    assert "passcode" not in v11["banner_text"].lower()
    assert public_mode.DEFAULT_SETTINGS == "config/deploy_settings_v1.1.yaml"


def test_D080_allowed_hosts_env_is_merged(env, app, monkeypatch) -> None:
    from api import public_mode

    s = public_mode.load_settings()
    assert not public_mode.host_allowed("aegis.example.org", s)
    monkeypatch.setenv("AEGIS_ALLOWED_HOSTS", " Aegis.Example.org , https://other.example.net:8443/x ,, ")
    assert public_mode.host_allowed("aegis.example.org", s) and public_mode.host_allowed("AEGIS.example.org:443", s)
    assert public_mode.host_allowed("other.example.net", s)
    assert public_mode.host_allowed("x.trycloudflare.com", s)  # the settings list still applies
    for bad in ("evil.com", "aegis.example.org.evil.com", "sub.aegis.example.org", "aegis.example.org@evil.com"):
        assert not public_mode.host_allowed(bad, s), bad
    monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
    c = TestClient(app, base_url="https://aegis.example.org", raise_server_exceptions=False)
    assert c.get("/api/runs").status_code == 401  # host accepted, then sign-in needed
    assert c.post("/api/auth/login", json={"email": SUPER}).status_code == 200
    monkeypatch.delenv("AEGIS_ALLOWED_HOSTS")
    r = c.get("/api/runs")
    assert r.status_code == 400 and r.json()["detail"] == public_mode.BAD_HOST


def test_D080_settings_changes_online_with_four_eyes(env, app, superadmin, monkeypatch) -> None:
    from api import jobs, public_mode

    seen = {}

    class FakeJob:
        job_id, status = "JOB-QA", "RUNNING"

    def fake_start(kwargs, runs_root):
        seen.update(kwargs)
        return FakeJob()

    monkeypatch.setattr(jobs.registry, "start_change", fake_start)
    for email, roles in (("ana@societe-generale.fr", ["analyst", "approver"]), ("appr@societe-generale.fr", ["approver"]),
                         ("view@societe-generale.fr", ["viewer"])):
        superadmin.post("/api/admin/users", json={"email": email, "roles": roles})
    monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
    host = "https://qa-changes.trycloudflare.com"
    ana, appr, view = (login(app, e, base_url=host) for e in
                       ("ana@societe-generale.fr", "appr@societe-generale.fr", "view@societe-generale.fr"))
    assert ana.get("/api/session").json()["settings_changes_enabled"] is True
    body = {"param": "detection.robust_z.threshold", "value": "4", "reason": "QA online", "activate": True,
            "approved_by": "ana@societe-generale.fr"}
    r = ana.post("/api/changes", json=body)
    assert r.status_code == 202, r.text
    assert seen["activate"] is False and seen["approved_by"] is None and seen["requested_by"] == "ana@societe-generale.fr"
    r = view.post("/api/changes", json=body)
    assert r.status_code == 403 and "request a settings change" in r.json()["detail"]
    assert appr.post("/api/changes", json=body).status_code == 403  # an approver alone cannot request
    _waiting_change(env, "CHG-QA-ONLINE", "ana@societe-generale.fr")
    r = ana.post("/api/changes/CHG-QA-ONLINE/approve", json={})
    assert r.status_code == 403 and "four-eyes" in r.json()["detail"]
    r = appr.post("/api/changes/CHG-QA-ONLINE/approve", json={"reason": "checked"})
    assert r.status_code == 200 and r.json()["activated"] is True and r.json()["by"] == "appr@societe-generale.fr"
    assert view.post("/api/profiles/activate", json={"version": "1.0", "reason": "x"}).status_code == 403
    r = appr.post("/api/profiles/activate", json={"version": "1.0", "reason": "roll back online"})
    assert r.status_code == 200, r.text


# --------------------------------------------------------------------------- deletion (D-081)
DELETED_MSG = "{e} is deleted. They can no longer sign in. The history of their actions is kept."


def test_D081_delete_signs_out_at_once_keeps_history_and_allows_re_adding(env, app, superadmin) -> None:
    rev = add_person(app, superadmin, "rev@societe-generale.fr", ["reviewer"])
    aid = rev.get(f"/api/runs/{REF_ID}/alerts").json()["alerts"][0]["alert_id"]
    r = rev.post(f"/api/runs/{REF_ID}/reviews", json={"alert_id": aid, "status": "Expected movement",
                                                     "reason": "QA", "why_valid": "Known event"})
    assert r.status_code == 201, r.text
    reviews = (env["runs"] / REF_ID / "reviews.jsonl").read_bytes()
    old_cookie = rev.cookies.get("aegis_session")
    r = superadmin.delete(f"/api/admin/users/{quote('Rev@Societe-Generale.fr')}")
    assert r.status_code == 200, r.text
    assert r.json() == {"deleted": "rev@societe-generale.fr", "message": DELETED_MSG.format(e="rev@societe-generale.fr")}
    assert rev.get("/api/runs").status_code == 401 and rev.get("/api/auth/me").status_code == 401  # at once
    r = TestClient(app, raise_server_exceptions=False).post("/api/auth/login", json={"email": "rev@societe-generale.fr"})
    assert r.status_code == 403 and r.json()["detail"] == NO_ACCESS
    assert "rev@societe-generale.fr" not in [u["email"] for u in superadmin.get("/api/admin/users").json()["users"]]
    assert "rev@societe-generale.fr" not in _users_json(env)["users"]
    assert (env["runs"] / REF_ID / "reviews.jsonl").read_bytes() == reviews  # past decisions unchanged
    last = [json.loads(x) for x in _log_text(env).splitlines()][-1]
    assert last["action"] == "deleted" and last["email"] == "rev@societe-generale.fr" and last["by"] == SUPER
    assert last["at"] and last["details"]["roles"] == ["reviewer"]
    assert superadmin.delete(f"/api/admin/users/{quote('rev@societe-generale.fr')}").status_code == 404
    # the same email can be added again as a NEW account; the old browser cookie stays invalid
    again = add_person(app, superadmin, "rev@societe-generale.fr", ["viewer"])
    assert again.get("/api/auth/me").json()["roles"] == ["viewer"]
    stale = TestClient(app, raise_server_exceptions=False)
    stale.cookies.set("aegis_session", old_cookie)
    assert stale.get("/api/runs").status_code == 401
    actions = [json.loads(x)["action"] for x in _log_text(env).splitlines() if "rev@" in x]
    assert actions[:1] == ["user_added"] and "deleted" in actions and actions.count("user_added") == 2


def test_D081_delete_rules(env, app, superadmin) -> None:
    admin2 = add_person(app, superadmin, "admin.two@societe-generale.fr", ["admin"])
    add_person(app, superadmin, "admin.three@societe-generale.fr", ["admin"])
    add_person(app, superadmin, "rev@societe-generale.fr", ["reviewer"])
    viewer = add_person(app, superadmin, "viewer@societe-generale.fr", ["viewer"])
    for who in (superadmin, admin2):
        r = who.delete(f"/api/admin/users/{quote(SUPER)}")
        assert r.status_code == 403 and r.json()["detail"] == "The superadmin account cannot be deleted."
    r = admin2.delete(f"/api/admin/users/{quote('admin.two@societe-generale.fr')}")
    assert r.status_code == 403 and r.json()["detail"] == "You cannot delete your own account. Ask another administrator."
    r = admin2.delete(f"/api/admin/users/{quote('admin.three@societe-generale.fr')}")
    assert r.status_code == 403 and r.json()["detail"] == "Only the superadmin can delete an administrator."
    r = viewer.delete(f"/api/admin/users/{quote('rev@societe-generale.fr')}")
    assert r.status_code == 403 and "manage people" in r.json()["detail"]
    assert TestClient(app).delete(f"/api/admin/users/{quote('rev@societe-generale.fr')}").status_code == 401
    r = admin2.delete(f"/api/admin/users/{quote('nobody@societe-generale.fr')}")
    assert r.status_code == 404 and r.json()["detail"] == "There is no account for nobody@societe-generale.fr."
    assert admin2.delete(f"/api/admin/users/{quote('rev@societe-generale.fr')}").status_code == 200  # admin deletes non-admin
    assert superadmin.delete(f"/api/admin/users/{quote('admin.three@societe-generale.fr')}").status_code == 200
    r = superadmin.patch(f"/api/admin/users/{quote('viewer@societe-generale.fr')}", json={"active": False})
    assert r.status_code == 200 and r.json()["user"]["active"] is False  # deactivate is still there
    left = {u["email"] for u in superadmin.get("/api/admin/users").json()["users"]}
    assert left == {SUPER, "admin.two@societe-generale.fr", "viewer@societe-generale.fr"}


# --------------------------------------------------------------------------- D-25: brake cannot be bypassed
def test_D25_client_headers_are_not_trusted_by_default_and_right_most_hop_when_trusted(env, app, monkeypatch) -> None:
    from api import accounts

    s = accounts.load_settings()
    assert s["trust_cloudflare_header"] is False and s["trusted_proxy_hops"] == 1
    assert s["login_max_failures_all"] >= s["login_max_failures"]
    for public in (False, True):
        if public:
            from api import public_mode

            monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
            monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
        accounts.reset_brake()
        c = TestClient(app, base_url="https://qa-d25.trycloudflare.com" if public else "http://testserver",
                       raise_server_exceptions=False)
        n = int(s["login_max_failures"])
        codes = [c.post("/api/auth/login", json={"email": f"z{i}@societe-generale.fr"},
                        headers={"X-Forwarded-For": f"198.51.100.{i}", "CF-Connecting-IP": f"203.0.113.{i}"}).status_code
                 for i in range(n + 1)]
        assert codes[n - 1:] == [429, 429], (public, codes)  # forged headers ignored: one connection
    # trusted proxy: the client is the entry our proxy appended (right-most), not the forged left-most ones
    monkeypatch.setenv("AEGIS_TRUST_PROXY", "1")
    from starlette.requests import Request

    def req(xff: list[str], cf: str = "") -> Request:
        headers = [(b"x-forwarded-for", v.encode()) for v in xff] + ([(b"cf-connecting-ip", cf.encode())] if cf else [])
        return Request({"type": "http", "method": "POST", "path": "/", "headers": headers, "client": ("10.0.0.2", 1)})

    assert accounts.client_address(req(["6.6.6.6, 7.7.7.7, 198.51.100.7"])) == "198.51.100.7"
    assert accounts.client_address(req(["6.6.6.6", "198.51.100.8"])) == "198.51.100.8"  # two header lines
    assert accounts.client_address(req([])) == "10.0.0.2"
    assert accounts.client_address(req(["198.51.100.9"], cf="1.1.1.1")) == "198.51.100.9"  # Cloudflare not trusted
    monkeypatch.setenv("AEGIS_TRUST_CLOUDFLARE", "1")
    assert accounts.client_address(req(["198.51.100.9"], cf="1.1.1.1")) == "1.1.1.1"
    monkeypatch.delenv("AEGIS_TRUST_PROXY")
    monkeypatch.setenv("AEGIS_TRUST_CLOUDFLARE", "0")
    assert accounts.client_address(req(["198.51.100.9"], cf="1.1.1.1")) == "10.0.0.2"


def test_D25_overall_brake_across_connections(env, app, superadmin, monkeypatch) -> None:
    from api import accounts

    s = accounts.load_settings()
    total, per = int(s["login_max_failures_all"]), int(s["login_max_failures"])
    monkeypatch.setenv("AEGIS_TRUST_PROXY", "1")  # each try really comes from another connection
    c = TestClient(app, raise_server_exceptions=False)
    codes = [c.post("/api/auth/login", json={"email": f"g{i}@societe-generale.fr"},
                    headers={"X-Forwarded-For": f"198.51.{i // 250}.{i % 250}"}).status_code for i in range(total + 1)]
    assert set(codes[:total - 1]) == {403} and codes[total - 1:] == [429, 429]
    assert per < total
    r = c.post("/api/auth/login", json={"email": SUPER}, headers={"X-Forwarded-For": "192.0.2.200"})
    assert r.status_code == 429 and "Please wait" in r.json()["detail"]  # everybody waits for the window
    assert superadmin.get("/api/runs").status_code == 200  # people already signed in are not affected
    real = accounts.clock()
    monkeypatch.setattr(accounts, "clock", lambda: real + float(s["login_window_minutes"]) * 60 + 1)
    assert c.post("/api/auth/login", json={"email": SUPER}, headers={"X-Forwarded-For": "192.0.2.200"}).status_code == 200


def test_D25_launchers_do_not_trust_every_proxy() -> None:
    df = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    launcher = (PROJECT_ROOT / "api" / "__main__.py").read_text(encoding="utf-8")
    assert "forwarded-allow-ips='*'" not in df and 'forwarded_allow_ips="*"' not in launcher


def test_D25_render_settings_secure_cookie_and_cloudflare_address(env, app, monkeypatch) -> None:
    """Exactly the render.yaml environment: public mode + AEGIS_TRUST_PROXY=1 + AEGIS_TRUST_CLOUDFLARE=1, HTTPS
    ending at Render's proxy (the app sees plain http + X-Forwarded-Proto: https)."""
    from api import accounts, public_mode

    render = yaml.safe_load((PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8"))
    renv = {e["key"]: e.get("value") for e in render["services"][0]["envVars"]}
    assert renv["AEGIS_PUBLIC_MODE"] == "1" and renv["AEGIS_TRUST_PROXY"] == "1" and renv["AEGIS_TRUST_CLOUDFLARE"] == "1"
    assert "FORWARDED_ALLOW_IPS" not in renv
    for k in ("AEGIS_PUBLIC_MODE", "AEGIS_TRUST_PROXY", "AEGIS_TRUST_CLOUDFLARE"):
        monkeypatch.setenv(k, renv[k])
    monkeypatch.setattr(public_mode, "forbidden_folders_present", lambda s: [])
    c = TestClient(app, base_url="http://aegis-v2.onrender.com", raise_server_exceptions=False)
    hdr = {"X-Forwarded-Proto": "https", "CF-Connecting-IP": "198.51.100.77",
           "X-Forwarded-For": "6.6.6.6, 198.51.100.77, 10.1.2.3"}
    r = c.post("/api/auth/login", json={"email": SUPER}, headers=hdr)
    sc = _set_cookie(r).lower()
    assert r.status_code == 200 and "secure" in sc and "httponly" in sc and "samesite=lax" in sc
    # Secure also from X-Forwarded-Proto alone (trusted proxy), without public mode
    monkeypatch.delenv("AEGIS_PUBLIC_MODE")
    r = TestClient(app).post("/api/auth/login", json={"email": SUPER}, headers={"X-Forwarded-Proto": "https"})
    assert "secure" in _set_cookie(r).lower()
    monkeypatch.setenv("AEGIS_PUBLIC_MODE", "1")
    # the brake counts the Cloudflare address, whatever the visitor writes in X-Forwarded-For
    n = int(accounts.load_settings()["login_max_failures"])
    codes = [c.post("/api/auth/login", json={"email": f"q{i}@societe-generale.fr"},
                    headers=dict(hdr, **{"X-Forwarded-For": f"203.0.113.{i}, 10.1.2.3"})).status_code for i in range(n)]
    assert codes[-1] == 429
    other = c.post("/api/auth/login", json={"email": SUPER}, headers=dict(hdr, **{"CF-Connecting-IP": "198.51.100.78"}))
    assert other.status_code == 200
