"""Final UI QA walk of the React interface (docs/05_UI_REDESIGN.md §8; owner: qa-tester).

OPTIONAL – not collected by the normal ``python -m pytest -q`` run.

    .venv\\Scripts\\python tests\\browser\\final_walk.py [--ref <commit>] [--worktree] [--shots <folder>]

Served from a ``git archive <ref>`` copy (data/sealed excluded: never extracted, never read), scratch
runs (the 3 official runs only), scratch settings / reviewer-time / governance / imports folders,
free port (never 8501/8502), stopped by PID.
§8 walk: start a check (original data) → open an alert → a refused incomplete decision, then a saved
one → close the review at once (D-058, undecided count) → proof folder v2 → verify → run it again
(61 of 61 identical) → practice results (11 of 11, 23 of 82).
Plus: "possible issue" line on /alerts and /decide (D-057); import of your own file (refused .txt,
5-row file → summary → check → rows note "5 rows; AEGIS expected 1,188" + LD-04 text; practice locked
out for an imported check); parity fixes D-13 … D-17; no sideways page scroll and no cut tables at
360/390 px (D-12); no console error, no failed request (expected refusals excepted).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from b1_smoke import ROUTES, free_port, get_json, playwright_and_edge_available  # noqa: E402
from b6_smoke import (DEFAULT_REF, OFFICIAL_RUN_IDS, PROJECT_ROOT, REAL_FOLDERS, Server, archive_head, real_changes,  # noqa: E402
                      scratch, snapshot)

TEST_ID = "RUN-20261214-152922-test-592b"
EMAIL = "qa.final@example.com"
NOTE = "Each alert is a possible issue, not a proven mistake – you decide."
REF_LINES = (PROJECT_ROOT / "data" / "reference" / "reference_v1.csv").read_text(encoding="utf-8").splitlines()


def walk(base: str, sc: dict, shots: Path | None) -> tuple[list[str], list[str]]:
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    info: list[str] = []
    console_errors: list[str] = []
    failed: list[str] = []

    def check(cond, msg: str) -> None:
        if not cond:
            problems.append(msg)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
        from signin_helper import sign_in
        sign_in(ctx, base, EMAIL)  # D-065
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
        page.on("requestfailed", lambda r: failed.append(f"{r.url} ({r.failure})"))
        page.on("response", lambda r: failed.append(f"{r.url} -> {r.status}") if r.status >= 400 else None)
        main = page.locator("main")

        def wait_text(t: str, timeout: int = 20000) -> bool:
            try:
                page.wait_for_function("t => (document.querySelector('main')?.innerText || '').includes(t)",
                                       arg=t, timeout=timeout)
                return True
            except Exception:  # noqa: BLE001
                return False

        def shot(name: str) -> None:
            if shots:
                page.screenshot(path=str(shots / f"final_{name}.png"), full_page=True)

        def step(name: str, fn) -> None:
            try:
                fn()
            except Exception as exc:  # noqa: BLE001
                problems.append(f"{name}: {type(exc).__name__}: {str(exc).splitlines()[0][:200]}")
                shot(f"error_{name}")

        state: dict = {}

        # ---- 1. start a check on the original data
        def start_check():
            page.goto(base + "/", wait_until="networkidle")
            page.locator("label", has_text="Original data").first.click()
            page.get_by_role("button", name="Start the check").click()
            page.get_by_role("heading", name="Your check is ready").wait_for(timeout=120000)
            run = next(r for r in get_json(f"{base}/api/runs") if r["run_by"] == EMAIL and r["dataset"] == "reference")
            state["run"] = run["run_id"]
            check(run["status"] == "COMPLETED" and run["alerts_total"] == 61 and run["completion_pct"] == 100,
                  f"start: new run {run}")
            check(page.evaluate("localStorage.getItem('aegis.selectedRun')") == run["run_id"],
                  "start: the new check is not the selected check")
            shot("1_started")
        step("start a check", start_check)
        rid = state.get("run")
        if not rid:
            browser.close()
            return problems + ["walk stopped: no new check"], info
        reviews = sc["runs"] / rid / "reviews.jsonl"

        # ---- 2. open an alert
        def open_alert():
            page.goto(base + "/alerts", wait_until="networkidle")
            rows = page.locator("tr[data-alert-row]")
            rows.first.wait_for(state="visible", timeout=15000)
            check(NOTE in main.inner_text(), "D-057: 'possible issue' line missing on /alerts")
            rows.nth(1).click()
            page.wait_for_url(lambda u: "/alerts/" in u, timeout=10000)
            page.get_by_role("link", name="Decide on this").click()
            page.wait_for_url(lambda u: "/decide/" in u, timeout=10000)
            state["aid"] = unquote(page.url.split("/decide/")[1].split("?")[0])
            shot("2_decide")
        step("open an alert", open_alert)

        # ---- 3. refused incomplete decision, then saved
        def decide():
            save = page.get_by_role("button", name="Save my decision")
            save.wait_for(state="visible", timeout=15000)
            check(NOTE in main.inner_text(), "D-057: 'possible issue' line missing on /decide")
            cards = page.locator("[role='radiogroup'] label")
            save.click()
            page.locator("#f-status-error").wait_for(state="visible", timeout=10000)
            cards.filter(has_text="Real problem").click()
            check(page.locator("#f-reviewer_id").count() == 0, "decide: name field still asked (D-065)")
            for f in ("reason", "proposed_action"):
                page.locator(f"#f-{f}").fill("")
            save.click()
            page.locator("#f-proposed_action-error").wait_for(state="visible", timeout=10000)
            check(not reviews.exists(), "decide: a refused decision was written")
            shot("3_refused")
            page.locator("#f-reason").fill("QA final walk")
            page.locator("#f-proposed_action").fill("QA ask the source")
            save.click()
            page.get_by_text("Saved as version 1").wait_for(timeout=10000)
            lines = reviews.read_text(encoding="utf-8").splitlines() if reviews.exists() else []
            check(len(lines) == 1 and json.loads(lines[0])["alert_id"] == state.get("aid"), "decide: decision not saved")
        step("decide", decide)

        # ---- 4. close the review at once (D-058)
        def close_review():
            page.goto(base + "/decide", wait_until="networkidle")
            page.locator("#close-title").wait_for(state="visible", timeout=15000)
            check(wait_text("60 alerts are still not decided"), "D-058: undecided count (60) not shown on the close card")
            page.get_by_role("button", name="Close the review and update the proof folder").click()
            check(wait_text("version 2", 60000), "close review: version 2 not reported")
            check((sc["runs"] / rid / "evidence_v2" / "completeness.json").is_file(), "close review: evidence_v2 missing")
            shot("4_closed")
        step("close review", close_review)

        # ---- 5. proof folder v2, verify, run again
        def proof():
            page.goto(base + "/proof", wait_until="networkidle")
            page.locator("#version").wait_for(state="visible", timeout=15000)
            check(page.locator("#version").input_value() == "2", "proof: version 2 not shown first")
            ring = page.locator("svg[role='img'][aria-label^='Proof folder']")
            check(ring.count() == 1 and "100" in (ring.get_attribute("aria-label") or ""), "proof: v2 not 100 %")
            page.get_by_role("button", name="Check the files").click()
            check(wait_text("Every file matches its fingerprint"), "proof: verify did not pass")
            page.get_by_role("button", name="Run it again").click()
            check(wait_text("61 of 61", 120000), "proof: run again not '61 of 61' identical")
            shot("5_proof")
        step("proof folder", proof)

        # ---- 6. practice results (official practice check)
        def practice():
            page.evaluate(f"localStorage.setItem('aegis.selectedRun', '{TEST_ID}')")
            page.goto(base + "/practice", wait_until="networkidle")
            f = page.locator("section[aria-label='Hidden mistakes found']")
            f.wait_for(state="visible", timeout=15000)
            check("11 of 11" in " ".join(f.inner_text().split()), "practice: 11 of 11 missing")
            pr = " ".join(page.locator("section[aria-label='Alerts that pointed at a hidden mistake']").inner_text().split())
            check("23 of 82" in pr, "practice: 23 of 82 missing")
            link = page.get_by_role("link", name="Download the comparison report (Markdown)")
            check(link.count() == 1 and link.get_attribute("download") is not None
                  and link.get_attribute("target") != "_blank", "D-17: comparison report link not a plain download")
            shot("6_practice")
        step("practice", practice)

        # ---- 7. import your own file
        def import_file():
            page.goto(base + "/", wait_until="networkidle")
            page.locator("label", has_text="Your own file").first.click()
            page.locator("#import-file").set_input_files(files=[{"name": "notes.txt", "mimeType": "text/plain",
                                                                   "buffer": b"hello"}])
            check(wait_text("The file was not imported.") and wait_text("Only these file types can be imported: .csv."),
                  "import: refused .txt not explained")
            check(list(sc["imports"].glob("*")) == [], "import: refused file saved")
            shot("7a_import_refused")
            five = ("\n".join(REF_LINES[:6]) + "\n").encode("utf-8")
            page.locator("#import-file").set_input_files(files=[{"name": "five rows.csv", "mimeType": "text/csv",
                                                                   "buffer": five}])
            page.get_by_text("The file to check").first.wait_for(timeout=15000)
            saved = list(sc["imports"].glob("*.csv"))
            check(len(saved) == 1 and saved[0].read_bytes() == five, "import: saved file not byte-identical")
            shot("7b_import_summary")
            page.get_by_role("button", name="Start the check").click()
            page.get_by_role("heading", name="Your check is ready").wait_for(timeout=120000)
            check(wait_text("Your file has 5 rows; AEGIS expected 1,188"), "LoadNote: '5 rows; AEGIS expected 1,188' missing")
            check(wait_text("5 rows received, 1188 expected"), "LoadNote: LD-04 text missing")
            imp = next(r for r in get_json(f"{base}/api/runs?dataset=imported") if r["run_by"] == EMAIL)
            state["imp_run"] = imp["run_id"]
            check(imp.get("import_file_name") == "five rows.csv", f"import: run file name {imp.get('import_file_name')}")
            shot("7c_import_result")
            page.goto(base + "/practice", wait_until="networkidle")
            time.sleep(1)
            check(page.get_by_role("button", name="Lock the answers").count() == 0,
                  "import: practice lock offered for an imported check")
        step("import", import_file)

        # ---- 8. parity fixes D-13 .. D-16
        def parity():
            page.goto(base + "/checks", wait_until="networkidle")
            page.locator("#checks-evidence").select_option("INCOMPLETE")
            exp = len(get_json(f"{base}/api/runs?evidence_status=INCOMPLETE"))
            page.wait_for_function("n => document.querySelectorAll('main table tbody tr').length === n", arg=exp,
                                   timeout=10000) if exp else check(wait_text("No check matches"), "D-13: evidence filter")
            page.locator("#checks-evidence").select_option("")
            page.locator("#checks-min").fill("100")
            exp = len(get_json(f"{base}/api/runs?min_completion=100"))
            page.wait_for_function("n => document.querySelectorAll('main table tbody tr').length === n", arg=exp, timeout=10000)
            page.goto(base + "/settings", wait_until="networkidle")
            check(page.locator("#role-select").count() == 0, "V2: the v1 role picker is still shown")
            page.locator("#chg-param").wait_for(state="visible", timeout=10000)  # the account holds settings.request
            opts = page.locator("#chg-param option").evaluate_all("os => os.map(o => o.value)")
            d14 = ("load.expected_rows", "load.row_tolerance_pct", "load.max_data_age_days",
                   "quality.stop_if_excluded_pct_above", "detection.robust_z.min_history", "detection.changepoint.min_size",
                   "detection.changepoint.compare_quarters", "detection.peers.min_history", "detection.iforest.n_estimators",
                   "detection.iforest.contamination", "detection.iforest.random_seed", "ranking.severity_weight.High",
                   "ranking.severity_weight.Medium", "ranking.severity_weight.Low", "review.deferred_escalation_days",
                   "evidence.retention_years")  # the 16 settings missing in D-14
            for prm in d14:
                check(prm in opts, f"D-14: setting {prm} not offered")
            check(page.locator("#chg-approved").count() == 0 and page.locator("#chg-by").count() == 0,
                  "D-065: 'Approved by' / name field still asked (four-eyes: approval is a separate step, D-076)")
            info.append(f"D-14: the change form offers {len([o for o in opts if o])} settings")
            page.locator("summary", has_text="list of controls").first.click()
            page.locator("#control-search").fill("DT-03")
            check(wait_text("DT-03"), "D-16: control search")
            page.goto(base + "/proof", wait_until="networkidle")
            page.locator("summary", has_text="For auditors").first.click()
            check(page.locator("#file-search").count() == 1, "D-16: file search on /proof missing")
            page.goto(base + "/timing-test", wait_until="networkidle")
            page.locator("label", has_text="Choose them myself").first.click()
            page.locator("#rt-run").select_option(TEST_ID)
            page.wait_for_load_state("networkidle")  # the tick list reloads for the chosen check
            time.sleep(0.8)
            boxes = page.locator("main input[type='checkbox']")
            boxes.first.wait_for(state="visible", timeout=10000)
            n_before = len(get_json(f"{base}/api/reviewer-time/sessions"))
            for i in range(10):
                boxes.nth(i).check()
            page.get_by_role("button", name="Set up and begin").click()
            page.wait_for_function("n => fetch('/api/reviewer-time/sessions').then(r => r.json()).then(x => x.length > n)",
                                   arg=n_before, timeout=15000)
            ses = get_json(f"{base}/api/reviewer-time/sessions")
            new = [x for x in ses if x.get("reviewer_id") == EMAIL]
            check(len(new) == 1, f"D-15: {len(new)} sessions by the signed-in email after a manual choice")
            if new:
                full = get_json(f"{base}/api/reviewer-time/sessions/{new[0]['session_id']}")["session"]
                check(full.get("run_id") == TEST_ID, f"D-15: session on {full.get('run_id')}, chosen {TEST_ID}")
                ranked, seen = [], set()  # the tick list: one alert per group, in rank order
                for a in get_json(f"{base}/api/runs/{full.get('run_id')}/alerts")["alerts"]:
                    g = str(a.get("group_id") or a["alert_id"])
                    if g not in seen:
                        seen.add(g)
                        ranked.append(a["alert_id"])
                check((full.get("selection") or {}).get("method") == "manual", f"D-15: selection {full.get('selection')}")
                check(sorted(full["alert_ids"]) == sorted(ranked[:10]),
                      "D-15: the session does not hold the 10 alerts ticked (first 10 of the list, one per group)")
            shot("8_timing_manual")
        step("parity", parity)

        # ---- 9. narrow screens
        page.evaluate(f"localStorage.setItem('aegis.selectedRun', '{TEST_ID}')")  # deep link below is a TEST_ID alert
        first_alert = get_json(f"{base}/api/runs/{TEST_ID}/alerts")["alerts"][1]["alert_id"]
        routes = list(ROUTES) + [f"/decide/{first_alert}"]
        for width in (1280, 390, 360):
            page.set_viewport_size({"width": width, "height": 844})
            for route in routes:
                page.goto(base + route, wait_until="networkidle")
                time.sleep(0.6)
                ov = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                check(ov <= 1, f"{width}px {route}: page scrolls sideways by {ov}px")
                if width < 768:
                    inner = page.evaluate("""() => [...document.querySelectorAll('main *')].filter(e => {
                        const s = getComputedStyle(e); return (s.overflowX === 'auto' || s.overflowX === 'scroll')
                          && e.scrollWidth > e.clientWidth + 1 && e.offsetParent !== null
                          && !e.closest('nav') && !e.querySelector('svg.recharts-surface'); })
                        .map(e => (e.closest('section')?.querySelector('h2,h3')?.innerText || e.tagName)
                          + ' +' + (e.scrollWidth - e.clientWidth) + 'px')""")
                    if inner:
                        check(False, f"D-12 {width}px {route}: content cut, sideways scroll inside {inner[:3]}")
                if width == 360 and route in ("/", "/practice", "/settings", "/timing-test", "/checks"):
                    shot(f"9_narrow360{route.replace('/', '_') or '_home'}")
        browser.close()

    # expected refusals of this walk: the incomplete decisions (2) and the .txt upload (1); the app
    # logs each handled API refusal to the console as well
    expected_4xx = ("/reviews -> 422", "/api/imports -> 422")
    n_422 = sum(1 for f in failed if f.endswith(expected_4xx))
    check(n_422 == 3, f"expected 3 refusals (2 decisions + 1 upload), saw {n_422}")
    problems += [f"console: {e}" for e in console_errors if "422" not in e]
    problems += [f"request failed: {f}" for f in failed if "ERR_ABORTED" not in f and not f.endswith(expected_4xx)]
    return problems, info


def run(shots: Path | None, worktree: bool = False, ref: str = "HEAD") -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="qa_final_walk_"))
    real_before = {f: snapshot(PROJECT_ROOT / f) for f in REAL_FOLDERS}
    data_before = {k: snapshot(PROJECT_ROOT / "data" / k) for k in ("reference", "test", "imported")}
    code_root = PROJECT_ROOT if worktree else archive_head(tmp, ref)
    sc = scratch(tmp, code_root)
    sc["imports"] = tmp / "imports"
    sc["imports"].mkdir()
    os.environ["AEGIS_IMPORTS_DIR"] = str(sc["imports"])
    port = free_port()
    assert port not in (8501, 8502)
    server = Server(code_root, sc, port, tmp / "server.log")
    try:
        server.start()
        print(f"server: {server.base} (PID {server.proc.pid}), ref: {'worktree' if worktree else ref}")
        problems, info = walk(server.base, sc, shots)
    finally:
        server.stop()
        os.environ.pop("AEGIS_IMPORTS_DIR", None)
    for line in info:
        print("INFO:", line)
    log = (tmp / "server.log").read_text(encoding="utf-8", errors="replace")
    if "Traceback" in log:
        problems.append(f"server log contains a traceback: {tmp / 'server.log'}")
    for f in REAL_FOLDERS:
        problems += real_changes(f, real_before[f], snapshot(PROJECT_ROOT / f))
    for k, v in data_before.items():
        if snapshot(PROJECT_ROOT / "data" / k) != v:
            problems.append(f"the real data/{k}/ was changed")
    shutil.rmtree(tmp, ignore_errors=True)
    return problems


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--shots", type=Path, default=None)
    ap.add_argument("--worktree", action="store_true")
    ap.add_argument("--ref", default=DEFAULT_REF)
    a = ap.parse_args()
    ok, why = playwright_and_edge_available()
    if not ok:
        print(f"SKIPPED: {why}")
        raise SystemExit(0)
    if a.shots:
        a.shots.mkdir(parents=True, exist_ok=True)
    found = run(a.shots, a.worktree, a.ref)
    for pr in found:
        print("FAIL:", pr)
    print("Final UI walk:", "PASS" if not found else f"FAIL ({len(found)} problems)")
    raise SystemExit(0 if not found else 1)
