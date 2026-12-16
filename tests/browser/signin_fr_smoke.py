"""Browser smoke: sign-in (D-065), French (D-066), M5 screens (D-067). OPTIONAL, owner: qa-tester.

    .venv\\Scripts\\python tests\\browser\\signin_fr_smoke.py [--ref <commit>] [--shots <folder>]

Served from a ``git archive`` copy (no data/sealed), scratch runs (3 official runs) and settings, free
port (never 8000/8501/8502/8610/8611), stopped by PID. Checks:
1. sign-in gate: any page -> /sign-in?next=<page>; after sign-in back to that page; ?next= never leaves
   the site (//evil, https://evil, /\\evil, javascript:, tab tricks); sign out -> back to the sign-in page;
2. an address with HTML in it is shown as text in the top bar (no script runs);
3. every form on every page (each decision choice, Control owner settings, own-file import, lock form,
   timing set-up, replay, close review): no field asks for a name / ID / email / approved by, except
   "Who will follow up?" (D-068);
4. French on every page: no English sentence left in the interface outside engine texts (lang="en",
   tagged "Texte d'origine (anglais)"), codes and official terms; "erreur" never names an alert; no
   sideways scroll at 1280 and 390 px;
5. M5 alert of a new v1.1 check: label, "For info" badge, "What moved this quarter" table, EN and FR,
   1280 and 390 px, nothing cut.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from b1_smoke import ROUTES, free_port, get_json, playwright_and_edge_available  # noqa: E402
from b6_smoke import DEFAULT_REF, PROJECT_ROOT, REAL_FOLDERS, Server, archive_head, real_changes, scratch, snapshot  # noqa: E402
from signin_helper import sign_in  # noqa: E402

TEST_ID = "RUN-20261214-152922-test-592b"
REF_ID = "RUN-20261214-152919-reference-539c"
EMAIL = "qa.fr@example.com"
FORBIDDEN_PORTS = (8000, 8501, 8502, 8610, 8611)
PERSON = re.compile(r"(e-?mail|courriel|your name|votre nom|name or id|nom ou id|reviewer (id|name)|approved by|approuvé par|"
                    r"requested by|demandé par|closed by|run by|who are you|qui êtes|\bwho\b(?! will follow)|"
                    r"(^|[-_])by($|[-_ ])|reviewer_id|rt-who|chg-approved)", re.I)
ALLOWED_FIELDS = {"f-follow_up_owner"}
# official terms (shown in English on purpose, words.ts "official") and the practice kinds of mistake
_WORDS = (PROJECT_ROOT / "web" / "src" / "lib" / "words.ts").read_text(encoding="utf-8")
OFFICIAL = set(re.findall(r'official:\s*"([^"]+)"', _WORDS))
EN_WORDS = re.compile(r"\b(the|and|your|with|this|that|for|from|was|were|are|is|has|have|will|not|of|to|check|checks|"
                      r"alert|alerts|decision|decisions|settings|open|start|save|download|see|show|back|next|run|runs|"
                      r"found|missing|ready|done|waiting|please|only|here|there|what|which|when|why|how)\b", re.I)


def walk(base: str, shots: Path | None) -> tuple[list[str], list[str]]:
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    info: list[str] = []
    console: list[str] = []
    dialogs: list[str] = []

    def check(cond, msg):
        if not cond:
            problems.append(msg)

    def shot(page, name):
        if shots:
            page.screenshot(path=str(shots / f"sfr_{name}.png"), full_page=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)

        def new_ctx(width=1280, lang=None):
            c = browser.new_context(viewport={"width": width, "height": 900})
            if lang:
                c.add_init_script(f"window.localStorage.setItem('aegis_lang', '{lang}');")
            return c

        def watch(page):
            page.on("console", lambda m: console.append(f"{m.type}: {m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: console.append(f"pageerror: {e}"))
            page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))

        # ---- 1. sign-in gate, return, open redirect, sign out
        from signin_helper import ensure_account
        ensure_account(EMAIL)  # V2 (D-078): only an account an administrator added can sign in by email
        ctx = new_ctx()
        page = ctx.new_page()
        watch(page)
        page.goto(base + "/practice?x=1", wait_until="networkidle")
        check("/sign-in" in page.url and "next=" in page.url, f"gate: not sent to sign-in ({page.url})")
        check(page.locator("main").count() == 1 and page.locator("nav[aria-label='Main menu']").count() == 0,
              "gate: the app menu is shown before sign-in")
        page.locator("#signin-email").fill("not an email")
        page.locator("main button[type='submit']").click()
        page.locator("#signin-error").wait_for(state="visible", timeout=10000)
        page.locator("#signin-email").fill(EMAIL)
        page.locator("main button[type='submit']").click()
        page.wait_for_url(lambda u: "/practice" in u, timeout=15000)
        check("x=1" in page.url, f"gate: query of the page asked for lost ({page.url})")
        check(EMAIL in page.locator("header").first.inner_text(), "top bar: email not shown")
        shot(page, "1_after_signin")
        # sign out (menu in the top bar)
        page.locator("header button", has_text=EMAIL).first.click()
        page.get_by_role("menuitem", name="Sign out").or_(page.get_by_role("button", name="Sign out")).first.click()
        page.wait_for_url(lambda u: "/sign-in" in u, timeout=15000)
        who = ctx.request.get(base + "/api/identity").json()
        check(who == {"signed_in": False, "email": None}, f"sign out: still signed in {who}")
        page.goto(base + "/alerts", wait_until="networkidle")
        check("/sign-in" in page.url, "sign out: pages still open")
        for nxt in ("//evil.example/x", "https://evil.example/", "/%5Cevil.example", "/%5C%5Cevil.example",
                    "javascript:alert(1)", "/%09/evil.example", "%2F%2Fevil.example", "/sign-in?next=//evil.example",
                    "http:evil.example"):
            c2 = new_ctx()
            pg = c2.new_page()
            watch(pg)
            pg.goto(base + "/sign-in?next=" + nxt, wait_until="networkidle")
            pg.locator("#signin-email").fill(EMAIL)
            pg.locator("main button[type='submit']").click()
            time.sleep(1.5)
            check(pg.url.startswith(base), f"open redirect: next={nxt} -> {pg.url}")
            check("evil" not in pg.url.split("?")[0], f"open redirect: next={nxt} -> {pg.url}")
            c2.close()

        # ---- 2. HTML in the address: refused at sign-in since the D-21 fix (plain ASCII work emails only),
        #         the plain message is shown and nothing from the address is rendered as HTML
        c3 = new_ctx()
        evil = "<img/src=x/onerror=alert(document.domain)>qa@x.io"
        res = c3.request.post(base + "/api/identity", data={"email": evil})
        check(res.status in (403, 422), f"injection: HTML address accepted at sign-in ({res.status})")
        pg = c3.new_page()
        watch(pg)
        pg.goto(base + "/sign-in?next=/alerts", wait_until="networkidle")
        pg.locator("#signin-email").fill(evil)
        pg.locator("main button[type='submit']").click()
        time.sleep(1.5)
        check("/sign-in" in pg.url, f"injection: HTML address let the person in ({pg.url})")
        check(pg.locator("img[src='x']").count() == 0, "injection: <img> from the address rendered as HTML")
        who = c3.request.get(base + "/api/identity").json()
        check(who == {"signed_in": False, "email": None}, f"injection: signed in as {who}")
        c3.close()

        # ---- 3. forms on every page: nobody is asked who they are
        ctx = new_ctx()
        sign_in(ctx, base, EMAIL)
        ctx.add_init_script(f"if (!localStorage.getItem('aegis.selectedRun')) localStorage.setItem('aegis.selectedRun', '{TEST_ID}');")
        page = ctx.new_page()
        watch(page)
        r = ctx.request.post(base + "/api/runs", data={"dataset": "test"})
        practice_run = None
        if r.status == 202:
            for _ in range(360):
                j = ctx.request.get(base + f"/api/jobs/{r.json()['job_id']}").json()
                if j["status"] != "RUNNING":
                    practice_run = j.get("run_id")
                    break
                time.sleep(0.5)
        check(practice_run is not None, "forms: practice check for the lock form did not run")

        fields_js = """() => [...document.querySelectorAll('input, textarea, select')].filter(e => e.offsetParent !== null
            && e.type !== 'hidden').map(e => {
              const lab = [...(e.labels || [])].map(l => l.innerText).join(' ');
              const by = (e.getAttribute('aria-labelledby') || '').split(' ').map(i => document.getElementById(i)?.innerText || '').join(' ');
              return {id: e.id, name: e.name || '', type: e.type || '', text: [lab, by, e.placeholder || '', e.getAttribute('aria-label') || ''].join(' | ')};
            })"""
        scanned = 0

        def scan(where: str):
            nonlocal scanned
            for f in page.evaluate(fields_js):
                scanned += 1
                if f["id"] in ALLOWED_FIELDS or f["type"] in ("radio", "checkbox"):
                    continue
                desc = f"{f['id']} {f['name']} {f['text']}"
                if f["type"] == "email" or PERSON.search(desc):
                    problems.append(f"forms {where}: a field asks who you are: {desc[:160]}")

        first_alert = get_json(f"{base}/api/runs/{TEST_ID}/alerts")["alerts"][1]["alert_id"]
        for route in list(ROUTES) + [f"/alerts/{quote(first_alert, safe='')}"]:
            page.goto(base + route, wait_until="networkidle")
            time.sleep(0.4)
            scan(route)
        page.goto(base + f"/decide/{quote(first_alert, safe='')}", wait_until="networkidle")
        page.get_by_role("button", name="Save my decision").wait_for(timeout=15000)
        for card in ("Real problem", "Normal movement", "False alarm", "Decide later"):
            page.locator("[role='radiogroup'] label").filter(has_text=card).click()
            time.sleep(0.3)
            scan(f"/decide [{card}]")
            if card == "Decide later":  # review rules: Deferred needs follow_up_owner (D-068 keeps it)
                check(page.locator("#f-follow_up_owner").count() == 1, "decide: 'Who will follow up?' missing (D-068)")
        page.goto(base + "/", wait_until="networkidle")
        page.locator("label", has_text="Your own file").first.click()
        time.sleep(0.4)
        scan("/ [own file]")
        check(page.locator("#role-select").count() == 0, "V2: the v1 role picker is still shown")
        page.goto(base + "/settings", wait_until="networkidle")
        page.locator("#chg-param").wait_for(timeout=10000)  # the account holds settings.request (V2 D-076)
        scan("/settings [analyst]")
        if practice_run:
            page.evaluate(f"localStorage.setItem('aegis.selectedRun', '{practice_run}')")
            page.goto(base + "/practice", wait_until="networkidle")
            page.get_by_role("button", name="Lock the results").wait_for(timeout=15000)
            scan("/practice [lock form]")
            page.evaluate(f"localStorage.setItem('aegis.selectedRun', '{TEST_ID}')")
        page.goto(base + "/timing-test", wait_until="networkidle")
        page.locator("label", has_text="Choose them myself").first.click()
        time.sleep(0.5)
        scan("/timing-test [own choice]")
        check(scanned > 60, f"forms: only {scanned} fields scanned")
        info.append(f"forms: {scanned} fields scanned")
        ctx.close()

        # ---- 4. French on every page
        fr_text_js = """() => {
          const out = [];
          const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          while (w.nextNode()) {
            const n = w.currentNode, el = n.parentElement, t = n.textContent.trim();
            if (!t || !el || el.closest('[lang="en"], code, kbd, script, style, svg, .mono, .font-mono, .auditor, [data-official]')) continue;
            if (!el.checkVisibility || !el.checkVisibility()) continue;
            out.push(t);
          }
          document.querySelectorAll('select option').forEach(o => { if (!o.closest('[lang="en"]')) out.push(o.textContent.trim()); });
          return out;
        }"""
        ctx = new_ctx(lang="fr")
        sign_in(ctx, base, EMAIL)
        ctx.add_init_script(f"if (!localStorage.getItem('aegis.selectedRun')) localStorage.setItem('aegis.selectedRun', '{TEST_ID}');")
        page = ctx.new_page()
        watch(page)
        english: dict[str, set] = {}
        erreur_bad: list[str] = []
        fr_routes = list(ROUTES) + [f"/alerts/{quote(first_alert, safe='')}", f"/decide/{quote(first_alert, safe='')}"]
        for width in (1280, 390):
            page.set_viewport_size({"width": width, "height": 900})
            for route in fr_routes:
                page.goto(base + route, wait_until="networkidle")
                time.sleep(0.6)
                check(page.evaluate("document.documentElement.lang") == "fr", f"FR {route}: <html lang> not fr")
                ov = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                check(ov <= 1, f"FR {width}px {route}: page scrolls sideways by {ov}px")
                if width == 1280:
                    for t in page.evaluate(fr_text_js):
                        if EN_WORDS.search(t) and t not in OFFICIAL and not re.fullmatch(r"[\w.+-]+@[\w.-]+", t):
                            english.setdefault(t[:120], set()).add(route)
                    body = page.locator("body").inner_text()
                    for mt in re.finditer(r"[^.!?\n]{0,60}\berreurs?\b[^.!?\n]{0,60}", body, re.I):
                        s = mt.group(0)
                        if not re.search(r"pas une erreur|erreurs? cachée|erreur par erreur|type d'erreur|"
                                         r"erreurs? exprès|des erreurs|personne n'y a caché|caché \d+ erreurs", s, re.I):
                            erreur_bad.append(f"{route}: {s.strip()}")
                if width == 390 and route in ("/", "/alerts", "/practice", "/settings"):
                    shot(page, f"4_fr390{route.replace('/', '_') or '_home'}")
        for t, rs in sorted(english.items()):
            problems.append(f"FR: English text left: {t!r} on {sorted(rs)[:3]}")
        problems += [f"FR: 'erreur' names something else than a hidden mistake: {x}" for x in sorted(set(erreur_bad))[:10]]
        ctx.close()

        # ---- 5. M5 alert of a new v1.1 check, EN and FR, 1280 and 390 px
        ctx = new_ctx()
        sign_in(ctx, base, EMAIL)
        r = ctx.request.post(base + "/api/runs", data={"dataset": "reference", "profile_version": "1.1"})
        m5_run = None
        if r.status == 202:
            for _ in range(360):
                j = ctx.request.get(base + f"/api/jobs/{r.json()['job_id']}").json()
                if j["status"] != "RUNNING":
                    m5_run = j.get("run_id")
                    break
                time.sleep(0.5)
        check(m5_run is not None, f"M5: v1.1 check did not run ({r.status})")
        ctx.close()
        if m5_run:
            alerts = get_json(f"{base}/api/runs/{m5_run}/alerts?limit=500")["alerts"]
            m5 = [a for a in alerts if a.get("reason_code") == "UNUSUAL_COMBINATION"]
            check(len(m5) == 4, f"M5: {len(m5)} M5 alerts in the new v1.1 check (expected 4)")
            for lang, label, table, badge in (("en", "Unusual mix of movements", "What moved this quarter", "For info"),
                                              ("fr", "Combinaison inhabituelle de mouvements", "Ce qui a bougé ce trimestre", None)):
                for width in (1280, 390):
                    c = new_ctx(width, lang)
                    sign_in(c, base, EMAIL)
                    c.add_init_script(f"localStorage.setItem('aegis.selectedRun', '{m5_run}');")
                    pg = c.new_page()
                    watch(pg)
                    pg.goto(base + f"/alerts/{quote(m5[0]['alert_id'], safe='')}", wait_until="networkidle")
                    try:
                        pg.locator("#m5-moves-title").wait_for(timeout=15000)
                    except Exception:  # noqa: BLE001
                        problems.append(f"M5 {lang} {width}px: movements table missing")
                    txt = " ".join(pg.locator("main").inner_text().split())
                    check(label in txt, f"M5 {lang} {width}px: label {label!r} missing")
                    check(table in txt, f"M5 {lang} {width}px: table title {table!r} missing")
                    if badge:
                        check(badge in txt, f"M5 {lang} {width}px: badge {badge!r} missing")
                    rows = pg.locator("table[aria-labelledby='m5-moves-title'] tbody tr").count()
                    check(rows == 4, f"M5 {lang} {width}px: {rows} movement rows (expected 4)")
                    ov = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                    check(ov <= 1, f"M5 {lang} {width}px: page scrolls sideways by {ov}px")
                    cut = pg.evaluate("""() => [...document.querySelectorAll('main *')].filter(e => {
                        const s = getComputedStyle(e); return (s.overflowX === 'auto' || s.overflowX === 'scroll')
                          && e.scrollWidth > e.clientWidth + 1 && e.offsetParent !== null && !e.querySelector('svg.recharts-surface'); }).length""")
                    check(cut == 0, f"M5 {lang} {width}px: {cut} element(s) scroll sideways inside the page")
                    shot(pg, f"5_m5_{lang}_{width}")
                    c.close()
        browser.close()

    # D-22 fixed (1124b28): next=/\evil or /<tab>/evil must no longer make the sign-in page throw
    problems += [f"D-22: console error {c}" for c in console if "replaceState" in c or "SecurityError" in c]
    # V2 (D-078): the refused HTML address of step 2 answers 403 "no access" (expected, logged by the browser)
    problems += [f"console: {c}" for c in console if "401" not in c and "422" not in c
                 and "replaceState" not in c and "SecurityError" not in c
                 and "status of 403" not in c and "POST /api/auth/login 403" not in c]
    problems += [f"a dialog opened (script ran?): {d}" for d in dialogs]
    return problems, info


def run(shots: Path | None, ref: str) -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="qa_signin_fr_"))
    real_before = {f: snapshot(PROJECT_ROOT / f) for f in REAL_FOLDERS}
    code_root = archive_head(tmp, ref)
    sc = scratch(tmp, code_root)
    sc["imports"] = tmp / "imports"
    sc["imports"].mkdir()
    os.environ["AEGIS_IMPORTS_DIR"] = str(sc["imports"])
    port = free_port()
    assert port not in FORBIDDEN_PORTS
    server = Server(code_root, sc, port, tmp / "server.log")
    try:
        server.start()
        print(f"server: {server.base} (PID {server.proc.pid}), ref: {ref}")
        problems, info = walk(server.base, shots)
    finally:
        server.stop()
        os.environ.pop("AEGIS_IMPORTS_DIR", None)
    for line in info:
        print("INFO:", line)
    if "Traceback" in (tmp / "server.log").read_text(encoding="utf-8", errors="replace"):
        problems.append(f"server log contains a traceback: {tmp / 'server.log'}")
    for f in REAL_FOLDERS:
        problems += real_changes(f, real_before[f], snapshot(PROJECT_ROOT / f))
    if not problems:
        shutil.rmtree(tmp, ignore_errors=True)
    return problems


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--shots", type=Path, default=None)
    ap.add_argument("--ref", default=DEFAULT_REF)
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
    print("Sign-in / French / M5 smoke:", "PASS" if not found else f"FAIL ({len(found)} problems)")
    raise SystemExit(0 if not found else 1)
