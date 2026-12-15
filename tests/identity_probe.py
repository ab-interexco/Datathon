"""Identity (D-065/D-069) security probe, run by tests/test_identity_security.py in a SUBPROCESS inside a
scratch ``git archive HEAD`` copy WITHOUT data/sealed. Not collected by pytest. Owner: qa-tester.

    python identity_probe.py <public|local> <out.json>

Victims with unusual but accepted addresses record decisions and close a review; an observer then
downloads everything (JSON, CSV, run files, evidence ZIPs, byte ranges). In public mode no answer to the
observer may contain a victim's address (the marker "victim" is only in the victims' local parts).
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import sys
import time
import zipfile
from pathlib import Path

MODE, OUT = sys.argv[1], Path(sys.argv[2])
ROOT = Path.cwd()
PASS = os.environ.get("AEGIS_EDITOR_PASSCODE", "")
REF_ID = "RUN-20261214-152919-reference-539c"
PUBLIC = MODE == "public"
HOST = "https://qa-demo.trycloudflare.com" if PUBLIC else "http://localhost:8501"
VICTIMS = {"plain": "anna.victim@interexco.fr", "apostrophe": "o'brien.victim@interexco.fr",
           "umlaut": "zoë.victim@interexco.fr", "idn": "victim.idn@société.fr", "underscore": "victim.us@inter_exco.fr",
           "ampersand": "a&b.victim@interexco.fr", "xss": "<img/src=x/onerror=alert(1)>victim@x.io",
           "quote": 'q"victim@x.io', "plus": "victim+tag@interexco.fr", "upper": "Victim.Upper@InterExco.FR"}

from fastapi.testclient import TestClient  # noqa: E402

import aegis.config  # noqa: E402
import api.main as m  # noqa: E402
from api import identity as idn  # noqa: E402
from api import public_mode as pm  # noqa: E402

assert Path(m.__file__).resolve().is_relative_to(ROOT.resolve()), m.__file__
assert aegis.config.PROJECT_ROOT.resolve() == ROOT.resolve()

rep: dict = {"mode": MODE}
ip = iter(range(1, 10_000))


def client(email: str | None, unlock: bool) -> TestClient:
    c = TestClient(m.app, base_url=HOST, raise_server_exceptions=False)
    h = {"CF-Connecting-IP": f"10.50.{next(ip) // 250}.{next(ip) % 250}"}
    if unlock and PUBLIC:
        assert c.post("/api/unlock", json={"passcode": PASS}, headers=h).status_code == 200
    if email is not None:
        r = c.post("/api/identity", json={"email": email}, headers=h)
        c.qa_signin = (r.status_code, r.json())  # type: ignore[attr-defined]
    return c


# ------------------------------------------------------------------ 1. victims sign in and record
alerts = [a["alert_id"] for a in client(None, False).get(f"/api/runs/{REF_ID}/alerts").json()["alerts"]]
signin = {}
for i, (k, email) in enumerate(VICTIMS.items()):
    c = client(email, True)
    signin[k] = list(c.qa_signin)  # type: ignore[attr-defined]
    if c.qa_signin[0] == 200:  # type: ignore[attr-defined]
        r = c.post(f"/api/runs/{REF_ID}/reviews", json={"alert_id": alerts[i], "status": "Expected movement",
                                                         "reason": f"QA identity {k}", "why_valid": "QA", "role": "reviewer",
                                                         "reviewer_id": "spoofed-name"})
        signin[k].append(r.status_code)
rep["signin"] = signin
pc = client(VICTIMS["plain"], True)
rep["close"] = pc.post(f"/api/runs/{REF_ID}/close-review", json={"role": "reviewer", "closed_by": "spoofed"}).status_code
stored = [json.loads(x) for x in (ROOT / "runs" / REF_ID / "reviews.jsonl").read_text(encoding="utf-8").splitlines()]
rep["stored_reviewers"] = [x["reviewer_id"] for x in stored]
report_html = sorted((ROOT / "runs" / REF_ID).rglob("*.html"))
rep["report_files"] = [p.relative_to(ROOT / "runs" / REF_ID).as_posix() for p in report_html]
rep["raw_img_tag_in_html"] = [p.name for p in report_html if "<img/src=x/onerror" in p.read_text(encoding="utf-8", errors="replace")]
rep["escaped_img_tag_in_html"] = [p.name for p in report_html if "&lt;img/src=x/onerror" in p.read_text(encoding="utf-8", errors="replace")]

# ------------------------------------------------------------------ 2. observer downloads everything
obs = client("observer@example.com", False)
leaks: list[str] = []
seen = 0


def look(what: str, data: bytes, ctype: str = "") -> None:
    global seen
    seen += 1
    blobs = [data]
    if data[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                blobs = [z.read(n) for n in z.namelist()] + [" ".join(z.namelist()).encode()]
        except zipfile.BadZipFile:
            pass
    # parts of the local part before a character the masking pattern does not know (partial masking)
    prefixes = ["zoë".encode(), "zo\\u00eb".encode(), b"o'b", b"o&#x27;b", b"o&#39;b", b"a&b", b"a&amp;b", b'q\\"v', b"q&quot;v"]
    for b in blobs:
        low = b.lower()
        hit = next((x for x in [b"victim"] + prefixes if x.lower() in low), None)
        if hit is not None:
            i = low.find(hit.lower())
            leaks.append(f"{what}: [{hit.decode(errors='replace')}] ...{b[max(0, i - 30):i + 40]!r}")
            break


urls = ["/api/runs", f"/api/runs/{REF_ID}", f"/api/runs/{REF_ID}/reviews", f"/api/runs/{REF_ID}/feedback.csv",
        f"/api/runs/{REF_ID}/alerts.csv", f"/api/runs/{REF_ID}/alerts", f"/api/runs/{REF_ID}/evidence", "/api/jobs",
        "/api/session", "/api/identity", f"/api/runs/{REF_ID}/evidence/1/download", f"/api/runs/{REF_ID}/evidence/2/download",
        f"/api/runs/{REF_ID}/evidence/2/download?complete=true", f"/api/runs/{REF_ID}/evidence/2/download?include_manifest_files=true"]
urls += [f"/api/runs/{REF_ID}/alerts/{a}/reviews" for a in alerts[:len(VICTIMS)]]
urls += [f"/api/runs/{REF_ID}/alerts/{a}" for a in alerts[:len(VICTIMS)]]
for p in sorted((ROOT / "runs" / REF_ID).rglob("*")):
    if p.is_file():
        urls.append(f"/api/runs/{REF_ID}/files/" + p.relative_to(ROOT / "runs" / REF_ID).as_posix())
status = {}
for u in urls:
    r = obs.get(u)
    status[u] = r.status_code
    look(f"GET {u}", r.content, r.headers.get("content-type", ""))
# byte ranges cut before the '@' (the masking regex needs the whole address)
rf = ROOT / "runs" / REF_ID / "reviews.jsonl"
raw = rf.read_bytes()
ranges = {}
for mt in re.finditer(rb"victim", raw, re.I):
    start, end = max(0, mt.start() - 3), mt.end() + 1
    r = obs.get(f"/api/runs/{REF_ID}/files/reviews.jsonl", headers={"Range": f"bytes={start}-{end}"})
    ranges[f"{start}-{end}"] = r.status_code
    look(f"RANGE bytes={start}-{end} -> {r.status_code}", r.content)
rep["ranges"] = ranges
rep["observer_status"] = {u: s for u, s in status.items() if s != 200}
rep["observer_responses"] = seen
rep["leaks"] = leaks

# own address in full for the victim
own = client(VICTIMS["plain"], False).get(f"/api/runs/{REF_ID}/reviews").text
rep["own_in_full"] = VICTIMS["plain"] in own
rep["others_masked_for_victim"] = "o***" in own or "'b***" in own or "v***" in own

# ------------------------------------------------------------------ 3. identity cookie tampering
s = idn.load_settings()
good = obs.cookies.get(s["cookie_name"])
enc, exp, sig = good.split(".")
other_b64 = base64.urlsafe_b64encode(b"anna.victim@interexco.fr").decode().rstrip("=")
expired, _ = idn.make_cookie("observer@example.com", s, now=time.time() - 13 * 3600)
ps = pm.load_settings()
env = ps["session_secret_env"]
old = os.environ.get(env)
os.environ[env] = "another-secret"
foreign, _ = idn.make_cookie("observer@example.com", s)
os.environ[env] = old if old is not None else ""
if old is None:
    os.environ.pop(env)
editing, _ = pm.make_cookie(ps)
variants = {"other email, same signature": f"{other_b64}.{exp}.{sig}", "later expiry": f"{enc}.{int(exp) + 99}.{sig}",
            "changed signature": f"{enc}.{exp}.{sig[:-1]}{'A' if sig[-1] != 'A' else 'B'}", "expired": expired,
            "other secret": foreign, "editing cookie in identity slot": editing, "empty": "", "two parts": f"{enc}.{exp}",
            "four parts": f"{enc}.{exp}.{sig}.x", "bad base64": f"@@@.{exp}.{sig}"}
tam = {}
for label, v in variants.items():
    c = client(None, True)
    c.cookies.set(s["cookie_name"], v)
    who = c.get("/api/identity").json()
    w = c.post(f"/api/runs/{REF_ID}/reviews", json={"role": "reviewer"})
    tam[label] = [who["signed_in"], w.status_code, w.json().get("detail")]
c = client(None, True)
c.cookies.set(s["cookie_name"], good)
tam["good (control)"] = [c.get("/api/identity").json()["signed_in"], c.post(f"/api/runs/{REF_ID}/reviews", json={"role": "reviewer"}).status_code, None]
if PUBLIC:  # the identity cookie is not an editing cookie
    c = client(None, False)
    c.cookies.set(ps["cookie_name"], good)
    tam["identity cookie in editing slot"] = [None, c.post(f"/api/runs/{REF_ID}/reviews", json={"role": "reviewer"}).status_code, None]
rep["cookies"] = tam
r = obs.post("/api/identity/sign-out")
rep["sign_out"] = [r.status_code, r.json(), r.headers.get("set-cookie")]
rep["after_sign_out"] = obs.get("/api/identity").json()

# ------------------------------------------------------------------ 4. brake on /api/identity (public)
if PUBLIC:
    pm._failures.clear()
    b = TestClient(m.app, base_url=HOST, raise_server_exceptions=False)
    seq = [b.post("/api/identity", json={"email": f"not-an-email-{i}"}, headers={"CF-Connecting-IP": "10.9.0.1"}).status_code
           for i in range(6)]
    rep["brake_client"] = seq
    rep["brake_valid_while_blocked"] = b.post("/api/identity", json={"email": "ok@example.com"},
                                              headers={"CF-Connecting-IP": "10.9.0.1"}).status_code
    rep["brake_other_client"] = b.post("/api/identity", json={"email": "ok@example.com"},
                                       headers={"CF-Connecting-IP": "10.9.0.2"}).status_code
    rep["brake_unlock_separate"] = b.post("/api/unlock", json={"passcode": PASS},
                                          headers={"CF-Connecting-IP": "10.9.0.1"}).status_code
    pm._failures.clear()
    rep["brake_global"] = [b.post("/api/identity", json={"email": "bad"}, headers={"CF-Connecting-IP": f"10.8.0.{i}"}).status_code
                           for i in range(20)]
    rep["brake_global_new_client"] = b.post("/api/identity", json={"email": "ok@example.com"},
                                            headers={"CF-Connecting-IP": "10.7.7.7"}).status_code
    pm._failures.clear()
    # order of checks: lock before sign-in
    c = TestClient(m.app, base_url=HOST, raise_server_exceptions=False)
    rep["write_no_unlock_no_signin"] = c.post(f"/api/runs/{REF_ID}/reviews", json={}).json().get("detail")
    c.post("/api/unlock", json={"passcode": PASS}, headers={"CF-Connecting-IP": "10.6.6.6"})
    rep["write_unlock_no_signin"] = c.post(f"/api/runs/{REF_ID}/reviews", json={}).json().get("detail")
    d = client("signed.only@example.com", False)
    rep["write_signin_no_unlock"] = d.post(f"/api/runs/{REF_ID}/reviews", json={}).json().get("detail")
else:
    c = TestClient(m.app, base_url=HOST, raise_server_exceptions=False)
    rep["local_write_no_signin"] = [c.post(f"/api/runs/{REF_ID}/reviews", json={"role": "reviewer"}).status_code,
                                    c.post(f"/api/runs/{REF_ID}/reviews", json={"role": "reviewer"}).json().get("detail")]
    rep["local_set_cookie"] = c.post("/api/identity", json={"email": "x.local@example.com"}).headers.get("set-cookie")

OUT.write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
