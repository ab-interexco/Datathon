"""Browser smoke test of the React interface, batch B6 (docs/05_UI_REDESIGN.md §6; owner: qa-tester).

OPTIONAL – not collected by the normal ``python -m pytest -q`` run. Two ways to run it:

    .venv\\Scripts\\python tests\\browser\\b6_smoke.py [--worktree] [--shots <folder>]
    .venv\\Scripts\\python -m pytest -q tests\\browser\\b6_smoke.py    (skips if Playwright/Edge missing)

Scratch set-up (all folders prefixed qa_b6_smoke_, removed at the end):
- the served code is a ``git archive HEAD`` copy (data/sealed excluded: never extracted, never read),
  so a rebuild of web/dist in the working tree during the test cannot change what is tested
  (``--worktree`` serves the working tree instead);
- AEGIS_RUNS_DIR = copy of every saved run; AEGIS_APP_SETTINGS = scratch file whose reviewer-time and
  governance storage are scratch folders; server on a FREE port (never 8501/8502), stopped by PID.
What it checks:
1. /practice, /checks, /timing-test, /trends, /settings: title + purpose sentence;
2. /practice on the official practice run copy: 11 of 11 and 23 of 82; a NEW practice run started
   through the API is locked in the browser ("Lock the results") up to the locked state – the
   compare button is only checked to be offered, it is NEVER clicked;
3. /checks: rows = API list, dataset / runs-again / search filters, Clear filters;
4. /timing-test: full 10-alert session (format A then B), results shown, API says complete;
5. /trends: the charts render (recharts SVG with bars / lines);
6. /settings: read-only for Reviewer, enabled for Control owner, a refused change shows the aegis
   message verbatim next to the field and writes nothing; on the git-archive copy only: a real change
   (v1.1, safety test, in use) then "Go back" to 1.0 (appended records, nothing overwritten);
7. no sideways page scroll at 360 / 390 / 1280 px on all 9 routes + /decide/<id> (D-08, D-09, D-10);
8. no console error, no failed request; the real runs/, config/, governance/, reviewer_time/ unchanged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from b1_smoke import ROUTES, free_port, get_json, playwright_and_edge_available  # noqa: E402
from b4_smoke import post_json  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REF_ID = "RUN-20261214-152919-reference-539c"
TEST_ID = "RUN-20261214-152922-test-592b"
EMAIL = "qa.b6@example.com"
REAL_FOLDERS = ["runs", "config", "governance", "reviewer_time", "users"]  # users/: V2 accounts, never touched
# the three official runs: the only runs copied into scratch folders and compared byte for byte
OFFICIAL_RUN_IDS = [REF_ID, TEST_ID, "RUN-20261214-152928-reference-7c3d"]
PAGES = {
    "/practice": ("Detection validation", "Their list is sealed: AEGIS searches without seeing it."),
    "/checks": ("All past checks", "Every check that was run, newest first"),
    "/timing-test": ("Reviewer timing test", "Measure how long a reviewer takes to decide"),
    "/trends": ("Trends over time", "How the number of things to check"),
    "/settings": ("Settings & changes", "The settings AEGIS uses today"),
}
REFUSED_MSG = "'detection.robust_z.threshold' already has the value 3.5: nothing to change."


def snapshot(folder: Path) -> dict[str, str]:
    if not folder.exists():
        return {}
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def _yaml(p: Path):
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def _dump(p: Path, data) -> Path:
    p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return p


QA_RUNNERS = ("qa", "governance-non-regression")


def _qa_named(path: Path) -> bool:
    """True if a new file names a qa person (reviewer, requester, runner) - i.e. a test wrote it."""
    import re
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return True
    return re.search(r'"(reviewer_id|requested_by|changed_by|approved_by|run_by|closed_by)"\s*:\s*"(qa|governance-non-regression)',
                     text, re.I) is not None


def real_changes(folder: str, before: dict[str, str], after: dict[str, str]) -> list[str]:
    """Changed / deleted files = problem; in runs/ only the official runs are compared byte for byte
    (users run checks on the live app meanwhile). New files: a problem unless they belong to a run
    folder started by someone else (run_by not starting with qa / governance-non-regression)."""
    keep = (lambda k: k.split("/")[0] in OFFICIAL_RUN_IDS) if folder == "runs" else (lambda k: True)
    out = [f"the real {folder}/{k} was changed or deleted" for k in before
           if keep(k) and after.get(k) != before[k]]
    for k in sorted(set(after) - set(before)):
        if folder == "runs" and "/" in k:
            ident = PROJECT_ROOT / "runs" / k.split("/")[0] / "run.json"
            try:
                by = str(json.loads(ident.read_text(encoding="utf-8")).get("run_by") or "")
            except (OSError, ValueError):
                by = ""
            if (by and not by.lower().startswith(QA_RUNNERS)) or k.split("/")[0] in OFFICIAL_RUN_IDS:
                continue  # a run of another user, not written by this test
        elif folder == "config" and not k.startswith(("profile_", "control_catalogue_")):
            continue  # a teammate's new settings file; a settings change by a test writes profile_/catalogue
        elif folder in ("reviewer_time", "governance") and not _qa_named(PROJECT_ROOT / folder / k):
            continue  # a session / change made by a user of the live app
        out.append(f"the real {folder}/{k} was added")
    return sorted(set(out))[:10]


# Which code the smokes serve: "WORKTREE" (default) = the files of the working tree that git tracks or would
# track (tracked + untracked, not ignored; so never users/, secrets.local.env, runs of users), or a git ref.
DEFAULT_REF = os.environ.get("QA_SMOKE_REF", "WORKTREE")


def _worktree_copy(root: Path) -> None:
    """Copy the working tree (tracked + untracked-not-ignored files) without data/sealed (skipped by path,
    never opened)."""
    out = subprocess.run(["git", "-C", str(PROJECT_ROOT), "ls-files", "-z", "--cached", "--others",
                          "--exclude-standard"], check=True, capture_output=True).stdout.decode("utf-8")
    for rel in sorted(set(x for x in out.split("\0") if x)):
        if rel.replace("\\", "/").startswith(("data/sealed", "users/")) or rel == "secrets.local.env":
            continue
        src = PROJECT_ROOT / rel
        if not src.is_file():  # deleted in the working tree
            continue
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)


def archive_head(dest: Path, ref: str = DEFAULT_REF, pin_profile: str | None = "1.0") -> Path:
    """git archive <ref> (or the working tree for "WORKTREE") -> dest/project, without data/sealed
    (excluded by pathspec / skipped by path, never extracted or read)."""
    root = dest / "project"
    root.mkdir()
    if ref == "WORKTREE":
        _worktree_copy(root)
    else:
        tar = dest / "head.tar"
        subprocess.run(["git", "-C", str(PROJECT_ROOT), "archive", "--format=tar", "-o", str(tar), ref,
                        "--", ".", ":(exclude)data/sealed"], check=True, capture_output=True)
        with tarfile.open(tar) as tf:
            tf.extractall(root, members=[m for m in tf.getmembers() if not m.name.startswith("data/sealed")],
                          filter="data")
        tar.unlink()
    if (root / "data" / "sealed").exists():
        shutil.rmtree(root / "data" / "sealed")  # defensive: delete without reading
    if (root / "governance").exists():
        # the committed governance/ is the team's state (which profile is active), not software: the copy
        # starts as a fresh install (app settings default profile active, empty change log)
        shutil.rmtree(root / "governance")
    if pin_profile:
        # the smokes' expectations (82 test alerts, 61 reference alerts) are for profile v1.0; the app settings
        # default may name another version (v1.1 since D-073), so the SCRATCH copy pins it explicitly
        app = root / "config" / "app_settings_v1.0.yaml"
        text = app.read_text(encoding="utf-8")
        pinned = re.sub(r"(?m)^default_profile:.*$", f"default_profile: config/profile_bis_credit_v{pin_profile}.yaml",
                        text, count=1)
        assert pinned.count(f"profile_bis_credit_v{pin_profile}.yaml") >= 1
        app.write_text(pinned, encoding="utf-8")
    return root


def scratch(tmp: Path, code_root: Path) -> dict:
    runs = tmp / "runs"
    runs.mkdir()
    for rid in OFFICIAL_RUN_IDS:  # never the whole runs/ folder: users add runs on the live app
        shutil.copytree(PROJECT_ROOT / "runs" / rid, runs / rid)
    rt = tmp / "reviewer_time"
    shutil.copytree(PROJECT_ROOT / "reviewer_time", rt)
    gov = tmp / "governance"
    gov.mkdir()
    cfg = tmp / "settings"
    cfg.mkdir()
    r = _yaml(code_root / "config" / "reviewer_time_test_v1.0.yaml")
    r["reviewer_time_test"]["storage_dir"] = str(rt)
    g = _yaml(code_root / "config" / "governance_v1.0.yaml")
    g["governance"]["storage_dir"] = str(gov)
    a = _yaml(code_root / "config" / "app_settings_v1.0.yaml")
    a["default_profile"] = "config/profile_bis_credit_v1.0.yaml"  # pinned (real default is v1.1 since D-073)
    for ds in a["datasets"].values():
        ds["file"], ds["meta"] = str(code_root / ds["file"]), str(code_root / ds["meta"])
    for k in ("default_profile", "catalogue", "evidence_checklist", "matching_rule"):
        a[k] = str(code_root / a[k])
    a["runs_dir"] = str(runs)
    a["reviewer_time_settings"] = str(_dump(cfg / "rt.yaml", r))
    a["governance_settings"] = str(_dump(cfg / "gov.yaml", g))
    return {"runs": runs, "rt": rt, "gov": gov, "app": _dump(cfg / "app.yaml", a)}


class Server:
    def __init__(self, root: Path, sc: dict, port: int, log_file: Path):
        self.root, self.sc, self.port, self.log_file = root, sc, port, log_file
        self.proc = None

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self, timeout: float = 60.0) -> None:
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env.update(AEGIS_RUNS_DIR=str(self.sc["runs"]), AEGIS_APP_SETTINGS=str(self.sc["app"]), PYTHONUNBUFFERED="1")
        self._log = open(self.log_file, "w", encoding="utf-8")
        self.proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1",
                                      "--port", str(self.port)], cwd=self.root, env=env,
                                     stdout=self._log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"server exited early, see {self.log_file}")
            try:
                if get_json(f"{self.base}/api/health", timeout=2).get("ok"):
                    return
            except OSError:
                time.sleep(0.4)
        raise RuntimeError("server did not start")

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


def start_practice_run(base: str) -> str | None:
    code, a = post_json(f"{base}/api/runs", {"dataset": "test", "run_by": "qa-b6-new"})
    if code != 202:
        return None
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        j = get_json(f"{base}/api/jobs/{a['job_id']}")
        if j["status"] != "RUNNING":
            return j.get("run_id") if j["status"] == "COMPLETED" else None
        time.sleep(0.5)
    return None


def walk(base: str, sc: dict, code_root: Path, shots: Path | None) -> list[str]:
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    console_errors: list[str] = []
    failed: list[str] = []
    info: list[str] = []

    def check(cond, msg: str) -> None:
        if not cond:
            problems.append(msg)

    new_run = start_practice_run(base)
    check(new_run is not None, "setup: new practice run did not complete")
    cfg_before = snapshot(code_root / "config")
    have = sorted(tuple(int(x) for x in f.stem.rsplit("_v", 1)[1].split("."))
                  for f in (code_root / "config").glob("profile_bis_credit_v*.yaml"))
    NEW_V = f"{have[-1][0]}.{have[-1][1] + 1}"  # next free settings version (v1.1 = M5 profile)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
        from signin_helper import sign_in
        sign_in(ctx, base, EMAIL)  # D-065: every record names this email
        ctx.add_init_script(f"if (!window.localStorage.getItem('aegis.selectedRun')) "
                            f"window.localStorage.setItem('aegis.selectedRun', '{TEST_ID}');")
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
        page.on("requestfailed", lambda r: failed.append(f"{r.url} ({r.failure})"))
        page.on("response", lambda r: failed.append(f"{r.url} -> {r.status}") if r.status >= 400 else None)
        main = page.locator("main")

        def wait_text(t: str, timeout: int = 15000, where: str = "main") -> bool:
            try:
                page.wait_for_function("([s, t]) => (document.querySelector(s)?.innerText || '').includes(t)",
                                       arg=[where, t], timeout=timeout)
                return True
            except Exception:  # noqa: BLE001
                return False

        def select_run(run_id: str) -> None:
            page.evaluate("id => window.localStorage.setItem('aegis.selectedRun', id)", run_id)

        def shot(name: str) -> None:
            if shots:
                page.screenshot(path=str(shots / f"b6_{name}.png"), full_page=True)

        # ---- 1. five pages: title + purpose
        for route, (title, purpose) in PAGES.items():
            page.goto(base + route, wait_until="networkidle")
            h1 = main.locator("h1").first
            h1.wait_for(state="visible", timeout=15000)
            check(h1.inner_text().strip() == title, f"{route}: title {h1.inner_text()!r}")
            ptxt = main.locator("h1 + p").first.inner_text() if main.locator("h1 + p").count() else ""
            check(purpose in ptxt, f"{route}: purpose sentence missing ({ptxt[:80]!r})")

        # ---- 2a. practice, evaluated official run copy
        select_run(TEST_ID)
        page.goto(base + "/practice", wait_until="networkidle")
        found = page.locator("[role=group][aria-label='Known issues found']")
        try:
            found.wait_for(state="visible", timeout=15000)
        except Exception:  # noqa: BLE001
            pass
        ftxt = " ".join(found.inner_text().split()) if found.count() else ""
        ptxt = page.locator("[role=group][aria-label='Precision']")
        ptxt = " ".join(ptxt.inner_text().split()) if ptxt.count() else ""
        rtxt = page.locator("[role=group][aria-label='Recall']")
        rtxt = " ".join(rtxt.inner_text().split()) if rtxt.count() else ""
        check("11 of 11" in ftxt, "practice: '11 of 11' not shown")
        check("None missed" in ftxt, "practice: 'None missed.' not shown")
        check("23 of 82" in ptxt, "practice: '23 of 82' not shown")
        check("recall 100" in rtxt.lower(), "practice: recall 100% auditor line missing")
        check("precision 28" in ptxt.lower(), "practice: precision 28.05% auditor line missing")
        check("Result by kind of issue" in main.inner_text(), "practice: 'Result by kind of issue' table missing")
        check(page.get_by_role("button", name="Lock the results").count() == 0
              and page.get_by_role("button", name="Compare with the sealed list").count() == 0,
              "practice: lock/compare offered on an already compared run")
        shot("practice_evaluated")

        # ---- 2b. lock flow on a new practice run (compare is NEVER clicked)
        if new_run:
            select_run(new_run)
            page.goto(base + "/practice", wait_until="networkidle")
            btn = page.get_by_role("button", name="Lock the results")
            try:
                btn.wait_for(state="visible", timeout=15000)
                check(page.locator("#lock-by").count() == 0, "lock: a name field is still asked (D-065)")
                btn.click()
                check(wait_text("The results were locked"), "lock: locked chip not shown")
                cmp = page.get_by_role("button", name="Compare with the sealed list")
                cmp.wait_for(state="visible", timeout=10000)
                check(cmp.is_enabled(), "lock: compare button not enabled after locking")
                check(EMAIL in main.inner_text(), "lock: locked-by email not shown")
            except Exception as exc:  # noqa: BLE001
                problems.append(f"lock flow: {exc}")
            fr = sc["runs"] / new_run / "frozen.json"
            check(fr.is_file() and json.loads(fr.read_text(encoding="utf-8"))["frozen_by"] == EMAIL,
                  "lock: frozen.json not written by the browser action")
            check(not (sc["runs"] / new_run / "evaluation.json").exists(), "lock: evaluation.json exists (must not)")
            shot("practice_locked")
            select_run(TEST_ID)

        # ---- 3. all past checks
        page.goto(base + "/checks", wait_until="networkidle")
        rows = page.locator("table tbody tr")

        def count_rows(expected: int, what: str) -> None:
            try:
                page.wait_for_function("n => document.querySelectorAll('main table tbody tr').length === n",
                                       arg=expected, timeout=10000)
            except Exception:  # noqa: BLE001
                problems.append(f"checks {what}: {rows.count()} rows, expected {expected}")

        allr = get_json(f"{base}/api/runs")
        count_rows(len(allr), "all")
        page.locator("#checks-dataset").select_option("test")
        page.wait_for_url(lambda u: "dataset=test" in u, timeout=10000)
        count_rows(len(get_json(f"{base}/api/runs?dataset=test")), "dataset=test")
        page.locator("#checks-dataset").select_option("")
        count_rows(len(allr), "dataset reset")
        page.locator("#checks-replays").select_option("only")
        count_rows(len(get_json(f"{base}/api/runs?replays=only")), "replays=only")
        page.locator("#checks-replays").select_option("")
        count_rows(len(allr), "replays reset")
        page.locator("#checks-q").fill("592b")
        count_rows(1, "search 592b")
        check(TEST_ID in main.inner_text(), "checks: searched run not listed")
        page.get_by_role("button", name="Clear filters").first.click()
        count_rows(len(allr), "after clear")
        shot("checks")
        page.get_by_role("button", name="Open the check of").first.click()
        page.wait_for_url(base + "/", timeout=10000)
        sel = page.evaluate("window.localStorage.getItem('aegis.selectedRun')")
        check(sel == allr[0]["run_id"], f"checks: Open did not select the newest run ({sel})")
        select_run(TEST_ID)

        # ---- 4. timing test, full 10-alert session
        page.goto(base + "/timing-test", wait_until="networkidle")
        n_sessions = len(get_json(f"{base}/api/reviewer-time/sessions"))
        try:
            page.locator("#rt-run").wait_for(state="visible", timeout=15000)
            page.locator("#rt-run").select_option(TEST_ID)
            page.locator("#rt-n").fill("10")
            check(page.locator("#rt-who").count() == 0, "timing: a name field is still asked (D-065)")
            page.locator("input[name='rt-order'][value='AB']").check()
            page.locator("input[name='rt-label'][value='rehearsal']").check()
            page.get_by_role("button", name="Set up and begin").click()
            page.wait_for_url(lambda u: "session=" in u, timeout=15000)
            sid = page.url.split("session=")[1].split("&")[0]
            for fmt_i in range(2):
                page.locator("section[aria-labelledby='ready-title'] button").click()
                for i in range(10):
                    sec = page.locator("section[aria-labelledby='alert-title']")
                    try:
                        page.wait_for_function(
                            "t => (document.querySelector(\"section[aria-labelledby='alert-title']\")?.innerText||'')"
                            ".includes(t)", arg=f"alert {i + 1} of 10", timeout=15000)
                    except Exception:  # noqa: BLE001
                        problems.append(f"timing: format {fmt_i + 1} alert {i + 1} not shown")
                        break
                    check(sec.locator("[role='timer']").count() == 1, "timing: timer missing")
                    if fmt_i == 0 and i == 0:
                        shot("timing_alert_A")
                    time.sleep(0.25)
                    sec.locator("fieldset button").nth(i % 4).click()
            check(wait_text("Results of this session", 20000), "timing: results not shown after 20 decisions")
            res_txt = main.inner_text()
            check("Typical time with format A" in res_txt and "Typical time with format B" in res_txt,
                  "timing: median per format missing")
            check("REHEARSAL" in res_txt, "timing: rehearsal label missing")
            shot("timing_results")
            g = get_json(f"{base}/api/reviewer-time/sessions/{sid}")
            check(g["progress"] == {"A": 10, "B": 10}, f"timing: API progress {g['progress']}")
            check(g["session"]["reviewer_id"] == EMAIL and g["session"]["n_alerts"] == 10,
                  "timing: session fields")
            check(all(d["seconds"] > 0 for d in g["latest"]), "timing: a decision has 0 seconds")
            check(len(get_json(f"{base}/api/reviewer-time/sessions")) == n_sessions + 1, "timing: session count")
            res = get_json(f"{base}/api/reviewer-time/sessions/{sid}/results")
            check(res["decisions"] == 20 and res["pairs_compared"] == 10, "timing: results counts")
            md = main.locator("a[href$='results.md']")
            check(md.count() >= 1, "timing: Markdown download link missing")
        except Exception as exc:  # noqa: BLE001
            problems.append(f"timing test flow: {exc}")

        # ---- 5. trends
        page.goto(base + "/trends", wait_until="networkidle")
        try:
            page.locator(".recharts-surface").first.wait_for(state="visible", timeout=15000)
        except Exception:  # noqa: BLE001
            pass
        n_svg = page.locator(".recharts-surface").count()
        check(n_svg >= 3, f"trends: {n_svg} charts rendered, expected >= 3")
        check(page.locator(".recharts-bar-rectangle").count() > 0, "trends: no bars drawn")
        check(page.locator(".recharts-line-curve").count() > 0, "trends: no line drawn")
        check("See the numbers" in main.inner_text(), "trends: 'See the numbers' table missing")
        shot("trends")

        # ---- 6. settings (V2 D-076): read-only for a viewer; change asked by EMAIL (analyst), approved by
        #         ANOTHER person (four-eyes), refused change verbatim, roll back by an approver
        check(page.locator("#role-select").count() == 0, "settings: the v1 role picker is still shown")
        vctx = browser.new_context(viewport={"width": 1280, "height": 900})
        sign_in(vctx, base, "qa.b6viewer@example.com", roles=["viewer"])
        vpage = vctx.new_page()
        vpage.goto(base + "/settings", wait_until="networkidle")
        vpage.locator("main h1").first.wait_for(timeout=10000)
        time.sleep(1)
        vmain = vpage.locator("main").inner_text()
        check("This part is read-only for you." in vmain, "settings: read-only note for a viewer missing")
        check(vpage.locator("#chg-param").count() == 0 and vpage.locator("#rb-version").count() == 0,
              "settings: change/roll-back form usable by a viewer")
        r = vctx.request.post(base + "/api/changes", data={"param": "detection.robust_z.threshold", "value": "4.0",
                                                            "reason": "viewer try"})
        check(r.status == 403, f"settings: the API accepted a viewer's change request ({r.status})")
        vctx.close()
        page.goto(base + "/settings", wait_until="networkidle")
        page.locator("main h1").first.wait_for(timeout=10000)
        check(wait_text("DT-01") and wait_text("EV-04"), "settings: control list missing")
        try:
            page.locator("#chg-param").wait_for(state="visible", timeout=10000)
            check(page.locator("#chg-param").is_enabled(), "settings: change form disabled for an analyst")
            check(page.locator("#rb-version").count() == 1, "settings: roll-back form missing for an approver")
            check(page.locator("#chg-by").count() == 0 and page.locator("#chg-approved").count() == 0
                  and page.locator("#rb-by").count() == 0, "settings: a name / approved-by field is still asked (D-065)")
            check(wait_text("Four-eyes rule"), "settings: four-eyes note missing")
            page.locator("#chg-param").select_option("detection.robust_z.threshold")
            page.locator("#chg-value").fill("3.5")
            page.locator("#chg-reason").fill("QA B6 refused change")
            page.get_by_role("button", name="Ask for this change").click()
            page.locator("#chg-value-error").wait_for(state="visible", timeout=30000)
            got = page.locator("#chg-value-error").inner_text().strip()
            check(got == REFUSED_MSG, f"settings: refused message not verbatim: {got!r}")
            shot("settings_refused")
        except Exception as exc:  # noqa: BLE001
            problems.append(f"settings flow: {exc}")
        check(snapshot(sc["gov"]) == {}, "settings: refused change wrote governance files")
        check(snapshot(code_root / "config") == cfg_before, "settings: config/ changed by a refused change")
        if code_root != PROJECT_ROOT:  # success + roll back only on the scratch copy (writes its config/)
            approver = "qa.b6approver@example.com"
            try:
                page.locator("#chg-param").select_option("detection.robust_z.threshold")
                page.locator("#chg-value").fill("4.0")
                page.locator("#chg-reason").fill("QA B6 browser change")
                page.get_by_role("button", name="Ask for this change").click()
                check(wait_text("saved, not in use", 120000), "settings: the requested change is not 'saved, not in use'")
                check(f"version 1.0 → {NEW_V}" in main.inner_text(), f"settings: version 1.0 -> {NEW_V} not shown")
                shot("settings_change_requested")
                # four-eyes: the requester cannot approve
                page.goto(base + "/settings", wait_until="networkidle")
                own_btn = page.get_by_role("button", name="Approve", exact=True)
                own_btn.first.wait_for(timeout=15000)
                check(own_btn.first.is_disabled(), "settings: the requester can approve their own change")
                check(wait_text("another approver must decide on it"), "settings: four-eyes reason not shown to the requester")
                cid = json.loads((sc["gov"] / "change_log.jsonl").read_text(encoding="utf-8").splitlines()[0])["change_id"]
                r = ctx.request.post(f"{base}/api/changes/{cid}/approve", data={"reason": "self"})
                check(r.status == 403, f"settings: API let the requester approve ({r.status})")
                # another person with the approver role approves in the browser
                actx = browser.new_context(viewport={"width": 1280, "height": 900})
                sign_in(actx, base, approver, roles=["approver"])
                apage = actx.new_page()
                apage.goto(base + "/settings", wait_until="networkidle")
                abtn = apage.get_by_role("button", name="Approve", exact=True)
                abtn.first.wait_for(timeout=15000)
                check(abtn.first.is_enabled(), "settings: Approve disabled for another approver")
                abtn.first.click()
                apage.locator(f"#appr-{cid}").fill("QA B6 four-eyes approval")
                apage.get_by_role("button", name="Approve and put in use").click()
                apage.wait_for_function("t => document.querySelector('main').innerText.includes(t)",
                                        arg=f"version {NEW_V} is now active", timeout=120000)
                shot("settings_change_approved")
                # roll back (one person with settings.approve)
                page.goto(base + "/settings", wait_until="networkidle")
                page.locator("#rb-version").wait_for(state="visible", timeout=15000)
                page.locator("#rb-version").select_option("1.0")
                page.locator("#rb-reason").fill("QA B6 roll back")
                page.locator("section[aria-labelledby='rollback-title'] button[type='submit']").click()
                check(wait_text("Version 1.0 is now active."), "settings: roll-back message missing")
                actx.close()
                log = (sc["gov"] / "change_log.jsonl").read_text(encoding="utf-8").splitlines()
                act = [json.loads(x) for x in (sc["gov"] / "active_profile.jsonl").read_text(encoding="utf-8").splitlines()]
                appr = [json.loads(x) for x in (sc["gov"] / "change_approvals.jsonl").read_text(encoding="utf-8").splitlines()]
                rec = json.loads(log[0])
                check(len(log) == 1 and rec["new_version"] == NEW_V and rec["requested_by"] == EMAIL
                      and rec.get("approved_by") is None and rec.get("activated") is False,
                      f"settings: change log record {rec}")
                check([(x.get("decision"), x.get("by")) for x in appr] == [("approved", approver)],
                      f"settings: approvals {appr}")
                check([x["version"] for x in act] == [NEW_V, "1.0"] and act[0].get("set_by") == approver
                      and act[1].get("set_by") == EMAIL, f"settings: active records {act}")
                after = snapshot(code_root / "config")
                check({k: after.get(k) for k in cfg_before} == cfg_before
                      and sorted(set(after) - set(cfg_before)) == [f"profile_bis_credit_v{NEW_V}.yaml"],
                      f"settings: config/ not (only) extended with v{NEW_V}")
                shot("settings_rolled_back")
            except Exception as exc:  # noqa: BLE001
                problems.append(f"settings change/approval/roll-back flow: {exc}")

        # ---- 7. no sideways scroll, D-08 / D-09 / D-10
        first_alert = get_json(f"{base}/api/runs/{TEST_ID}/alerts")["alerts"][1]["alert_id"]
        routes = list(ROUTES) + [f"/decide/{first_alert}"]
        nav = page.locator("nav[aria-label='Main menu']")
        for width in (1280, 390, 360):
            page.set_viewport_size({"width": width, "height": 844})
            for route in routes:
                page.goto(base + route, wait_until="networkidle")
                time.sleep(0.6)
                ov = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                check(ov <= 1, f"{width}px {route}: page scrolls sideways by {ov}px")
                inner = page.evaluate("""() => [...document.querySelectorAll('main *')].filter(e => {
                    const s = getComputedStyle(e); return (s.overflowX === 'auto' || s.overflowX === 'scroll')
                      && e.scrollWidth > e.clientWidth + 1 && e.offsetParent !== null; })
                    .map(e => (e.querySelector('h2')?.innerText || e.tagName + '.' + (e.className||'').toString().slice(0,30))
                      + ' +' + (e.scrollWidth - e.clientWidth) + 'px')""")
                if inner and width < 768:
                    info.append(f"{width}px {route}: inner sideways scroll in {inner[:3]}")
                if route == "/alerts" and width < 768:  # D-08
                    cut = page.evaluate("""() => { const t = document.querySelector('main table');
                        if (!t) return null; let c = t.parentElement;
                        while (c && getComputedStyle(c).overflowX === 'visible') c = c.parentElement;
                        return c ? c.scrollWidth - c.clientWidth : 0; }""")
                    check(cut is not None and cut <= 1, f"D-08 {width}px /alerts: table needs {cut}px sideways scroll")
                    cur = nav.locator("a[aria-current='page']")  # D-10
                    if cur.count():
                        cb = cur.first.bounding_box()
                        check(cb is not None and cb["x"] >= -1 and cb["x"] + cb["width"] <= width + 1,
                              f"D-10 {width}px /alerts: current menu item not in view ({cb})")
                if width == 360 and route in ("/practice", "/timing-test", "/settings", "/checks", "/trends"):
                    shot(f"narrow360{route.replace('/', '_')}")
        browser.close()

    for line in info:
        print("INFO:", line)
    problems += [f"console: {e}" for e in console_errors]
    problems += [f"request failed: {f}" for f in failed if "ERR_ABORTED" not in f]
    return problems


def run(shots: Path | None, worktree: bool = False, ref: str = "HEAD") -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="qa_b6_smoke_"))
    real_before = {f: snapshot(PROJECT_ROOT / f) for f in REAL_FOLDERS}
    code_root = PROJECT_ROOT if worktree else archive_head(tmp, ref)
    sc = scratch(tmp, code_root)
    port = free_port()
    assert port not in (8501, 8502)
    server = Server(code_root, sc, port, tmp / "server.log")
    try:
        server.start()
        print(f"server: {server.base} (PID {server.proc.pid}), ref: {'worktree' if worktree else ref}, code: {code_root}, runs copy: {sc['runs']}")
        problems = walk(server.base, sc, code_root, shots)
    finally:
        server.stop()
    log = (tmp / "server.log").read_text(encoding="utf-8", errors="replace")
    if "Traceback" in log:
        problems.append(f"server log contains a traceback: {tmp / 'server.log'}")
    for f in REAL_FOLDERS:
        problems += real_changes(f, real_before[f], snapshot(PROJECT_ROOT / f))
    shutil.rmtree(tmp, ignore_errors=True)
    return problems


def test_FR_UI_b6_browser_smoke(tmp_path) -> None:
    import pytest

    ok, why = playwright_and_edge_available()
    if not ok:
        pytest.skip(why)
    problems = run(tmp_path)
    assert problems == [], "\n".join(problems)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--shots", type=Path, default=None, help="folder for screenshots")
    ap.add_argument("--worktree", action="store_true", help="serve the working tree instead of git HEAD")
    ap.add_argument("--ref", default=DEFAULT_REF, help="WORKTREE (default) or a git commit to serve")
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
    print("B6 browser smoke:", "PASS" if not found else f"FAIL ({len(found)} problems)")
    raise SystemExit(0 if not found else 1)
