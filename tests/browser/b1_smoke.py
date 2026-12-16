"""Browser smoke test of the React interface, batch B1 (docs/05_UI_REDESIGN.md §4, §6-8; owner: qa-tester).

OPTIONAL – not collected by the normal ``python -m pytest -q`` run (file name does not start with
``test_``), so the suite stays fast. Two ways to run it:

    .venv\\Scripts\\python tests\\browser\\b1_smoke.py [--root <project folder>] [--shots <folder>]
    .venv\\Scripts\\python -m pytest -q tests\\browser\\b1_smoke.py    (skips if Playwright/Edge missing)

What it does
1. copies the two official runs into a temporary folder (the real runs/ is never touched);
2. starts ``uvicorn api.main:app`` on 127.0.0.1 and a FREE port (never 8501/8502: the user's apps may
   be running there) with AEGIS_RUNS_DIR = the temporary copy;
3. opens the app in the installed Microsoft Edge (Playwright, channel "msedge", headless) at 1280 px:
   both logos visible, side menu (YOUR 3 MOVES, MORE, 9 items, no reminder box - D-054), every route shows its
   title (menu clicks and direct addresses), Home shows "Your last check" with the real numbers of
   the newest run (from the API), buttons/links/fields >= 44 px high, no console error, no failed
   request; D-054: no reminder box in the menu, top bar at y=0 and side menu kept visible after
   scrolling /alerts by 1500 px (1280 and 768 px); < 768 px a compact one-row menu and no sideways
   scrolling of the page (390 and 360 px);
4. stops the server by its PID (always, in ``finally``).
Never calls freeze, evaluate or replay; never reads data/sealed/.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import signin_helper  # noqa: E402,F401 - V2 (D-076): scratch accounts folder BEFORE any server starts
OFFICIAL_RUNS = ["RUN-20261214-152919-reference-539c", "RUN-20261214-152922-test-592b"]
MENU = ["Start a check", "Things to check", "You decide", "Proof folder", "Detection validation",
        "All past checks", "Reviewer timing test", "Trends over time", "Settings & changes"]
# route -> (menu label, expected <h1> (None = any non-empty), step label or None)
ROUTES = {
    "/": ("Start a check", None, "STEP 1 OF 4"),
    "/alerts": ("Things to check", "Things to check", "STEP 2 OF 4"),
    "/decide": ("You decide", "You decide", "STEP 3 OF 4"),
    "/proof": ("Proof folder", "Proof folder", "STEP 4 OF 4"),
    "/validation": ("Detection validation", "Detection validation", None),
    "/checks": ("All past checks", "All past checks", None),
    "/timing-test": ("Reviewer timing test", "Reviewer timing test", None),
    "/trends": ("Trends over time", "Trends over time", None),
    "/settings": ("Settings & changes", "Settings & changes", None),
}
REMINDER = "is something unusual to look at. It is never a proven mistake: a person decides."
MIN_TARGET_PX = 44


# --------------------------------------------------------------------------- helpers
def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get_json(url: str, timeout: float = 5.0):
    """GET JSON; signed in (signin_helper.api_cookie) except for /api/health (V2 D-076: reading needs an
    account; older code accepts the cookie and ignores it)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url)
    if "/api/" in url and "/api/health" not in url:
        req.add_header("Cookie", signin_helper.api_cookie(url))
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def fmt_number(n) -> str:
    return f"{n:,}" if isinstance(n, int) else str(n)


def fmt_pct(p) -> str:
    return f"{int(p)}%" if float(p).is_integer() else f"{p:.1f}%"


def playwright_and_edge_available() -> tuple[bool, str]:
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        return False, f"playwright not installed ({exc})"
    candidates = [Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
                  Path(os.environ.get("ProgramFiles", r"C:\Program Files"))]
    if not any((c / "Microsoft" / "Edge" / "Application" / "msedge.exe").is_file() for c in candidates):
        return False, "Microsoft Edge not found"
    return True, ""


class Server:
    """uvicorn api.main:app in the background on 127.0.0.1:<port>; stopped by PID."""

    def __init__(self, root: Path, runs_dir: Path, port: int, log_file: Path):
        self.root, self.runs_dir, self.port, self.log_file = root, runs_dir, port, log_file
        self.proc: subprocess.Popen | None = None

    def start(self, timeout: float = 60.0) -> None:
        env = dict(os.environ, AEGIS_RUNS_DIR=str(self.runs_dir), PYTHONUNBUFFERED="1")
        env.pop("AEGIS_APP_SETTINGS", None)
        self._log = open(self.log_file, "w", encoding="utf-8")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1",
             "--port", str(self.port)],
            cwd=self.root, env=env, stdout=self._log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"server exited early, see {self.log_file}")
            try:
                if get_json(f"{self.base}/api/health", timeout=2).get("ok"):
                    return
            except OSError:
                time.sleep(0.4)
        raise RuntimeError(f"server did not answer within {timeout}s, see {self.log_file}")

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            pid = self.proc.pid
            self.proc.terminate()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
                self.proc.wait(timeout=15)
            print(f"server stopped (PID {pid})")
        if getattr(self, "_log", None):
            self._log.close()


# --------------------------------------------------------------------------- the walk
def walk(base: str, shots: Path | None) -> list[str]:
    """Return a list of problems (empty = pass)."""
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    console_errors: list[str] = []
    failed: list[str] = []
    newest = get_json(f"{base}/api/runs")[0]
    detail = get_json(f"{base}/api/runs/{newest['run_id']}")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        from signin_helper import sign_in
        sign_in(ctx, base, "qa.smoke@example.com")  # D-065
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}")
                if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
        page.on("requestfailed", lambda r: failed.append(f"{r.url} ({r.failure})"))
        page.on("response", lambda r: failed.append(f"{r.url} -> {r.status}") if r.status >= 400 else None)

        def check(cond: bool, msg: str) -> None:
            if not cond:
                problems.append(msg)

        def small_targets(route: str) -> None:
            sel = ("button:visible, a.btn-primary:visible, a.btn-secondary:visible, select:visible, "
                   "input:visible, textarea:visible, nav[aria-label='Main menu'] a:visible")
            for el in page.locator(sel).all():
                box = el.bounding_box()
                kind = (el.get_attribute("type") or "").lower()
                if box and kind in ("checkbox", "radio") and box["height"] < MIN_TARGET_PX - 0.5:
                    # a small tick box wrapped in its <label>: the clickable target is the label (B6 /trends)
                    lab = el.evaluate("""e => { const l = e.closest('label');
                        if (!l) return null; const r = l.getBoundingClientRect();
                        return {height: r.height, width: r.width}; }""")
                    if lab is not None:
                        box = lab
                if box and box["height"] <= 2 and box["width"] <= 2:
                    # visually hidden radio/checkbox: the clickable target is its <label> (choice card)
                    box = el.evaluate("""e => { const l = e.closest('label') ||
                        (e.id && document.querySelector(`label[for="${e.id}"]`));
                        if (!l) return null; const r = l.getBoundingClientRect();
                        return {height: r.height, width: r.width}; }""")
                    if box is None:
                        problems.append(f"{route}: hidden input without a label to click")
                        continue
                if box and box["height"] < MIN_TARGET_PX - 0.5:
                    name = (el.get_attribute("aria-label") or el.inner_text() or el.evaluate("e => e.tagName"))
                    problems.append(f"{route}: target '{name.strip()[:40]}' is {box['height']:.0f}px high (< 44)")

        # ---- Home
        page.goto(base + "/", wait_until="networkidle")
        sg = page.locator("img[alt='Société Générale']")
        check(sg.count() == 1 and sg.first.is_visible(), "SG logo not visible")
        if sg.count():
            check(sg.first.get_attribute("src") == "/logos/sg-logo.png", "SG logo src is not /logos/sg-logo.png")
            check(sg.first.evaluate("i => i.complete && i.naturalWidth > 0"), "SG logo image did not load")
            check(sg.first.bounding_box()["height"] >= 20, "SG logo too small")
        aegis = page.locator("svg[aria-label='AEGIS logo']")
        check(aegis.count() >= 1 and aegis.first.is_visible(), "AEGIS shield logo not visible")
        top = page.locator("header").first.inner_text()
        check("AEGIS" in top and "Find it · Explain it · Prove it" in top, "top bar text missing")
        # V2 (D-076): no role picker any more; the roles come from the account
        check("You are:" not in top and page.locator("#role-select").count() == 0,
              "the v1 role picker 'You are:' is still shown")
        check("qa.smoke@example.com" in top, "top bar: signed-in email missing")

        nav = page.locator("nav[aria-label='Main menu']")
        nav_text = nav.inner_text()
        for t in ["YOUR 3 MOVES", "MORE", *MENU]:
            check(t in nav_text, f"menu item missing: {t}")
        # D-054 (user request): the reminder box was removed from the menu
        check(REMINDER not in " ".join(nav_text.split()) and "never a proven mistake" not in nav_text,
              "D-054: the reminder box is still in the side menu")
        check(nav.locator("a").count() == len(MENU), f"menu has {nav.locator('a').count()} links, expected 9")

        main = page.locator("main").inner_text()
        check("Your last check" in main, "Home does not show 'Your last check'")
        exp_alerts = fmt_number(newest["alerts_total"])
        exp_pct = fmt_pct(newest["completion_pct"])
        exp_rows = fmt_number(detail["counts"]["rows_loaded"])
        page.wait_for_function("t => document.querySelector('main').innerText.includes(t)", arg=exp_rows,
                               timeout=10000)
        main = page.locator("main").inner_text()
        for label, value in (("alerts", exp_alerts), ("completion", exp_pct), ("rows", exp_rows)):
            check(value in main, f"Home: {label} {value!r} of {newest['run_id']} not shown")
        sev = newest.get("alerts_by_severity") or {}
        check(f"{sev.get('High', 0)} check first" in main.lower(), "Home: 'check first' count missing")
        check(newest["run_id"] in main, "Home: run ID missing from the auditor line")
        for st_word in ("Open the file", "Check quality", "Find unusual values", "Explain", "Save the proof"):
            check(st_word in main, f"Home: step '{st_word}' missing")
        check(page.title().endswith("AEGIS"), f"tab title is {page.title()!r}")
        small_targets("/")
        if shots:
            page.screenshot(path=str(shots / "b1_home.png"), full_page=True)

        # ---- every route through the menu (client-side navigation)
        for route, (menu_label, title, step) in ROUTES.items():
            nav.get_by_role("link", name=menu_label, exact=False).first.click()
            page.wait_for_url(base + route)
            h1 = page.locator("main h1").first
            h1.wait_for(state="visible", timeout=10000)
            text = h1.inner_text().strip()
            check(bool(text) and (title is None or text == title), f"{route}: title {text!r} != {title!r}")
            body = page.locator("main").inner_text()
            if step:
                check(step in body, f"{route}: '{step}' label missing")
            active = nav.locator("a[aria-current='page']")
            check(active.count() == 1 and menu_label in active.first.inner_text(),
                  f"{route}: active menu item is not '{menu_label}'")
            check(page.title().startswith(menu_label), f"{route}: tab title {page.title()!r}")
            small_targets(route)

        # ---- every route by direct address (server SPA fallback) + a deep link
        for route, (_, title, _) in list(ROUTES.items()) + [("/decide/AN03-FR-GAP-2020Q2-M2", ("You decide", "You decide", None))]:
            page.goto(base + route, wait_until="networkidle")
            text = page.locator("main h1").first.inner_text().strip()
            check(bool(text) and (title is None or text == title), f"direct {route}: title {text!r}")
            if shots:
                page.screenshot(path=str(shots / f"b1{route.replace('/', '_') or '_home'}.png"))
        page.goto(base + "/no-such-page", wait_until="networkidle")
        check(page.locator("main h1").first.inner_text().strip() == "Page not found", "unknown page: no 'Page not found'")

        # ---- keyboard: first Tab reaches the skip link
        page.goto(base + "/", wait_until="networkidle")
        page.keyboard.press("Tab")
        focused = page.evaluate("document.activeElement && document.activeElement.textContent")
        check("Skip to the page content" in (focused or ""), f"first Tab focuses {focused!r}")

        # ---- B2: start a check from the browser (skipped on a B1 build without the form)
        page.goto(base + "/", wait_until="networkidle")
        if page.get_by_role("button", name="Start the check").count():
            n_before = len(get_json(f"{base}/api/runs"))
            submit = page.get_by_role("button", name="Start the check")
            # D-065: no name field; the person is the signed-in email
            check(page.locator("#run-by").count() == 0, "B2: the name field is still asked (D-065)")
            check("Recorded as qa.smoke@example.com" in " ".join(page.locator("main").inner_text().split()),
                  "B2: 'Recorded as <email>' missing")
            # Validation data + name -> live steps -> finished
            page.locator("label", has_text="Validation data (known issues)").first.click()
            check(page.locator("input[name='dataset'][value='test']").is_checked(), "B2: Validation data not chosen")
            submit.click()
            deadline = time.monotonic() + 120
            new_run = None
            while time.monotonic() < deadline:
                rows = get_json(f"{base}/api/runs")
                jobs_now = get_json(f"{base}/api/jobs")
                if len(rows) > n_before and jobs_now and jobs_now[0]["status"] != "RUNNING":
                    new_run = rows[0]
                    break
                time.sleep(0.5)
            check(new_run is not None, "B2: the check did not finish within 120 s")
            if new_run:
                check(new_run["dataset"] == "test" and new_run["run_by"] == "qa.smoke@example.com"
                      and new_run["status"] == "COMPLETED", f"B2: new run {new_run}")
                try:
                    page.get_by_role("heading", name="Your check is ready").wait_for(timeout=20000)
                    page.wait_for_function(
                        "t => [...document.querySelectorAll('section')].some(s => "
                        "s.innerText.includes('Your check is ready') && s.innerText.includes(t))",
                        arg=new_run["run_id"], timeout=20000)
                except Exception:  # noqa: BLE001
                    problems.append("B2: Home does not show 'Your check is ready' for the new check")
                main = page.locator("main").inner_text()
                check("Start deciding" in main, "B2: 'Start deciding' button missing after the check")
                check("82" in main and "100%" in main, "B2: new check numbers (82 alerts, 100%) not shown")
                if shots:
                    page.screenshot(path=str(shots / "b2_after_start.png"), full_page=True)

        # ---- D-054: top bar and side menu stay in place while /alerts scrolls (>= 768 px)
        for width in (1280, 768):
            page.set_viewport_size({"width": width, "height": 800})
            page.goto(base + "/alerts", wait_until="networkidle")
            page.locator("tr[data-alert-row]").first.wait_for(state="visible", timeout=15000)
            more = page.get_by_role("button", name="Show more")
            while more.count():  # make the page long enough to scroll
                more.click()
                time.sleep(0.2)
            page.evaluate("window.scrollTo(0, 1500)")
            time.sleep(0.4)
            scrolled = page.evaluate("window.scrollY")
            check(scrolled >= 1000, f"{width}px /alerts: page did not scroll (scrollY={scrolled})")
            bar = page.locator("header").first.bounding_box()
            check(bar is not None and abs(bar["y"]) <= 1, f"{width}px: top bar not at y=0 after scrolling ({bar})")
            nb = nav.bounding_box()
            check(nb is not None and bar is not None and abs(nb["y"] - bar["height"]) <= 2 and nb["y"] < 800,
                  f"{width}px: side menu not kept under the top bar after scrolling ({nb})")
            first_link = nav.locator("a").first.bounding_box()
            check(first_link is not None and 0 <= first_link["y"] < 800,
                  f"{width}px: first menu link not visible after scrolling ({first_link})")
            check(nav.get_by_role("link", name="Things to check").first.is_visible(),
                  f"{width}px: menu link not visible after scrolling")
            overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            check(overflow <= 1, f"{width}px /alerts: page scrolls sideways by {overflow}px")
            if shots:
                page.screenshot(path=str(shots / f"b1_sticky_{width}.png"))

        # ---- narrow screen (< 768 px): compact horizontal menu, no page-level horizontal scroll
        for width in (390, 360):
            page.set_viewport_size({"width": width, "height": 844})
            for route in ("/", "/alerts", "/proof"):
                page.goto(base + route, wait_until="networkidle")
                time.sleep(0.3)
                nbox = nav.bounding_box()
                check(nbox is not None and nbox["width"] >= width - 2, f"{width}px {route}: menu not full width")
                check(nbox is not None and nbox["height"] <= 90, f"{width}px {route}: menu is not a compact row ({nbox})")
                ys = {round(b["y"]) for b in (a.bounding_box() for a in nav.locator("a").all()) if b}
                check(len(ys) == 1, f"{width}px {route}: menu links are not on one row (y={sorted(ys)})")
                cur = nav.locator("a[aria-current='page']")
                if cur.count():
                    cb = cur.first.bounding_box()
                    check(cb is not None and cb["x"] >= -1 and cb["x"] + cb["width"] <= width + 1,
                          f"{width}px {route}: current menu item not scrolled into view ({cb})")
                overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                check(overflow <= 1, f"{width}px {route}: page scrolls sideways by {overflow}px")
            if shots:
                page.screenshot(path=str(shots / f"b1_home_narrow_{width}.png"), full_page=True)

        browser.close()

    problems += [f"console: {e}" for e in console_errors]
    # expected: the unknown page, the 422 of the empty-name start (B2), and fetches the app cancels
    # itself with an AbortController when the page changes (net::ERR_ABORTED)
    problems += [f"request failed: {f}" for f in failed
                 if "/no-such-page" not in f and not f.endswith("/api/runs -> 422")
                 and "ERR_ABORTED" not in f]
    return problems


def run(root: Path, shots: Path | None) -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="qa_b1_smoke_"))
    if Path(root).resolve() == PROJECT_ROOT.resolve():
        # serve a git-archive copy: the committed governance/ (the team's active profile) is removed,
        # so new checks use the app settings default profile as on a fresh install (D-24)
        from b6_smoke import archive_head
        root = archive_head(tmp)  # working tree by default (QA_SMOKE_REF)
    runs = tmp / "runs"
    runs.mkdir()
    for rid in OFFICIAL_RUNS:
        shutil.copytree(PROJECT_ROOT / "runs" / rid, runs / rid)
    port = free_port()
    assert port not in (8501, 8502)
    server = Server(root, runs, port, tmp / "server.log")
    try:
        server.start()
        print(f"server: {server.base} (PID {server.proc.pid}), runs copy: {runs}")
        problems = walk(server.base, shots)
    finally:
        server.stop()
    log = (tmp / "server.log").read_text(encoding="utf-8", errors="replace")
    if "Traceback" in log:
        problems.append(f"server log contains a traceback: {tmp / 'server.log'}")
    shutil.rmtree(runs, ignore_errors=True)
    return problems


# --------------------------------------------------------------------------- pytest entry
def test_FR_UI_b1_browser_smoke(tmp_path) -> None:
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
    print("B1 browser smoke:", "PASS" if not found else f"FAIL ({len(found)} problems)")
    raise SystemExit(0 if not found else 1)
