"""Browser smoke test of the React interface, batch B4 "You decide" (docs/05_UI_REDESIGN.md §6;
owner: qa-tester).

OPTIONAL – not collected by the normal ``python -m pytest -q`` run. Two ways to run it:

    .venv\\Scripts\\python tests\\browser\\b4_smoke.py [--root <project folder>] [--shots <folder>]
    .venv\\Scripts\\python -m pytest -q tests\\browser\\b4_smoke.py    (skips if Playwright/Edge missing)

What it does (on a temporary copy ``qa_b4_smoke_*`` of the two official runs; the reference run is
selected; server on a FREE port, never 8501/8502; stopped by PID):
1. /decide/<alert>: "No decision yet"; Save with nothing chosen -> status error; "Real problem" with
   the reviewer name and reason emptied -> errors next to each field, word for word as the API;
   nothing written;
2. complete -> "Saved as version 1", history shows version 1; change to "Decide later" with its
   3 fields -> version 2 (Current) + version 1 kept; reviews.jsonl grows, first line unchanged;
3. role "Auditor" -> read-only note, Save disabled; back to Reviewer;
4. every other alert decided through the API, the last one in the browser -> /decide shows
   "Everything is decided"; "Close the review and update the proof folder" -> version 2 of the
   proof folder; evidence_v1 byte-identical; verify intact on v1 and v2;
5. raw HTTP (no URL normalisation) path traversal on /files is refused; 390 px no sideways scroll;
   no console error, no unexpected failed request.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import shutil
import sys
import tempfile
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from b1_smoke import OFFICIAL_RUNS, Server, free_port, get_json, playwright_and_edge_available  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REF_ID = "RUN-20261214-152919-reference-539c"
EMAIL = "qa.ui@example.com"


def post_json(url: str, body: dict, signed_in: bool = True) -> tuple[int, dict]:
    """POST JSON; signed in as signin_helper.API_EMAIL unless ``signed_in`` is False (D-065)."""
    from signin_helper import api_cookie

    headers = {"Content-Type": "application/json"}
    if signed_in:
        headers["Cookie"] = api_cookie(url)
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST", headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def snapshot(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


def walk(base: str, runs: Path, shots: Path | None) -> list[str]:
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    console_errors: list[str] = []
    failed: list[str] = []
    run_dir = runs / REF_ID
    reviews = run_dir / "reviews.jsonl"
    alerts = get_json(f"{base}/api/runs/{REF_ID}/alerts")["alerts"]
    ids = [a["alert_id"] for a in alerts]
    first = ids[0]
    v1_before = snapshot(run_dir / "evidence_v1")

    def check(cond: bool, msg: str) -> None:
        if not cond:
            problems.append(msg)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        from signin_helper import sign_in
        sign_in(ctx, base, EMAIL)  # D-065: the decision is recorded as this email
        ctx.add_init_script(f"window.localStorage.setItem('aegis.selectedRun', '{REF_ID}');")
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
        page.on("requestfailed", lambda r: failed.append(f"{r.url} ({r.failure})"))
        page.on("response", lambda r: failed.append(f"{r.url} -> {r.status}") if r.status >= 400 else None)
        save = page.get_by_role("button", name="Save my decision")
        cards = page.locator("[role='radiogroup'] label")

        def field_error(field: str) -> str | None:
            loc = page.locator(f"#f-{field}-error")
            return loc.inner_text().strip() if loc.count() and loc.is_visible() else None

        def open_decide(aid: str) -> None:
            page.goto(base + f"/decide/{quote(aid, safe='')}", wait_until="networkidle")
            save.wait_for(state="visible", timeout=15000)

        # ---- 1. refusals
        open_decide(first)
        main = page.locator("main").inner_text()
        check("No decision yet" in main, "decide: 'No decision yet' missing for a new alert")
        check(first in main, "decide: alert ID not shown (auditor line)")
        check(cards.count() == 4, f"decide: {cards.count()} choice cards, expected 4")
        for word in ("Real problem", "Normal movement", "False alarm", "Decide later"):
            check(cards.filter(has_text=word).count() == 1, f"decide: choice card '{word}' missing")
        save.click()
        page.wait_for_selector("[role='alert']", timeout=10000)
        check(bool(field_error("status")), "decide: no error next to the choice when nothing is chosen")
        cards.filter(has_text="Real problem").click()
        page.locator("#f-reason").fill("")
        page.locator("#f-proposed_action").fill("")
        save.click()
        try:
            page.wait_for_selector("#f-proposed_action-error", timeout=10000)
        except Exception:  # noqa: BLE001
            pass
        code, api = post_json(f"{base}/api/runs/{REF_ID}/reviews",
                              {"alert_id": first, "status": "Confirmed anomaly", "role": "reviewer"})
        check(code == 422, f"API accepted an incomplete decision ({code})")
        for f in api.get("fields", []):
            got = field_error(f["field"])
            check(got == f["message"], f"decide: error next to {f['field']} is {got!r}, API says {f['message']!r}")
        alert_box = page.locator("[role='alert']").first.inner_text()
        for m in api.get("errors", []):
            check(m in alert_box, f"decide: message {m!r} missing from the error summary")
        check(not reviews.exists(), "decide: a refused decision was written")
        if shots:
            page.screenshot(path=str(shots / "b4_refused.png"), full_page=True)

        # ---- 2. version 1, then version 2
        check(page.locator("#f-reviewer_id").count() == 0, "decide: a name field is still asked (D-065)")
        check(f"Recorded as {EMAIL}" in " ".join(page.locator("main").inner_text().split()), "decide: 'Recorded as <email>' missing")
        page.locator("#f-reason").fill("QA browser reason one")
        page.locator("#f-proposed_action").fill("QA ask the source")
        save.click()
        try:
            page.get_by_text("Saved as version 1").wait_for(timeout=10000)
        except Exception:  # noqa: BLE001
            problems.append("decide: no 'Saved as version 1' message")
        page.wait_for_function("() => document.querySelector('main').innerText.includes('Version 1')", timeout=10000)
        lines = reviews.read_text(encoding="utf-8").splitlines() if reviews.exists() else []
        check(len(lines) == 1, f"decide: reviews.jsonl has {len(lines)} lines after the first save")
        if lines:
            d1 = json.loads(lines[0])
            check((d1["alert_id"], d1["version"], d1["status"], d1["reviewer_id"]) ==
                  (first, 1, "Confirmed anomaly", EMAIL), f"decide: saved {d1}")
        first_bytes = reviews.read_bytes() if reviews.exists() else b""
        cards.filter(has_text="Decide later").click()
        page.locator("#f-reason").fill("QA browser reason two")
        page.locator("#f-information_needed").fill("QA source note")
        page.locator("#f-follow_up_owner").fill("qa-owner")
        page.locator("#f-target_review_date").fill((date.today() + timedelta(days=5)).isoformat())
        save.click()
        try:
            page.get_by_text("Saved as version 2").wait_for(timeout=10000)
        except Exception:  # noqa: BLE001
            problems.append("decide: no 'Saved as version 2' message")
        page.wait_for_function("() => document.querySelector('main').innerText.includes('Version 2')", timeout=10000)
        hist = page.locator("section[aria-labelledby='history-title'] li")
        check(hist.count() == 2, f"decide: history shows {hist.count()} versions, expected 2")
        if hist.count() == 2:
            check("Version 2" in hist.nth(0).inner_text() and "Current" in hist.nth(0).inner_text(),
                  "decide: newest version not first / not marked Current")
            check("Version 1" in hist.nth(1).inner_text() and "QA browser reason one" in hist.nth(1).inner_text(),
                  "decide: version 1 not kept in the history")
        after = reviews.read_bytes() if reviews.exists() else b""
        check(after.startswith(first_bytes) and after.count(b"\n") == 2, "decide: reviews.jsonl rewritten, not appended")
        if shots:
            page.screenshot(path=str(shots / "b4_history.png"), full_page=True)

        # ---- 3. read-only for an account without reviews.decide (V2 D-076: a viewer; no role picker)
        check(page.locator("#role-select").count() == 0, "decide: the v1 role picker is still shown")
        vctx = browser.new_context(viewport={"width": 1280, "height": 900})
        sign_in(vctx, base, "qa.viewer@example.com", roles=["viewer"])
        vctx.add_init_script(f"window.localStorage.setItem('aegis.selectedRun', '{REF_ID}');")
        vpage = vctx.new_page()
        vpage.on("pageerror", lambda e: console_errors.append(f"viewer pageerror: {e}"))
        vpage.goto(base + f"/decide/{quote(first, safe='')}", wait_until="networkidle")
        vsave = vpage.get_by_role("button", name="Save my decision")
        vmain = vpage.locator("main").inner_text()
        check("Needs the" in vmain and "Ask an administrator" in vmain,
              "decide: read-only note ('Needs the … role. Ask an administrator…') missing for a viewer")
        check("The form is read-only" in vmain, "decide: 'The form is read-only' missing for a viewer")
        check(vsave.count() == 0 or vsave.first.is_disabled(), "decide: Save is not disabled for a viewer")
        check(vpage.locator("#f-reason").count() == 0 or vpage.locator("#f-reason").is_disabled(),
              "decide: fields editable for a viewer")
        r = vctx.request.post(f"{base}/api/runs/{REF_ID}/reviews",
                              data={"alert_id": first, "status": "Expected movement", "reason": "x", "why_valid": "x"})
        check(r.status == 403, f"decide: the API accepted a viewer's decision ({r.status})")
        vctx.close()
        check(save.is_enabled(), "decide: Save disabled for the reviewer")

        # ---- 4. everything decided -> close the review -> proof folder v2
        tomorrow = (date.today() + timedelta(days=2)).isoformat()
        for aid in ids[1:-1]:
            code, body = post_json(f"{base}/api/runs/{REF_ID}/reviews",
                                   {"alert_id": aid, "status": "Expected movement", "reviewer_id": "qa-api",
                                    "reason": "QA bulk", "why_valid": "QA bulk", "role": "reviewer"})
            if code != 201:
                problems.append(f"API refused a complete decision for {aid}: {body}")
                break
        open_decide(ids[-1])
        cards.filter(has_text="Normal movement").click()
        page.locator("#f-reason").fill("QA last one")
        page.locator("#f-why_valid").fill("QA known event")
        save.click()
        try:
            page.get_by_text("Saved as version 1").wait_for(timeout=10000)
        except Exception:  # noqa: BLE001
            problems.append("decide: last alert not saved")
        page.goto(base + "/decide", wait_until="networkidle")
        try:
            page.get_by_role("heading", name="Everything is decided").wait_for(timeout=15000)
        except Exception:  # noqa: BLE001
            problems.append("decide: 'Everything is decided' not shown when all alerts have a decision")
        close_btn = page.get_by_role("button", name="Close the review and update the proof folder")
        check(close_btn.count() == 1, "decide: close-review button missing when all decided")
        if close_btn.count():
            check(page.locator("#closed-by").count() == 0, "close review: a name field is still asked (D-065)")
            close_btn.click()
            try:
                page.wait_for_function("() => document.querySelector('main').innerText.includes('version 2')",
                                       timeout=30000)
            except Exception:  # noqa: BLE001
                problems.append("decide: close review did not report proof folder version 2")
            check((run_dir / "evidence_v2" / "manifest.json").is_file(), "close review: evidence_v2 not built")
            check(snapshot(run_dir / "evidence_v1") == v1_before, "close review: evidence_v1 changed")
            for k in (1, 2):
                code, v = post_json(f"{base}/api/runs/{REF_ID}/verify", {"version": k})
                check(code == 200 and v.get("intact") is True, f"verify v{k} after close: {code} {v.get('message')}")
            ev = get_json(f"{base}/api/runs/{REF_ID}/evidence")
            check(ev["version"] == 2 and ev["status"] == "COMPLETE", f"evidence after close: v{ev['version']} {ev['status']}")
            if shots:
                page.screenshot(path=str(shots / "b4_closed.png"), full_page=True)

        # ---- 5. narrow screen
        page.set_viewport_size({"width": 390, "height": 844})
        open_decide(first)
        over = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        check(over <= 1, f"390px /decide: page scrolls sideways by {over}px")
        browser.close()

    # raw HTTP: no client-side '../' normalisation
    host, port = base.replace("http://", "").split(":")
    for raw in (f"/api/runs/{REF_ID}/files/../RUN-20261214-152922-test-592b/run.json",
                f"/api/runs/{REF_ID}/files/..%5C..%5CREADME.md",
                f"/api/runs/{REF_ID}/files/%2e%2e/%2e%2e/%2e%2e/README.md",
                f"/api/runs/{REF_ID}/files/C:%5CWindows%5Cwin.ini"):
        conn = http.client.HTTPConnection(host, int(port), timeout=10)
        from signin_helper import api_cookie
        conn.request("GET", raw, headers={"Cookie": api_cookie(base + "/api/health")})  # V2: reads need sign-in
        resp = conn.getresponse()
        body = resp.read()
        conn.close()
        leaked = b"[fonts]" in body or b"\"run_id\"" in body or b"# AEGIS" in body
        check(not leaked and resp.status in (400, 404), f"raw traversal {raw} -> {resp.status} (leak={leaked})")

    problems += [f"console: {e}" for e in console_errors if "422" not in e]
    problems += [f"request failed: {f}" for f in failed
                 if "ERR_ABORTED" not in f and not f.endswith("/reviews -> 422")]
    return problems


def run(root: Path, shots: Path | None) -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="qa_b4_smoke_"))
    if Path(root).resolve() == PROJECT_ROOT.resolve():
        # serve a git-archive copy: the committed governance/ (the team's active profile) is removed,
        # so new checks use the app settings default profile as on a fresh install (D-24)
        from b6_smoke import archive_head
        root = archive_head(tmp)  # working tree by default (QA_SMOKE_REF)
    runs = tmp / "runs"
    runs.mkdir()
    for rid in OFFICIAL_RUNS:
        shutil.copytree(PROJECT_ROOT / "runs" / rid, runs / rid)
    real_before = {rid: snapshot(PROJECT_ROOT / "runs" / rid) for rid in OFFICIAL_RUNS}
    port = free_port()
    assert port not in (8501, 8502)
    server = Server(root, runs, port, tmp / "server.log")
    try:
        server.start()
        print(f"server: {server.base} (PID {server.proc.pid}), runs copy: {runs}")
        problems = walk(server.base, runs, shots)
    finally:
        server.stop()
    log = (tmp / "server.log").read_text(encoding="utf-8", errors="replace")
    if "Traceback" in log:
        problems.append(f"server log contains a traceback: {tmp / 'server.log'}")
    for rid in OFFICIAL_RUNS:
        if snapshot(PROJECT_ROOT / "runs" / rid) != real_before[rid]:
            problems.append(f"the real runs/{rid} was changed")
    shutil.rmtree(tmp, ignore_errors=True)
    return problems


def test_FR_UI_04_b4_browser_smoke(tmp_path) -> None:
    import pytest

    ok, why = playwright_and_edge_available()
    if not ok:
        pytest.skip(why)
    problems = run(PROJECT_ROOT, tmp_path)
    assert problems == [], "\n".join(problems)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=PROJECT_ROOT, help="project folder to serve")
    ap.add_argument("--shots", type=Path, default=None, help="folder for screenshots")
    a = ap.parse_args()
    ok, why = playwright_and_edge_available()
    if not ok:
        print(f"SKIPPED: {why}")
        raise SystemExit(0)
    if a.shots:
        a.shots.mkdir(parents=True, exist_ok=True)
    found = run(a.root.resolve(), a.shots)
    for pr in found:
        print("FAIL:", pr)
    print("B4 browser smoke:", "PASS" if not found else f"FAIL ({len(found)} problems)")
    raise SystemExit(0 if not found else 1)
