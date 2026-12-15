"""Probe of the online public mode (D-063/D-064), run by tests/test_public_mode.py in a SUBPROCESS whose
current folder and PYTHONPATH are a scratch ``git archive HEAD`` copy WITHOUT data/sealed (so the app's
PROJECT_ROOT is that copy). Not collected by pytest (no ``test_`` prefix). Owner: qa-tester.

    python public_mode_probe.py <mode: public|local> <out.json>

Env (set by the test): AEGIS_PUBLIC_MODE, AEGIS_EDITOR_PASSCODE, AEGIS_SESSION_SECRET, QA_SENTINEL.
Writes a JSON report; the test asserts on it. Every response (status, headers, body) is scanned for the
passcode, the session secret and the sentinel planted in files outside the run folders.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

MODE, OUT = sys.argv[1], Path(sys.argv[2])
ROOT = Path.cwd()
PASS = os.environ.get("AEGIS_EDITOR_PASSCODE", "")
SECRET = os.environ.get("AEGIS_SESSION_SECRET", "")
SENTINEL = os.environ["QA_SENTINEL"]
TEST_ID = "RUN-20261214-152922-test-592b"
REF_ID = "RUN-20261214-152919-reference-539c"
HOST = "https://qa-demo.trycloudflare.com" if MODE == "public" else "http://localhost:8501"

from fastapi.testclient import TestClient  # noqa: E402

import api.main as m  # noqa: E402
from api import public_mode as pm  # noqa: E402
import aegis.config  # noqa: E402

# safety: the app under test must be the scratch copy, never the real project (answer key, real runs)
assert Path(m.__file__).resolve().is_relative_to(ROOT.resolve()), m.__file__
assert aegis.config.PROJECT_ROOT.resolve() == ROOT.resolve(), aegis.config.PROJECT_ROOT

report: dict = {"mode": MODE, "leaks": [], "sentinel_hits": [], "responses": 0}


def scan(r, what: str) -> None:
    report["responses"] += 1
    blob = r.content + "\n".join(f"{k}: {v}" for k, v in r.headers.items()).encode()
    for name, val in (("passcode", PASS), ("session secret", SECRET)):
        if val and val.encode() in blob:
            report["leaks"].append(f"{name} in {what}")
    if SENTINEL.encode() in blob:
        report["sentinel_hits"].append(what)


def call(c, method: str, url: str, **kw):
    r = c.request(method, url, **kw)
    scan(r, f"{method} {url} -> {r.status_code}")
    return r


def snapshot() -> dict:
    out = {}
    for p in sorted(ROOT.rglob("*")):
        rel = p.relative_to(ROOT).as_posix()
        if p.is_file() and "__pycache__" not in rel and not rel.endswith(".pyc"):
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def fresh() -> TestClient:
    cl = TestClient(m.app, base_url=HOST, raise_server_exceptions=False)
    cl.post("/api/identity", json={"email": "qa.public@example.com"})  # D-065 sign-in (no passcode needed)
    return cl


c = fresh()
alerts = c.get(f"/api/runs/{TEST_ID}/alerts").json()["alerts"]
AID = alerts[1]["alert_id"]
sessions = c.get("/api/reviewer-time/sessions").json()
SID = sessions[0]["session_id"] if sessions else "RT-none"
FILL = {"run_id": TEST_ID, "alert_id": AID, "alert_id:path": AID, "session_id": SID, "job_id": "JOB-none",
        "version": "1", "path:path": "report.html", "key": "reference", "rest:path": "qa-nothing-here"}


def fill(path: str) -> str:
    return re.sub(r"\{([^}]+)\}", lambda g: FILL.get(g.group(1), "qa"), path)


routes = [(sorted(getattr(r, "methods", None) or []), r.path) for r in m.app.routes if hasattr(r, "path")]
report["routes"] = [[ms, p] for ms, p in routes]
WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
write_routes = [(meth, p) for ms, p in routes for meth in ms if meth in WRITE_METHODS]
get_routes = [p for ms, p in routes if "GET" in ms and p not in ("/{full_path:path}",)]

# ------------------------------------------------------------------ 1. GETs never write (anonymous)
before = snapshot()
get_status = {}
for p in get_routes:
    for run in (TEST_ID, REF_ID):
        FILL["run_id"] = run
        url = fill(p)
        get_status[url] = call(c, "GET", url).status_code
FILL["run_id"] = TEST_ID
for extra in ("/", "/alerts", "/decide", "/practice", "/settings", f"/api/runs/{REF_ID}/evidence/1/download?complete=true",
              f"/api/runs/{TEST_ID}/evidence/2/download", f"/api/runs/{TEST_ID}/alerts.csv?country=IT"):
    get_status[extra] = call(c, "GET", extra).status_code
for f in sorted((ROOT / "runs" / TEST_ID).rglob("*"))[:80]:  # every kind of run file, served by the API
    if f.is_file():
        rel = f.relative_to(ROOT / "runs" / TEST_ID).as_posix()
        get_status[rel] = call(c, "GET", f"/api/runs/{TEST_ID}/files/{rel}").status_code
report["get_status"] = get_status
after = snapshot()
report["get_wrote"] = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))

# ------------------------------------------------------------------ 2. files outside run folders
TRAV = [
    "/api/runs/{R}/files/..%2f..%2fqa_sentinel.txt", "/api/runs/{R}/files/..%2F..%2F..%2Fqa_sentinel.txt",
    "/api/runs/{R}/files/%2e%2e/%2e%2e/qa_sentinel.txt", "/api/runs/{R}/files/..%5c..%5cqa_sentinel.txt",
    "/api/runs/{R}/files/" + str(ROOT / "qa_sentinel.txt").replace("\\", "/"),
    "/api/runs/{R}/files/..%2f..%2fconfig%2fqa_sentinel.yaml", "/api/runs/{R}/files/..%2f..%2fdata%2fraw%2fqa_sentinel.csv",
    "/api/runs/{R}/files/..%2fRUN-qa-other%2f..%2f..%2fqa_sentinel.txt",
    "/api/runs/..%2f..%2fqa_sentinel.txt/files/x", "/api/runs/RUN-..%2f..%2f/files/qa_sentinel.txt",
    "/api/runs/{R}/evidence/..%2f..%2f/download", "/api/runs/{R}/evidence/1%2f..%2f..%2f/download",
    "/api/datasets/..%2fqa_sentinel/file.csv", "/api/datasets/..%2f..%2fqa_sentinel.txt/file.csv",
    "/api/datasets/raw/file.csv", "/api/datasets/sealed/file.csv", "/api/datasets/test/file.csv",
    "/api/reviewer-time/sessions/..%2f..%2fqa_sentinel/results.md", "/api/reviewer-time/sessions/..%2f..%2fqa_sentinel",
    "/..%2fqa_sentinel.txt", "/%2e%2e/qa_sentinel.txt", "/%2e%2e/%2e%2e/qa_sentinel.txt", "/assets/..%2f..%2f..%2fqa_sentinel.txt",
    "/..%5c..%5cqa_sentinel.txt", "/" + str(ROOT / "qa_sentinel.txt").replace("\\", "/"),
    "/..%2f..%2fconfig%2fqa_sentinel.yaml", "/..%2f..%2fapi%2fmain.py", "/web/dist/..%2f..%2fqa_sentinel.txt",
]
trav = {}
for t in TRAV:
    url = t.replace("{R}", TEST_ID)
    r = call(c, "GET", url)
    trav[url] = r.status_code
report["traversal"] = trav

if MODE == "local":
    r = call(c, "GET", "/api/session")
    report["local_session"] = r.json()
    report["local_headers"] = {k: r.headers.get(k) for k in ("content-security-policy", "x-frame-options")}
    report["local_post_no_cookie"] = call(c, "POST", f"/api/runs/{TEST_ID}/reviews", json={"role": "reviewer"}).status_code
    report["local_unlock"] = call(c, "POST", "/api/unlock", json={"passcode": "x"}).json()
    report["local_host_cloudflare"] = call(c, "GET", "/api/health", headers={"host": "x.trycloudflare.com"}).status_code
    report["local_host_localhost"] = call(c, "GET", "/api/health", headers={"host": "localhost:8501"}).status_code
    OUT.write_text(json.dumps(report, indent=1), encoding="utf-8")
    raise SystemExit(0)

# ------------------------------------------------------------------ 3. hosts
hosts = {}
for h in ("abc.trycloudflare.com", "aegis-demo.onrender.com", "localhost:8000", "127.0.0.1:8000", "localhost",
          "evil.com", "trycloudflare.com.evil.com", "x.trycloudflare.com.evil.io", "onrender.com.evil.com",
          "evil.com#.trycloudflare.com", "", "LOCALHOST.evil.com"):
    r = call(c, "GET", "/api/health", headers={"host": h})
    hosts[h] = [r.status_code, r.json().get("detail") if r.status_code != 200 else None]
report["hosts"] = hosts

# ------------------------------------------------------------------ 4. security headers
want = pm.load_settings()["security_headers"]
asset = next((p.name for p in (ROOT / "web" / "dist" / "assets").glob("*.js")), "x.js")
hdr = {}
for url, kw in (("/api/health", {}), ("/", {}), ("/alerts", {}), (f"/assets/{asset}", {}), ("/api/nothing", {}),
                (f"/api/runs/{TEST_ID}/files/report.html", {}), ("/api/runs/{TEST_ID}/alerts.csv".replace("{TEST_ID}", TEST_ID), {}),
                ("/api/health", {"headers": {"host": "evil.com"}})):
    r = call(c, "GET", url, **kw)
    hdr[f"GET {url} {kw.get('headers', '')}"] = {k: r.headers.get(k) for k in want}
r = call(c, "POST", f"/api/runs/{TEST_ID}/reviews", json={"role": "reviewer"})
hdr["POST reviews (refused)"] = {k: r.headers.get(k) for k in want}
report["security_headers_wanted"] = want
report["security_headers"] = hdr

# ------------------------------------------------------------------ 5. every write without cookie
nocookie = {}
for meth, p in write_routes:
    url = fill(p)
    r = call(c, meth, url, json={})
    nocookie[f"{meth} {p}"] = [r.status_code, (r.json() or {}).get("detail") if r.headers.get("content-type", "").startswith("application/json") else None]
for extra in ("/api/changes/", "/api/runs/" + TEST_ID + "/reviews/", "/api//changes", "/api/runs/" + TEST_ID + "/verify/../reviews",
              "/api/runs/" + TEST_ID + "/reviews%2F..%2Fverify", "/api/runs/" + TEST_ID + "/reviews/x/verify",
              "/api/runs/" + TEST_ID + "%2Freviews%2Fverify", "/API/runs/" + TEST_ID + "/reviews"):
    r = call(c, "POST", extra, json={})
    nocookie[f"POST {extra} (variant)"] = [r.status_code, r.json().get("detail") if "json" in r.headers.get("content-type", "") else None]
    if r.status_code in (200, 201, 202):
        report.setdefault("variant_bypass", []).append(extra)
report["write_no_cookie"] = nocookie
report["session_locked"] = call(c, "GET", "/api/session").json()

# ------------------------------------------------------------------ 6. unlock, cookie flags
r = call(c, "POST", "/api/unlock", json={"passcode": ""}, headers={"CF-Connecting-IP": "10.9.9.1"})
report["unlock_empty"] = r.status_code
r = call(c, "POST", "/api/unlock", json={"passcode": PASS + "x"}, headers={"CF-Connecting-IP": "10.9.9.2"})
report["unlock_wrong"] = [r.status_code, r.json()]
pm._failures.clear()
r = call(c, "POST", "/api/unlock", json={"passcode": PASS}, headers={"CF-Connecting-IP": "10.9.9.3"})
report["unlock_right"] = [r.status_code, r.json()]
report["set_cookie"] = r.headers.get("set-cookie")
cookie_name = pm.load_settings().get("cookie_name") or "aegis_editor"
good = r.cookies.get(cookie_name) or c.cookies.get(cookie_name)
report["cookie_value_shape"] = bool(good and re.fullmatch(r"\d+\.[A-Za-z0-9_-]+", good))
report["session_unlocked"] = call(c, "GET", "/api/session").json()

# ------------------------------------------------------------------ 7. every write with the cookie
withcookie = {}
c.post("/api/identity", json={"email": "qa.public@example.com"})  # D-065: the no-cookie pass above signed out
for meth, p in write_routes:
    url = fill(p)
    if p in ("/api/lock", "/api/identity/sign-out"):
        continue
    r = call(c, meth, url, json={})
    withcookie[f"{meth} {p}"] = [r.status_code, r.json().get("detail") if "json" in r.headers.get("content-type", "") else None]
for extra in ("/api/changes/",):
    r = call(c, "POST", extra, json={})
    withcookie[f"POST {extra} (variant)"] = [r.status_code, r.json().get("detail")]
r = call(c, "POST", "/api/profiles/activate", json={"version": "1.0", "by": "qa", "role": "control_owner"})
withcookie["POST /api/profiles/activate (full body)"] = [r.status_code, r.json().get("detail")]
r = call(c, "POST", "/api/changes", json={"role": "control_owner", "requested_by": "qa", "param": "load.expected_rows",
                                         "new_value": 1, "reason": "qa"})
withcookie["POST /api/changes (full body)"] = [r.status_code, r.json().get("detail")]
r = call(c, "POST", f"/api/runs/{TEST_ID}/evaluate", json={"by": "qa-public"})
withcookie["POST evaluate (official test run)"] = [r.status_code, r.json().get("detail")]
# a real write works once unlocked: a decision on a scratch copy of the official reference run
r = call(c, "POST", f"/api/runs/{REF_ID}/reviews", json={"alert_id": c.get(f"/api/runs/{REF_ID}/alerts").json()["alerts"][0]["alert_id"],
                                                        "status": "Expected movement", "reviewer_id": "qa-public",
                                                        "reason": "QA public mode", "why_valid": "QA", "role": "reviewer"})
withcookie["POST reviews (complete decision)"] = [r.status_code, None]
report["write_with_cookie"] = withcookie

# ------------------------------------------------------------------ 8. tampered / expired / foreign cookies
s = pm.load_settings()
exp, sig = good.split(".", 1)
flip = sig[:-1] + ("A" if sig[-1] != "A" else "B")
expired, _ = pm.make_cookie(s, now=time.time() - 9 * 3600)
orig_secret = os.environ.get(s["session_secret_env"])
os.environ[s["session_secret_env"]] = "another-secret-entirely"
foreign, _ = pm.make_cookie(s)
os.environ[s["session_secret_env"]] = orig_secret or ""
bad_cookies = {"tampered signature": f"{exp}.{flip}", "later expiry, same signature": f"{int(exp) + 3600}.{sig}",
               "expired (right secret)": expired, "other secret": foreign, "empty": "", "no dot": "abc",
               "expiry only": f"{exp}.", "signature only": f".{sig}", "huge expiry": f"99999999999.{sig}",
               "negative": f"-1.{sig}"}
tam = {}
for label, val in bad_cookies.items():
    cc = fresh()
    cc.cookies.set(cookie_name, val, domain="qa-demo.trycloudflare.com")
    r = call(cc, "POST", f"/api/runs/{TEST_ID}/reviews", json={"role": "reviewer"})
    tam[label] = r.status_code
cc = fresh()
cc.cookies.set(cookie_name, good, domain="qa-demo.trycloudflare.com")
tam["good cookie (control)"] = call(cc, "POST", f"/api/runs/{TEST_ID}/reviews", json={"role": "reviewer"}).status_code
report["cookies"] = tam

# lock: cookie deleted
r = call(c, "POST", "/api/lock")
report["lock"] = [r.status_code, r.json(), r.headers.get("set-cookie")]
report["after_lock"] = call(c, "POST", f"/api/runs/{TEST_ID}/reviews", json={"role": "reviewer"}).status_code

# ------------------------------------------------------------------ 9. brute-force brake
pm._failures.clear()
bf = fresh()
seq = [call(bf, "POST", "/api/unlock", json={"passcode": f"wrong{i}"}, headers={"CF-Connecting-IP": "10.1.1.1"})
       for i in range(6)]
report["brake_client"] = [r.status_code for r in seq]
report["brake_retry_after"] = seq[4].headers.get("retry-after")
report["brake_message"] = seq[4].json().get("detail")
report["brake_right_while_blocked"] = call(bf, "POST", "/api/unlock", json={"passcode": PASS},
                                           headers={"CF-Connecting-IP": "10.1.1.1"}).status_code
report["brake_other_client_ok"] = call(fresh(), "POST", "/api/unlock", json={"passcode": PASS},
                                       headers={"CF-Connecting-IP": "10.1.1.2"}).status_code
report["brake_xff_counted"] = [call(fresh(), "POST", "/api/unlock", json={"passcode": "w"},
                                    headers={"X-Forwarded-For": "10.2.2.2, 1.1.1.1"}).status_code for _ in range(5)]
pm._failures.clear()
glob = [call(fresh(), "POST", "/api/unlock", json={"passcode": "w"}, headers={"CF-Connecting-IP": f"10.3.0.{i}"}).status_code
        for i in range(20)]
report["brake_global_20_forged"] = glob
report["brake_global_new_client_right"] = call(fresh(), "POST", "/api/unlock", json={"passcode": PASS},
                                               headers={"CF-Connecting-IP": "10.4.4.4"}).status_code
pm._failures.clear()

# ------------------------------------------------------------------ 10. no passcode set on the server
env = s["editor_passcode_env"]
os.environ.pop(env)
report["unlock_no_passcode_set"] = [call(fresh(), "POST", "/api/unlock", json={"passcode": "anything"},
                                         headers={"CF-Connecting-IP": "10.5.5.5"}).status_code]
report["writes_no_passcode_set"] = call(fresh(), "POST", f"/api/runs/{TEST_ID}/reviews", json={"role": "reviewer"}).status_code
os.environ[env] = PASS

# ------------------------------------------------------------------ 11. answer-key folder appears at runtime
sealed = ROOT / "data" / "sealed"
sealed.mkdir()
try:
    r = call(fresh(), "GET", "/api/health")
    report["runtime_forbidden_folder"] = [r.status_code, r.json().get("detail")]
finally:
    sealed.rmdir()
report["after_forbidden_removed"] = call(fresh(), "GET", "/api/health").status_code

OUT.write_text(json.dumps(report, indent=1), encoding="utf-8")
