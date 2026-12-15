"""Browser smoke test of the React interface, batch B5 "Proof folder" (docs/05_UI_REDESIGN.md §6;
owner: qa-tester).

OPTIONAL – not collected by the normal ``python -m pytest -q`` run. Two ways to run it:

    .venv\\Scripts\\python tests\\browser\\b5_smoke.py [--root <project folder>] [--shots <folder>]
    .venv\\Scripts\\python -m pytest -q tests\\browser\\b5_smoke.py    (skips if Playwright/Edge missing)

What it does (temporary copy ``qa_b5_smoke_*`` of the two official runs, reference run selected,
server on a FREE port - never 8501/8502 - stopped by PID):
1. prepares proof folder version 2 through the API (one decision + close review);
2. /proof: completion 100 %, Complete, "What's inside" 10 items, version picker (2 latest, 1);
   picking version 1 puts ?version=1 in the address and shows Review "Not needed yet";
3. "Check the files": pass; then one file of the scratch copy is changed -> fail naming it; restored
   -> pass again;
4. "Run it again": live steps while running, then "Same results: 61 of 61 alerts identical";
5. "Open the report" opens report.html (new tab, 200, text/html); both zip downloads are valid zips
   with the right names and contents;
6. auditors section lists every manifest file with its fingerprint; no console error.
Never reads data/sealed/, never calls freeze/evaluate.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from b1_smoke import OFFICIAL_RUNS, Server, free_port, get_json, playwright_and_edge_available  # noqa: E402
from b4_smoke import post_json, snapshot  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REF_ID = "RUN-20261214-152919-reference-539c"


def walk(base: str, runs: Path, shots: Path | None) -> list[str]:
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    console_errors: list[str] = []
    failed: list[str] = []
    run_dir = runs / REF_ID

    def check(cond: bool, msg: str) -> None:
        if not cond:
            problems.append(msg)

    # 1. version 2 through the API
    first = get_json(f"{base}/api/runs/{REF_ID}/alerts")["alerts"][0]["alert_id"]
    code, _ = post_json(f"{base}/api/runs/{REF_ID}/reviews",
                        {"alert_id": first, "status": "Expected movement", "reviewer_id": "qa-b5",
                         "reason": "QA", "why_valid": "QA", "role": "reviewer"})
    check(code == 201, f"setup decision refused ({code})")
    code, closed = post_json(f"{base}/api/runs/{REF_ID}/close-review", {"closed_by": "qa-b5", "role": "reviewer"})
    check(code == 200 and closed.get("evidence_version") == 2, f"setup close review: {code} {closed}")
    manifest2 = json.loads((run_dir / "evidence_v2" / "manifest.json").read_text(encoding="utf-8"))
    v1_v2 = {k: snapshot(run_dir / f"evidence_v{k}") for k in (1, 2)}
    runs_before = {p.name for p in runs.iterdir()}

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
        from signin_helper import sign_in
        sign_in(ctx, base, "qa.smoke@example.com")  # D-065
        ctx.add_init_script(f"window.localStorage.setItem('aegis.selectedRun', '{REF_ID}');")
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
        page.on("requestfailed", lambda r: failed.append(f"{r.url} ({r.failure})"))
        page.on("response", lambda r: failed.append(f"{r.url} -> {r.status}") if r.status >= 400 else None)
        main = page.locator("main")

        def wait_text(t: str, timeout: int = 15000) -> bool:
            try:
                page.wait_for_function("t => document.querySelector('main').innerText.includes(t)", arg=t, timeout=timeout)
                return True
            except Exception:  # noqa: BLE001
                return False

        # ---- 2. view + version picker
        page.goto(base + "/proof", wait_until="networkidle")
        page.locator("main h1").first.wait_for(state="visible", timeout=15000)
        check(main.locator("h1").first.inner_text().strip() == "Proof folder", "proof: title")
        check(wait_text("What's inside"), "proof: 'What's inside' missing")
        ring = page.locator("svg[role='img'][aria-label^='Proof folder']")
        check(ring.count() == 1 and "100" in (ring.get_attribute("aria-label") or ""),
              f"proof: completion ring {ring.get_attribute('aria-label') if ring.count() else None}")
        inside = page.locator("section[aria-labelledby='inside-title'] li")
        check(inside.count() == 10, f"proof: {inside.count()} items in 'What's inside', expected 10")
        sel = page.locator("#version")
        opts = [o.strip() for o in sel.locator("option").all_inner_texts()] if sel.count() else []
        check(opts == ["Version 2 (latest)", "Version 1"], f"proof: version picker options {opts}")
        check(sel.count() == 1 and sel.input_value() == "2", "proof: latest version not selected by default")
        check("Version 2 was made when the review was closed" in main.inner_text(), "proof: v2 origin sentence missing")
        if shots:
            page.screenshot(path=str(shots / "b5_proof_v2.png"), full_page=True)
        sel.select_option("1")
        page.wait_for_url(lambda u: "version=1" in u, timeout=10000)
        check(wait_text("Version 1 was made at the end of the check"), "proof: picking version 1 did not show v1")
        check("Not needed yet" in main.inner_text(), "proof v1: Review should be 'Not needed yet' (no decision then)")
        sel.select_option("2")
        page.wait_for_function("() => !location.search.includes('version=')", timeout=10000)
        check(wait_text("Version 2 was made"), "proof: back to version 2 failed")

        # ---- 3. verify pass / fail / pass
        verify_btn = page.get_by_role("button", name="Check the files")
        verify_btn.click()
        check(wait_text("Every file matches its fingerprint"), "verify: pass message missing")
        n = manifest2["file_count"]
        check(f"{n} of {n} files unchanged" in main.inner_text(), f"verify: '{n} of {n} files unchanged' missing")
        victim = run_dir / "stage4_alerts.csv"
        original = victim.read_bytes()
        victim.write_bytes(original.replace(b"Medium", b"Low", 1))
        verify_btn.click()
        check(wait_text("Some files no longer match their fingerprint"), "verify: tampered copy not reported")
        check("stage4_alerts.csv" in page.locator("section[aria-labelledby='verify-title']").inner_text(),
              "verify: changed file not named")
        if shots:
            page.screenshot(path=str(shots / "b5_verify_tampered.png"), full_page=True)
        victim.write_bytes(original)
        verify_btn.click()
        try:
            page.wait_for_function(
                "() => document.querySelector(\"section[aria-labelledby='verify-title']\").innerText"
                ".includes('Every file matches')", timeout=15000)
        except Exception:  # noqa: BLE001
            problems.append("verify: restored copy not reported intact")

        # ---- 4. replay live
        check(page.locator("#replay-by").count() == 0, "replay: a name field is still asked (D-065)")
        page.get_by_role("button", name="Run it again").click()
        saw_running = False
        try:
            page.get_by_role("button", name="Running it again…").wait_for(timeout=5000)
            saw_running = True
        except Exception:  # noqa: BLE001
            pass
        replay_sec = page.locator("section[aria-labelledby='replay-title']")
        steps_seen = saw_running and replay_sec.locator("[aria-busy='true']").count() > 0
        check(saw_running, "replay: no running state shown")
        check(steps_seen, "replay: live steps not shown while running")
        try:
            page.wait_for_function(
                "() => document.querySelector(\"section[aria-labelledby='replay-title']\").innerText"
                ".includes('Same results')", timeout=180000)
        except Exception:  # noqa: BLE001
            problems.append(f"replay: no 'Same results' ({replay_sec.inner_text()[:300]})")
        rtext = replay_sec.inner_text()
        check("61 of 61 alerts identical" in rtext, f"replay: '61 of 61 alerts identical' missing: {rtext[:200]}")
        new_runs = {p.name for p in runs.iterdir()} - runs_before
        check(len(new_runs) == 1, f"replay: {len(new_runs)} new run folders")
        added = {x.name for x in run_dir.glob("replay_RUN-*.json")}
        check(all(f"replay_{n}.json" in added for n in new_runs), "replay: comparison file missing in the original folder")
        check(all(snapshot(run_dir / f"evidence_v{k}") == v1_v2[k] for k in (1, 2)), "replay changed evidence v1/v2")
        if shots:
            page.screenshot(path=str(shots / "b5_replay_done.png"), full_page=True)

        # ---- 5. report + downloads
        report = page.get_by_role("link", name="Open the report")
        check(report.count() == 1, "proof: 'Open the report' missing")
        if report.count():
            with ctx.expect_page(timeout=15000) as newp:
                report.click()
            tab = newp.value
            tab.wait_for_load_state()
            check(tab.url.endswith(f"/api/runs/{REF_ID}/files/evidence_v2/report.html"), f"report URL {tab.url}")
            check(REF_ID in tab.content(), "report: run ID not in the report page")
            resp = ctx.request.get(tab.url)
            check(resp.status == 200 and resp.headers.get("content-type", "").startswith("text/html"),
                  f"report answered {resp.status} {resp.headers.get('content-type')}")
            tab.close()
        for name, full in (("Download the proof folder", False), ("Download everything", True)):
            link = page.get_by_role("link", name=name)
            if not link.count():
                problems.append(f"proof: link '{name}' missing")
                continue
            with page.expect_download(timeout=30000) as dl:
                link.click()
            d = dl.value
            exp = f"{REF_ID}_evidence_v2{'_full' if full else ''}.zip"
            check(d.suggested_filename == exp, f"zip name {d.suggested_filename!r}, expected {exp!r}")
            data = Path(d.path()).read_bytes()
            try:
                zf = zipfile.ZipFile(io.BytesIO(data))
                bad = zf.testzip()
                names = zf.namelist()
                prefix = f"{REF_ID}_evidence_v2/"
                check(bad is None and all(x.startswith(prefix) for x in names), f"{exp}: bad zip entries")
                rel = {x[len(prefix):] for x in names}
                check("evidence_v2/manifest.json" in rel and "evidence_v2/report.html" in rel, f"{exp}: v2 files missing")
                if full:
                    paths = {f["path"] for f in manifest2["files"]}
                    check(paths <= rel, f"{exp}: manifest files missing: {sorted(paths - rel)[:3]}")
                else:
                    check(all(x.startswith("evidence_v2/") for x in rel), f"{exp}: files outside evidence_v2")
                for x in names[:50]:
                    check(zf.read(x) == (run_dir / x[len(prefix):]).read_bytes(), f"{exp}: {x} differs from disk")
            except zipfile.BadZipFile:
                problems.append(f"{exp}: not a zip")

        # ---- 6. auditors section
        page.get_by_text("For auditors: controls, files and fingerprints").click()
        aud = page.locator("details").inner_text()
        missing = [f["path"] for f in manifest2["files"] if f["path"] not in aud]
        check(not missing, f"auditors: files not listed: {missing[:3]}")
        check(any(f["sha256"][:12] in aud for f in manifest2["files"]), "auditors: fingerprints not shown")
        for cid in ("EV-01", "EV-02", "EV-03", "EV-04"):
            check(cid in aud, f"auditors: control {cid} missing")
        browser.close()

    problems += [f"console: {e}" for e in console_errors]
    problems += [f"request failed: {f}" for f in failed if "ERR_ABORTED" not in f]
    return problems


def run(root: Path, shots: Path | None) -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="qa_b5_smoke_"))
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


def test_FR_UI_06_b5_browser_smoke(tmp_path) -> None:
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
    print("B5 browser smoke:", "PASS" if not found else f"FAIL ({len(found)} problems)")
    raise SystemExit(0 if not found else 1)
