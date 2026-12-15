"""Browser smoke test of the React interface, batch B3 "Things to check" (docs/05_UI_REDESIGN.md §6;
owner: qa-tester).

OPTIONAL – not collected by the normal ``python -m pytest -q`` run (file name does not start with
``test_``). Two ways to run it:

    .venv\\Scripts\\python tests\\browser\\b3_smoke.py [--root <project folder>] [--shots <folder>]
    .venv\\Scripts\\python -m pytest -q tests\\browser\\b3_smoke.py    (skips if Playwright/Edge missing)

What it does
1. copies the two official runs into a temporary folder ``qa_b3_smoke_*`` (the real runs/ is never
   touched) and starts ``uvicorn api.main:app`` on 127.0.0.1 and a FREE port (never 8501/8502);
2. opens /alerts in the installed Microsoft Edge (Playwright, headless) at 1280 px and checks:
   the newest check (practice data, 82 alerts) is listed in pages ("Show more") until 82 rows, in the
   API order (ranks); the menu badge = undecided count; the CSV link answers; filter Country = Italy
   reduces the rows to the API count and puts ``country=IT`` in the address; clicking a row puts its
   encoded ID in the address and the detail panel shows the summary text exactly as the API; the chart
   is drawn (an M2 alert says "Grey band"); "Decide on this →" opens /decide/<encoded ID>; keyboard:
   Enter on a focused row selects it; at 360 and 390 px no sideways scrolling (defect D-06);
   no console error and no failed request;
3. stops the server by its PID (always, in ``finally``).
Never records a decision, never calls freeze, evaluate or replay; never reads data/sealed/.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote, unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from b1_smoke import OFFICIAL_RUNS, Server, free_port, get_json, playwright_and_edge_available  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEST_ID = "RUN-20261214-152922-test-592b"


def walk(base: str, shots: Path | None) -> list[str]:
    """Return a list of problems (empty = pass)."""
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    console_errors: list[str] = []
    failed: list[str] = []
    newest = get_json(f"{base}/api/runs")[0]
    run_id = newest["run_id"]
    api_all = get_json(f"{base}/api/runs/{run_id}/alerts")
    api_it = get_json(f"{base}/api/runs/{run_id}/alerts?country=IT")
    by_id = {a["alert_id"]: a for a in api_all["alerts"]}

    def check(cond: bool, msg: str) -> None:
        if not cond:
            problems.append(msg)

    check(run_id == TEST_ID and api_all["total"] == 82, f"newest run is {run_id} with {api_all['total']} alerts")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        from signin_helper import sign_in
        sign_in(ctx, base, "qa.b3@example.com")  # D-065: every page needs a signed-in email
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
        page.on("requestfailed", lambda r: failed.append(f"{r.url} ({r.failure})"))
        page.on("response", lambda r: failed.append(f"{r.url} -> {r.status}") if r.status >= 400 else None)
        rows = page.locator("tr[data-alert-row]")
        detail = page.locator("aside[aria-label='Selected alert']")

        def current_alert_id() -> str | None:
            path = page.url.split("?", 1)[0]
            marker = "/alerts/"
            return unquote(path.split(marker, 1)[1]) if marker in path else None

        def wait_summary(aid: str) -> str:
            want = by_id[aid]["summary"]
            try:
                page.wait_for_function(
                    "t => { const a = document.querySelector(\"aside[aria-label='Selected alert'] p\");"
                    " return a && a.textContent === t; }", arg=want, timeout=15000)
            except Exception:  # noqa: BLE001
                pass
            got = detail.locator("p").first.text_content() if detail.locator("p").count() else None
            check(got == want, f"detail summary of {aid} differs from the API:\nAPI: {want}\nUI:  {got}")
            return got or ""

        # ---- list: 82 rows in pages, API order
        page.goto(base + "/alerts", wait_until="networkidle")
        rows.first.wait_for(state="visible", timeout=15000)
        first_page = rows.count()
        check(0 < first_page < 82, f"/alerts: first page shows {first_page} rows (paging expected)")
        main = page.locator("main").inner_text()
        check(f"Showing {first_page} of 82" in main, "/alerts: 'Showing N of 82' missing")
        for _ in range(10):
            more = page.get_by_role("button", name="Show more")
            if not more.count():
                break
            more.click()
            time.sleep(0.2)
        check(rows.count() == 82, f"/alerts: {rows.count()} rows after 'Show more', expected 82")
        ranks_ui = [r.strip() for r in rows.locator("td:first-child").all_inner_texts()]
        ranks_api = [str(a["rank"]) if a["rank"] is not None else "—" for a in api_all["alerts"]]
        check(ranks_ui == ranks_api, "/alerts: row order (ranks) differs from the API ranking")
        sev = api_all["counts"]["by_severity"]
        check(f"0 of 82" in main and "decided" in main, "/alerts: '0 of 82 decided' progress missing")
        check(str(sev["High"]) in main and str(sev["Medium"]) in main, "/alerts: importance counts missing")
        badge = page.locator("nav[aria-label='Main menu'] a", has_text="Things to check").inner_text()
        check(str(api_all["counts"]["open"]) in badge, f"menu badge {badge!r} does not show the undecided count")
        # B6 (D-055): the link downloads the list as filtered on screen ("Download this list (CSV)")
        csv_link = page.get_by_role("link", name="Download this list (CSV)")
        check(csv_link.count() == 1, "/alerts: CSV download link missing")
        if csv_link.count():
            href = csv_link.get_attribute("href") or ""
            check(href.endswith(f"/api/runs/{run_id}/alerts.csv"), f"CSV link is {href!r}")
            resp = ctx.request.get(base + href if href.startswith("/") else href)
            check(resp.status == 200 and "current_decision" in resp.text().splitlines()[0],
                  f"CSV download answered {resp.status}")
        # first row is selected by default and its summary shown
        wait_summary(api_all["alerts"][0]["alert_id"])
        if shots:
            page.screenshot(path=str(shots / "b3_alerts.png"), full_page=True)

        # ---- filter Country = Italy
        page.get_by_label("Country").select_option("IT")
        page.wait_for_url(lambda u: "country=IT" in u, timeout=10000)
        try:
            page.wait_for_function("n => document.querySelectorAll('tr[data-alert-row]').length === n",
                                   arg=min(api_it["filtered"], 25), timeout=10000)
        except Exception:  # noqa: BLE001
            pass
        check(rows.count() == api_it["filtered"] < 82,
              f"filter IT: {rows.count()} rows, API says {api_it['filtered']}")
        check("filtered from 82" in page.locator("main").inner_text(), "filter IT: 'filtered from 82' missing")
        where = rows.locator("th").all_inner_texts()
        check(all("Italy" in w for w in where), f"filter IT: rows not about Italy: {where[:3]}")
        it_href = page.get_by_role("link", name="Download this list (CSV)").get_attribute("href") or ""
        check("country=IT" in it_href, f"filter IT: CSV link does not carry the filter ({it_href!r})")
        it_csv = ctx.request.get(base + it_href if it_href.startswith("/") else it_href)
        check(it_csv.status == 200 and len(list(__import__("csv").DictReader(__import__("io").StringIO(it_csv.text())))) == api_it["filtered"],
              f"filter IT: CSV rows != {api_it['filtered']}")

        # ---- select a row (an M2 one if any) -> address, summary, chart
        target_i = next((i for i, a in enumerate(api_it["alerts"]) if a["method"] == "M2"), 1)
        target = api_it["alerts"][target_i]["alert_id"]
        rows.nth(target_i).click()
        page.wait_for_url(lambda u: "/alerts/" in u, timeout=10000)
        check(current_alert_id() == target, f"row click: address has {current_alert_id()!r}, expected {target!r}")
        check(f"/alerts/{quote(target, safe='')}" in page.url, f"row click: ID not encoded in {page.url}")
        check("country=IT" in page.url, "row click: filters lost from the address")
        wait_summary(target)
        chart = detail.locator("div[role='img'] .recharts-wrapper")
        try:
            chart.first.wait_for(state="visible", timeout=10000)
        except Exception:  # noqa: BLE001
            pass
        check(chart.count() >= 1 and chart.first.is_visible(), "detail: chart not visible")
        check(detail.locator("svg .recharts-line, svg .recharts-area, svg path").count() > 0, "detail: chart is empty")
        dtext = detail.inner_text()
        if by_id[target]["method"] == "M2":
            check("Grey band" in dtext, "detail (M2): usual range band note missing")
        check("Found in" in dtext and "How far from normal" in dtext, "detail: ways / score bar missing")
        check(target in dtext, "detail: auditor line without the alert ID")
        check(rows.nth(target_i).get_attribute("aria-current") == "true", "selected row not marked")
        if shots:
            page.screenshot(path=str(shots / "b3_detail.png"), full_page=True)

        # ---- Decide on this -> /decide/<encoded id>
        page.get_by_role("link", name="Decide on this").click()
        page.wait_for_url(lambda u: "/decide/" in u, timeout=10000)
        path = page.url.split("?", 1)[0]
        check(path == f"{base}/decide/{quote(target, safe='')}", f"Decide link went to {page.url}")
        page.locator("main h1").first.wait_for(state="visible", timeout=10000)

        # ---- keyboard: Enter on a focused row selects it
        page.goto(base + "/alerts", wait_until="networkidle")
        rows.first.wait_for(state="visible", timeout=15000)
        k = 3
        rows.nth(k).focus()
        page.keyboard.press("Enter")
        want = api_all["alerts"][k]["alert_id"]
        try:
            page.wait_for_url(lambda u: "/alerts/" in u, timeout=10000)
        except Exception:  # noqa: BLE001
            pass
        check(current_alert_id() == want, f"keyboard Enter selected {current_alert_id()!r}, expected {want!r}")
        if current_alert_id() == want:
            wait_summary(want)
        # ArrowDown moves the focus to the next row
        page.locator("tr[data-alert-row][aria-current='true']").focus()
        page.keyboard.press("ArrowDown")
        focused_idx = page.evaluate("[...document.querySelectorAll('tr[data-alert-row]')].indexOf(document.activeElement)")
        check(focused_idx == k + 1, f"keyboard ArrowDown focused row {focused_idx}, expected {k + 1}")

        # ---- direct address with filters (shareable URL)
        page.goto(base + f"/alerts?severity=High&method=M1", wait_until="networkidle")
        rows.first.wait_for(state="visible", timeout=15000)
        n_api = get_json(f"{base}/api/runs/{run_id}/alerts?severity=High&method=M1")["filtered"]
        check(rows.count() == min(n_api, 25), f"direct filtered address: {rows.count()} rows, API {n_api}")
        check(page.get_by_label("How important").input_value() == "High", "filter select not set from address")

        # ---- narrow screens (D-06)
        for width in (360, 390):
            page.set_viewport_size({"width": width, "height": 800})
            for route in ("/", "/alerts", f"/alerts/{quote(target, safe='')}"):
                page.goto(base + route, wait_until="networkidle")
                time.sleep(0.3)
                over = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                if over > 1:
                    wide = page.evaluate("""() => [...document.querySelectorAll('body *')]
                        .filter(e => e.getBoundingClientRect().right > innerWidth + 1)
                        .slice(0, 4).map(e => e.tagName + '.' + (e.className.baseVal ?? e.className).toString().slice(0, 40))""")
                    problems.append(f"{width}px {route}: page scrolls sideways by {over}px ({wide})")
            if shots:
                page.screenshot(path=str(shots / f"b3_narrow_{width}.png"), full_page=True)

        browser.close()

    problems += [f"console: {e}" for e in console_errors]
    problems += [f"request failed: {f}" for f in failed if "ERR_ABORTED" not in f]
    return problems


def run(root: Path, shots: Path | None) -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="qa_b3_smoke_"))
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
    for rid in OFFICIAL_RUNS:  # read-only page: nothing may have been written to the copy
        if any(p.name == "reviews.jsonl" for p in (runs / rid).iterdir()):
            problems.append(f"{rid}: a decision file appeared during a read-only walk")
    shutil.rmtree(tmp, ignore_errors=True)
    return problems


def test_FR_UI_02_b3_browser_smoke(tmp_path) -> None:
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
    print("B3 browser smoke:", "PASS" if not found else f"FAIL ({len(found)} problems)")
    raise SystemExit(0 if not found else 1)
