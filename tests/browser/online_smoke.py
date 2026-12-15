"""Browser + raw-HTTP smoke of the online public mode (D-063/D-064). OPTIONAL, owner: qa-tester.

    .venv\\Scripts\\python tests\\browser\\online_smoke.py [--ref <commit>] [--shots <folder>]

Starts ``python -m api`` exactly as the online instance does (AEGIS_PUBLIC_MODE=1, a QA test passcode,
PORT = a free port, never 8000/8501/8502) from a scratch ``git archive`` copy WITHOUT data/sealed,
then with installed Microsoft Edge (headless, http://localhost:<port>):
- every page loads under the Content-Security-Policy: no 'securitypolicyviolation' event, no console error;
- online banner, "Unlock editing" button, locked write buttons open the dialog;
- wrong passcode -> the API message in the dialog; right passcode -> "Editing unlocked", cookie flags
  HttpOnly / Secure / SameSite=Strict; a decision can then be saved; settings note "only on the team PC";
- raw HTTP (http.client, no URL clean-up): literal ../ paths, encoded paths and Host variants never serve
  a file outside the run folders / reference CSV; security headers on every answer.
The server is stopped by its PID; the real project folders are checked unchanged.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from b1_smoke import ROUTES, free_port, playwright_and_edge_available  # noqa: E402
from b6_smoke import PROJECT_ROOT, REAL_FOLDERS, archive_head, real_changes, snapshot  # noqa: E402

PASSCODE = "qa-Online-" + secrets.token_hex(6)
SENTINEL = "QA-SENTINEL-" + secrets.token_hex(6)
TEST_ID = "RUN-20261214-152922-test-592b"
REF_ID = "RUN-20261214-152919-reference-539c"
EMAIL = "qa.online@example.com"
MASKED = "q***@example.com"
BANNER = "Online demo – changes are temporary. Anyone can look; editing needs the team passcode."


def raw(port: int, method: str, path: str, host: str | None = None, body: bytes | None = None,
        headers: dict | None = None) -> tuple[int, dict, bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    conn.putheader("Host", host if host is not None else f"localhost:{port}")
    for k, v in (headers or {}).items():
        conn.putheader(k, v)
    if body is not None:
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(len(body)))
    conn.endheaders(body)
    r = conn.getresponse()
    data = r.read()
    out = (r.status, {k.lower(): v for k, v in r.getheaders()}, data)
    conn.close()
    return out


def http_checks(port: int, root: Path) -> list[str]:
    problems: list[str] = []
    want = {"x-content-type-options": "nosniff", "referrer-policy": "no-referrer", "x-frame-options": "DENY"}
    asset = next((root / "web" / "dist" / "assets").glob("*.js")).name
    seen: list[tuple[str, int, dict, bytes]] = []
    for path in ("/api/health", "/", "/alerts", f"/assets/{asset}", "/api/nothing", f"/api/runs/{TEST_ID}/files/report.html",
                 f"/api/runs/{TEST_ID}/alerts.csv", "/api/datasets/reference/file.csv", f"/api/runs/{REF_ID}/evidence/1/download"):
        st, h, b = raw(port, "GET", path)
        seen.append((path, st, h, b))
        for k, v in want.items():
            if h.get(k) != v:
                problems.append(f"header {k} = {h.get(k)!r} on GET {path}")
        if "frame-ancestors 'none'" not in (h.get("content-security-policy") or ""):
            problems.append(f"no CSP on GET {path}")
    trav = ["/api/runs/%s/files/../../qa_sentinel.txt", "/api/runs/%s/files/..%%2f..%%2fqa_sentinel.txt",
            "/api/runs/%s/files/..\\..\\qa_sentinel.txt", "/api/runs/%s/files/%%2e%%2e/%%2e%%2e/qa_sentinel.txt",
            "/api/runs/%s/files/../../config/qa_sentinel.yaml", "/api/runs/%s/files/../../data/raw/qa_sentinel.csv",
            "/../qa_sentinel.txt", "/../../qa_sentinel.txt", "/assets/../../../qa_sentinel.txt", "/%2e%2e/qa_sentinel.txt",
            "/..%5cqa_sentinel.txt", "/api/datasets/../qa_sentinel/file.csv", "/api/runs/../../qa_sentinel.txt",
            "//qa_sentinel.txt", "/web/dist/../../qa_sentinel.txt", "/..%2f..%2fapi%2fmain.py"]
    for t in trav:
        path = t % TEST_ID if "%s" in t else t.replace("%%", "%")
        st, h, b = raw(port, "GET", path)
        seen.append((path, st, h, b))
        if SENTINEL.encode() in b or b"public_mode" in b and b"def " in b:
            problems.append(f"FILE LEAK: GET {path} -> {st}")
    for host, ok in (("x.trycloudflare.com", True), ("aegis-demo.onrender.com", True), ("evil.com", False),
                     (f"localhost:{port}", True), ("", False)):
        st, h, b = raw(port, "GET", "/api/health", host=host)
        if (st == 200) != ok:
            problems.append(f"Host {host!r} -> {st}")
        if "content-security-policy" not in h:
            problems.append(f"no CSP on the Host {host!r} answer")
    for path in ("/api/runs", f"/api/runs/{TEST_ID}/reviews", "/api/imports", f"/api/runs/{TEST_ID}/replay"):
        st, h, b = raw(port, "POST", path, body=b"{}")
        seen.append((path, st, h, b))
        if st != 401:
            problems.append(f"POST {path} without cookie -> {st}")
    st, h, b = raw(port, "POST", "/api/changes", body=b"{}")
    if st != 403:
        problems.append(f"POST /api/changes -> {st}")
    # forged client addresses: the per-client brake can be avoided, the global one cannot
    codes = [raw(port, "POST", "/api/unlock", body=json.dumps({"passcode": f"w{i}"}).encode(),
                 headers={"CF-Connecting-IP": f"10.7.0.{i}"})[0] for i in range(21)]
    if codes[-1] != 429:
        problems.append(f"global brake not reached after 21 forged addresses: {codes}")
    for path, st, h, b in seen:
        if PASSCODE.encode() in b or PASSCODE in json.dumps(h):
            problems.append(f"passcode in the answer to {path}")
    return problems


def walk(base: str, shots: Path | None, wait_brake: int) -> list[str]:
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    console: list[str] = []
    failed: list[str] = []

    def check(cond, msg):
        if not cond:
            problems.append(msg)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        ctx.add_init_script("""window.__csp = [];
            document.addEventListener('securitypolicyviolation',
              e => window.__csp.push(e.violatedDirective + ' ' + (e.blockedURI || '') + ' ' + (e.sourceFile || '')));""")
        page = ctx.new_page()
        page.on("console", lambda m: console.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: console.append(f"pageerror: {e}"))
        page.on("response", lambda r: failed.append(f"{r.url} -> {r.status}") if r.status >= 400 else None)

        def csp_events(where: str):
            ev = page.evaluate("window.__csp || []")
            check(not ev, f"CSP violation on {where}: {ev[:3]}")

        time.sleep(wait_brake)  # the global brake from the raw checks must be over before unlocking
        aid = None
        # ---- D-065 sign-in gate: nothing is shown before sign-in; the sign-in page returns to the page asked for
        page.goto(base + "/alerts", wait_until="networkidle")
        check("/sign-in" in page.url and "next=%2Falerts" in page.url, f"sign-in gate: not sent to sign-in ({page.url})")
        csp_events("/sign-in")
        page.locator("#signin-email").fill(EMAIL.upper() + "  ")  # trimmed + lower case by the server
        page.locator("main button[type='submit']").click()
        page.wait_for_url(lambda u: u.rstrip("/").endswith("/alerts"), timeout=15000)
        ic = [c for c in ctx.cookies() if c["name"] == "aegis_identity"]
        check(len(ic) == 1 and ic[0]["httpOnly"] and ic[0]["secure"] and ic[0]["sameSite"] == "Strict",
              f"identity cookie flags online {ic}")
        check(EMAIL in page.locator("header").first.inner_text(), "top bar: own email not shown in full")
        for route in list(ROUTES) + ["/alerts", "/decide"]:
            page.goto(base + route, wait_until="networkidle")
            time.sleep(0.5)
            csp_events(route)
            if route == "/":
                main = page.locator("body").inner_text()
                check(BANNER in main, "banner text missing")
                check(page.get_by_role("button", name="Unlock editing").count() == 1, "'Unlock editing' button missing")
        page.goto(base + "/settings", wait_until="networkidle")
        page.locator("#role-select").select_option("control_owner")
        time.sleep(0.5)
        check("Settings can only be changed on the team PC" in page.locator("main").inner_text(), "settings: online note missing")
        page.locator("#role-select").select_option("reviewer")
        if shots:
            page.screenshot(path=str(shots / "online_settings.png"), full_page=True)

        # locked write -> dialog -> wrong -> right
        from urllib.request import urlopen
        alerts = json.loads(urlopen(base + f"/api/runs/{REF_ID}/alerts").read())["alerts"]
        aid = alerts[0]["alert_id"]
        page.evaluate(f"localStorage.setItem('aegis.selectedRun', '{REF_ID}')")
        page.goto(base + "/decide/" + aid.replace("/", "%2F"), wait_until="networkidle")
        save = page.get_by_role("button", name="Save my decision")
        save.wait_for(state="visible", timeout=15000)
        page.locator("[role='radiogroup'] label").filter(has_text="Normal movement").click()
        check(page.locator("#f-reviewer_id").count() == 0, "decide: name field still asked online (D-065)")
        page.locator("#f-reason").fill("QA online")
        page.locator("#f-why_valid").fill("QA online")
        save.click()
        dlg = page.locator("#unlock-code")
        try:
            dlg.wait_for(state="visible", timeout=10000)
        except Exception:  # noqa: BLE001
            problems.append("locked Save did not open the unlock dialog")
        if dlg.count():
            dlg.fill("definitely-wrong")
            page.get_by_role("dialog").get_by_role("button", name="Unlock editing").click()
            try:
                page.locator("#unlock-error").wait_for(state="visible", timeout=10000)
                check("This passcode is not right." in page.locator("#unlock-error").inner_text(), "wrong passcode message")
            except Exception:  # noqa: BLE001
                problems.append("no error shown for a wrong passcode")
            if shots:
                page.screenshot(path=str(shots / "online_wrong_passcode.png"))
            dlg.fill(PASSCODE)
            page.get_by_role("dialog").get_by_role("button", name="Unlock editing").click()
            try:
                page.get_by_text("Editing unlocked").first.wait_for(timeout=10000)
            except Exception:  # noqa: BLE001
                problems.append("'Editing unlocked' not shown after the right passcode")
            ck = [c for c in ctx.cookies() if c["name"] == "aegis_editor"]
            check(len(ck) == 1 and ck[0]["httpOnly"] and ck[0]["secure"] and ck[0]["sameSite"] == "Strict",
                  f"cookie flags {ck}")
            check(page.evaluate("document.cookie").find("aegis_editor") < 0, "cookie readable from JavaScript")
            if page.locator("#unlock-code").count() and page.locator("#unlock-code").is_visible():
                page.keyboard.press("Escape")
            save.click()
            try:
                page.get_by_text("Saved as version 1").wait_for(timeout=15000)
            except Exception:  # noqa: BLE001
                problems.append("decision not saved after unlocking")
            csp_events("decide after unlock")
            # masking (D-065): another signed-in visitor sees a***@domain, the author sees the full address
            other = browser.new_context(viewport={"width": 1280, "height": 900})
            other.add_init_script(f"window.localStorage.setItem('aegis.selectedRun', '{REF_ID}');")
            from signin_helper import sign_in
            sign_in(other, base, "zz.other@example.com")
            op = other.new_page()
            op.goto(base + "/decide/" + aid.replace("/", "%2F"), wait_until="networkidle")
            try:
                op.locator("section[aria-labelledby='history-title'] li").first.wait_for(timeout=15000)
            except Exception:  # noqa: BLE001
                problems.append("masking: decision history not shown to another visitor")
            ot = op.locator("main").inner_text()
            check(EMAIL not in ot and MASKED in ot, f"masking: other visitor sees {'full' if EMAIL in ot else 'no'} address")
            own = page.locator("main").inner_text()
            check(EMAIL in own, "masking: author does not see own address in full")
            if shots:
                op.screenshot(path=str(shots / "online_masked_for_other.png"), full_page=True)
            other.close()
            if shots:
                page.screenshot(path=str(shots / "online_saved.png"), full_page=True)
            # a new practice check, locked (frozen) online; Compare is refused (no answer card on the server)
            r = page.request.post(base + "/api/runs", data={"dataset": "test", "run_by": "qa-online"})
            check(r.status == 202, f"start a practice check after unlock -> {r.status}")
            rid = None
            if r.status == 202:
                job = r.json()["job_id"]
                for _ in range(360):
                    j = page.request.get(base + f"/api/jobs/{job}").json()
                    if j["status"] != "RUNNING":
                        rid = j.get("run_id") if j["status"] == "COMPLETED" else None
                        break
                    time.sleep(0.5)
            check(rid is not None, "practice check did not complete")
            if rid:
                fr = page.request.post(base + f"/api/runs/{rid}/freeze", data={"by": "qa-online"})
                check(fr.status == 200, f"freeze online -> {fr.status}")
                ev = page.request.post(base + f"/api/runs/{rid}/evaluate", data={"by": "qa-online"})
                check((ev.status, ev.json().get("detail")) ==
                      (409, "The answer card is not on this server. Compare on the team PC."), f"evaluate online -> {ev.status}")
                page.evaluate(f"localStorage.setItem('aegis.selectedRun', '{rid}')")
                page.goto(base + "/practice", wait_until="networkidle")
                main = page.locator("main")
                try:
                    page.get_by_text("The answer card is not on this server").first.wait_for(timeout=15000)
                except Exception:  # noqa: BLE001
                    problems.append("practice: 'answer card is not on this server' note missing")
                check("11 of 11" in " ".join(main.inner_text().split()), "practice: official result (11 of 11) not shown below the note")
                csp_events("practice online")
                if shots:
                    page.screenshot(path=str(shots / "online_practice.png"), full_page=True)
        browser.close()
    ok_fail = ("/api/unlock -> 401", "/reviews -> 401", "/evaluate -> 409")
    problems += [f"console: {c}" for c in console if "401" not in c and "Unauthorized" not in c]
    problems += [f"request failed: {f}" for f in failed if not f.endswith(ok_fail)]
    return problems


def run(shots: Path | None, ref: str) -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="qa_online_"))
    real_before = {f: snapshot(PROJECT_ROOT / f) for f in REAL_FOLDERS}
    root = archive_head(tmp, ref)
    assert not (root / "data" / "sealed").exists()
    for rel in ("qa_sentinel.txt", "config/qa_sentinel.yaml", "data/raw/qa_sentinel.csv"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(SENTINEL, encoding="utf-8")
    port = free_port()
    assert port not in (8000, 8501, 8502)
    env = {k: v for k, v in os.environ.items() if not k.startswith("AEGIS_")}
    env.update(AEGIS_PUBLIC_MODE="1", AEGIS_EDITOR_PASSCODE=PASSCODE, PORT=str(port), PYTHONPATH=str(root))
    log = (tmp / "server.log").open("w", encoding="utf-8")
    proc = subprocess.Popen([str(PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"), "-m", "api"], cwd=root, env=env,
                            stdout=log, stderr=subprocess.STDOUT)
    problems: list[str] = []
    try:
        for _ in range(120):
            try:
                if raw(port, "GET", "/api/health")[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(0.5)
        print(f"server: http://localhost:{port} (PID {proc.pid}), public mode, code {ref}")
        problems += http_checks(port, root)
        problems += walk(f"http://localhost:{port}", shots, wait_brake=62)
    finally:
        proc.terminate()
        try:
            proc.wait(20)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()
        print(f"server stopped (PID {proc.pid})")
    text = (tmp / "server.log").read_text(encoding="utf-8", errors="replace")
    if "Traceback" in text:
        problems.append(f"traceback in the server log: {tmp / 'server.log'}")
    if PASSCODE in text:
        problems.append("the passcode is written in the server log")
    for f in REAL_FOLDERS:
        problems += real_changes(f, real_before[f], snapshot(PROJECT_ROOT / f))
    if not problems:
        shutil.rmtree(tmp, ignore_errors=True)
    return problems


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--shots", type=Path, default=None)
    ap.add_argument("--ref", default="HEAD")
    a = ap.parse_args()
    ok, why = playwright_and_edge_available()
    if not ok:
        print(f"SKIPPED: {why}")
        raise SystemExit(0)
    if a.shots:
        a.shots.mkdir(parents=True, exist_ok=True)
    found = run(a.shots, a.ref)
    for pr in found:
        print("FAIL:", pr)
    print("Online public-mode smoke:", "PASS" if not found else f"FAIL ({len(found)} problems)")
    raise SystemExit(0 if not found else 1)
