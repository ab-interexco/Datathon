"""Security QA of the online public mode (decisions D-063 / D-064, docs/API.md §11). Owner: qa-tester.

Integration tests run ``tests/public_mode_probe.py`` in a subprocess inside a scratch ``git archive HEAD``
copy made WITHOUT data/sealed (excluded by pathspec, never extracted, never read), with
AEGIS_PUBLIC_MODE=1 and test values for the passcode and the session secret. Nothing is written to the
real project; the live instance (C:\\Users\\PC\\aegis_online, port 8000) is never touched.
Unit tests call api/public_mode.py directly; static tests read Dockerfile / .dockerignore / render.yaml.
"""
from __future__ import annotations

import inspect
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "tests" / "browser"))
from b6_smoke import archive_head  # noqa: E402

PY = sys.executable
PASSCODE = "qa-Pass-" + secrets.token_hex(8)
SECRET = "qa-secret-" + secrets.token_hex(16)
SENTINEL = "QA-SENTINEL-" + secrets.token_hex(6)
LOCKED = "Editing is locked on the online demo. Click 'Unlock editing' and type the team passcode."
SETTINGS_OFF = "Settings can only be changed on the team PC."
# The probe runs on an archive of git HEAD: the v1 AI assistant routes (D-070) exist only in commits made
# before their removal in v2 (D-075); when present there they are refused online with this message.
AI_OFF = "The AI assistant is switched off on the online demo."
AI_POSTS = {"POST /api/runs/{run_id}/alerts/{alert_id:path}/suggest",
            "POST /api/runs/{run_id}/alerts/{alert_id:path}/suggest/{suggestion_id}/outcome"}
NO_CARD = "The answer card is not on this server. Compare on the team PC."
BAD_HOST = "This address is not allowed for this application."
READ_ONLY_POSTS = {"POST /api/unlock", "POST /api/lock", "POST /api/runs/{run_id}/verify",
                   "POST /api/identity", "POST /api/identity/sign-out"}  # D-065: sign-in needs no passcode
SETTINGS_POSTS = {"POST /api/changes", "POST /api/profiles/activate"}


# --------------------------------------------------------------------------- scratch copy + probe
def _env(public: bool, root: Path | None = None, passcode: bool = True) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("AEGIS_")}
    env.update(PYTHONPATH=str(root or ""), QA_SENTINEL=SENTINEL, PYTHONDONTWRITEBYTECODE="1")
    if public:
        env["AEGIS_PUBLIC_MODE"] = "1"
        env["AEGIS_SESSION_SECRET"] = SECRET
        if passcode:
            env["AEGIS_EDITOR_PASSCODE"] = PASSCODE
    return env


@pytest.fixture(scope="module")
def copy_root():
    tmp = Path(tempfile.mkdtemp(prefix="qa_public_"))
    root = archive_head(tmp, "v1")  # V1 regression: passcode + D-065 identity design (V2 public mode: tests/test_v2_qa.py, browser/online_smoke.py)
    assert not (root / "data" / "sealed").exists(), "the scratch copy must not contain the answer key"
    for rel in ("qa_sentinel.txt", "config/qa_sentinel.yaml", "data/raw/qa_sentinel.csv", "api/qa_sentinel.txt"):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"{SENTINEL}\n", encoding="utf-8")
    scripts = tmp / "scripts"
    scripts.mkdir()
    shutil.copy2(PROJECT_ROOT / "tests" / "public_mode_probe.py", scripts / "public_mode_probe.py")
    yield {"tmp": tmp, "root": root, "probe": scripts / "public_mode_probe.py"}
    shutil.rmtree(tmp, ignore_errors=True)


def _probe(copy_root, mode: str) -> dict:
    out = copy_root["tmp"] / f"probe_{mode}.json"
    r = subprocess.run([PY, str(copy_root["probe"]), mode, str(out)], cwd=copy_root["root"],
                       env=_env(mode == "public", copy_root["root"]), capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, f"probe failed:\n{r.stdout[-3000:]}\n{r.stderr[-5000:]}"
    return json.loads(out.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def pub(copy_root):
    return _probe(copy_root, "public")


@pytest.fixture(scope="module")
def loc(copy_root, pub):  # after the public probe (same copy)
    return _probe(copy_root, "local")


# --------------------------------------------------------------------------- writes need the passcode
def test_D064_every_write_route_enumerated_and_401_without_cookie(pub) -> None:
    writes = {k: v for k, v in pub["write_no_cookie"].items() if "(variant)" not in k}
    routes = {f"{meth} {p}" for ms, p in pub["routes"] for meth in ms if meth in ("POST", "PUT", "PATCH", "DELETE")}
    assert set(writes) == routes and len(routes) >= 18, sorted(routes ^ set(writes))  # 14 POST routes + 4 methods of /api/{rest}
    for name, (status, detail) in writes.items():
        if name in SETTINGS_POSTS:
            assert (status, detail) == (403, SETTINGS_OFF), name
        elif name in AI_POSTS:
            assert (status, detail) == (403, AI_OFF), name
        elif name in READ_ONLY_POSTS:
            assert status != 401 and detail not in (LOCKED, SETTINGS_OFF), name
        else:
            assert (status, detail) == (401, LOCKED), (name, status, detail)
    for name, (status, _) in pub["write_no_cookie"].items():
        if "(variant)" in name:  # encoded / dotted / trailing-slash forms never reach a write
            assert status in (401, 403, 404, 405), (name, status)
    assert "variant_bypass" not in pub
    s = pub["session_locked"]
    assert (s["public_mode"], s["can_edit"], s["settings_changes_enabled"], s["compare_available"], s["passcode_set"]) == \
        (True, False, False, False, True)
    assert "changes are temporary" in s["banner"]


def test_D064_writes_allowed_after_unlock_settings_still_403_evaluate_409(pub) -> None:
    assert pub["unlock_right"][0] == 200 and pub["unlock_right"][1]["can_edit"] is True
    assert pub["session_unlocked"]["can_edit"] is True
    for name, (status, detail) in pub["write_with_cookie"].items():
        if name.startswith(("POST /api/changes", "POST /api/profiles/activate")):
            assert (status, detail) == (403, SETTINGS_OFF), name
        elif name == "POST evaluate (official test run)":
            assert (status, detail) == (409, NO_CARD)
        elif name == "POST reviews (complete decision)":
            assert status == 201
        else:  # past the lock: the route's own answer (422 empty body, 403 role rule, 404, 409 ...)
            assert status != 401 and detail not in (LOCKED, SETTINGS_OFF), (name, status, detail)


def test_D064_unlock_answers(pub) -> None:
    assert pub["unlock_empty"] == 422
    assert pub["unlock_wrong"][0] == 401 and pub["unlock_wrong"][1]["detail"] == "This passcode is not right."
    assert pub["unlock_no_passcode_set"] == [503]
    assert pub["writes_no_passcode_set"] == 401


def test_D064_cookie_flags(pub) -> None:
    sc = pub["set_cookie"]
    assert sc.startswith("aegis_editor=")
    flags = {f.strip().split("=")[0].lower(): f.strip() for f in sc.split(";")[1:]}
    assert "httponly" in flags and "secure" in flags
    assert flags["samesite"].lower() == "samesite=strict" and flags["path"] == "Path=/"
    assert flags["max-age"] == "Max-Age=28800"
    assert pub["cookie_value_shape"] is True
    status, body, deleted = pub["lock"]
    assert status == 200 and body["can_edit"] is False and ("Max-Age=0" in deleted or "expires=" in deleted.lower())
    assert pub["after_lock"] == 401


def test_D064_tampered_expired_foreign_cookies_401(pub) -> None:
    cookies = dict(pub["cookies"])
    assert cookies.pop("good cookie (control)") == 422  # passes the lock, then the empty body is refused
    assert cookies and all(v == 401 for v in cookies.values()), cookies


def test_D064_brute_force_brake_per_client_and_global(pub) -> None:
    assert pub["brake_client"] == [401, 401, 401, 401, 429, 429]
    assert pub["brake_retry_after"] and int(pub["brake_retry_after"]) >= 59
    assert pub["brake_message"] == "Too many wrong passcodes. Please wait 60 seconds and try again."
    assert pub["brake_right_while_blocked"] == 429
    assert pub["brake_other_client_ok"] == 200
    assert pub["brake_xff_counted"] == [401, 401, 401, 401, 429]
    assert pub["brake_global_20_forged"][:19] == [401] * 19 and pub["brake_global_20_forged"][19] in (401, 429)
    assert pub["brake_global_new_client_right"] == 429


# --------------------------------------------------------------------------- hosts, headers, answer key
def test_D064_host_allow_list(pub) -> None:
    ok = ("abc.trycloudflare.com", "aegis-demo.onrender.com", "localhost:8000", "127.0.0.1:8000", "localhost")
    for h, (status, detail) in pub["hosts"].items():
        if h == "evil.com#.trycloudflare.com":
            continue  # D-19, own test below
        if h in ok:
            assert status == 200, h
        else:
            assert (status, detail) == (400, BAD_HOST), h


def test_D064_D19_host_with_invalid_characters_refused(pub) -> None:
    assert pub["hosts"]["evil.com#.trycloudflare.com"] == [400, BAD_HOST]


def test_D064_security_headers_on_every_answer(pub) -> None:
    want = pub["security_headers_wanted"]
    assert "frame-ancestors 'none'" in want["Content-Security-Policy"] and "script-src 'self'" in want["Content-Security-Policy"]
    assert "unsafe-eval" not in want["Content-Security-Policy"]
    for what, got in pub["security_headers"].items():
        assert got == want, what


def test_D064_runtime_answer_key_folder_503(pub) -> None:
    assert pub["runtime_forbidden_folder"][0] == 503
    assert pub["after_forbidden_removed"] == 200


def test_D064_startup_refused_when_answer_key_folder_present(copy_root) -> None:
    root = copy_root["root"]
    folder = root / "data" / "sealed"  # an EMPTY folder in the scratch copy; the real one is never touched
    folder.mkdir()
    try:
        r = subprocess.run([PY, "-c", "import api.main"], cwd=root, env=_env(True, root), capture_output=True, text=True,
                           timeout=300)
        assert r.returncode != 0
        assert "Public mode refused to start: these folders must not be on the server: data/sealed" in r.stderr
        local = subprocess.run([PY, "-c", "import api.main"], cwd=root, env=_env(False, root), capture_output=True,
                               text=True, timeout=300)
        assert local.returncode == 0, local.stderr[-2000:]  # local use unchanged
    finally:
        folder.rmdir()


# --------------------------------------------------------------------------- files, leaks, GETs
def test_D064_no_file_outside_run_folders_or_reference_csv(pub) -> None:
    assert pub["sentinel_hits"] == []
    for url, status in pub["traversal"].items():
        assert status in (400, 404, 405), (url, status)


def test_D064_no_response_contains_passcode_or_secret(pub) -> None:
    assert pub["responses"] > 150
    assert pub["leaks"] == []


def test_D064_get_endpoints_never_write(pub) -> None:
    assert pub["get_wrote"] == []
    assert pub["get_status"][f"/api/runs/RUN-20261214-152922-test-592b"] == 200
    assert sum(1 for v in pub["get_status"].values() if v == 200) > 60
    assert all(v < 500 for v in pub["get_status"].values()), {k: v for k, v in pub["get_status"].items() if v >= 500}


def test_D064_local_mode_unaffected(loc) -> None:
    assert loc["local_session"]["public_mode"] is False and loc["local_session"]["can_edit"] is True
    assert loc["local_headers"] == {"content-security-policy": None, "x-frame-options": None}
    assert loc["local_post_no_cookie"] == 422  # no passcode on the team PC: the empty decision itself is refused
    assert loc["local_unlock"]["can_edit"] is True
    assert loc["local_host_cloudflare"] == 400 and loc["local_host_localhost"] == 200
    assert loc["get_wrote"] == [] and loc["sentinel_hits"] == []
    assert all(s in (400, 404, 405) for s in loc["traversal"].values())


# --------------------------------------------------------------------------- unit + static checks
def test_D064_constant_time_passcode_compare(monkeypatch) -> None:
    from api import public_mode as pm

    import threading

    calls = []
    real = pm.hmac.compare_digest
    me = threading.get_ident()  # hmac is global: count only this thread's calls (V2 accounts also use it)
    monkeypatch.setattr(pm.hmac, "compare_digest",
                        lambda a, b: (calls.append((a, b)) if threading.get_ident() == me else None) or real(a, b))
    s = {"editor_passcode_env": "QA_PASS_ENV"}
    monkeypatch.setenv("QA_PASS_ENV", "right-one")
    assert pm.passcode_ok("right-one", s) is True and pm.passcode_ok("right-onx", s) is False
    assert pm.passcode_ok("", s) is False
    assert len(calls) == 3 and all(len(a) == len(b) == 32 for a, b in calls)  # fixed-length digests
    src = inspect.getsource(pm.passcode_ok)
    assert "compare_digest" in src and "==" not in src
    assert "compare_digest" in inspect.getsource(pm.cookie_valid)
    main_src = (PROJECT_ROOT / "api" / "main.py").read_text(encoding="utf-8")
    assert not re.search(r"passcode\s*(==|!=)|(==|!=)\s*[\w.]*passcode", main_src)


def test_D064_cookie_unit(monkeypatch) -> None:
    from api import public_mode as pm

    s = {"session_secret_env": "QA_SECRET_ENV", "session_hours": 8}
    monkeypatch.setenv("QA_SECRET_ENV", "unit-secret")
    v, age = pm.make_cookie(s, now=1_000_000)
    assert age == 28800 and v.startswith("1028800.")
    assert pm.cookie_valid(v, s, now=1_000_001) and not pm.cookie_valid(v, s, now=1_028_801)
    monkeypatch.setenv("QA_SECRET_ENV", "other")
    assert not pm.cookie_valid(v, s, now=1_000_001)


def test_D064_dockerfile_and_dockerignore_exclude_answer_key() -> None:
    df = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    copies = [ln.split()[1:-1] for ln in df.splitlines() if ln.strip().upper().startswith("COPY")]
    srcs = [x for c in copies for x in c]
    assert srcs and not any(x in (".", "./", "data", "data/", "*") or "sealed" in x or x.startswith("data/raw") for x in srcs), srcs
    assert all(not x.startswith("--from") for x in srcs)
    assert "AEGIS_EDITOR_PASSCODE" not in df and "AEGIS_SESSION_SECRET" not in df
    ign = [ln.strip() for ln in (PROJECT_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()]
    assert "data/sealed/" in ign or "data/sealed" in ign
    assert not any(ln.startswith("!") and "sealed" in ln for ln in ign)
    assert "data/raw/" in ign and ".git/" in ign
    rd = (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
    # secrets are typed in the Render dashboard (V2: no passcode any more; DATABASE_URL and the model key)
    for key in ("AEGIS_EDITOR_PASSCODE", "DATABASE_URL", "AEGIS_MODEL_API_KEY"):
        if f"key: {key}" in rd:
            block = rd.rsplit(f"key: {key}", 1)[1].split("- key:", 1)[0]
            assert "sync: false" in block and "value:" not in block, key


def test_D064_deploy_settings_hold_no_secret_values() -> None:
    import yaml

    s = yaml.safe_load((PROJECT_ROOT / "config" / "deploy_settings_v1.0.yaml").read_text(encoding="utf-8"))["deploy_settings"]
    assert s["editor_passcode_env"] == "AEGIS_EDITOR_PASSCODE" and s["session_secret_env"] == "AEGIS_SESSION_SECRET"
    assert not any(k in s for k in ("passcode", "editor_passcode", "session_secret", "secret"))
    assert s["forbidden_folders"] == ["data/sealed"] and s["settings_changes_enabled_online"] is False
    assert s["cookie_secure"] is True and s["writes_require_passcode"] is True
    assert set(s["read_only_posts"]) == {"/api/unlock", "/api/lock", "/api/runs/*/verify",
                                         "/api/identity", "/api/identity/sign-out"}  # D-065
