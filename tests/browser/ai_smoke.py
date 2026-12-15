"""Browser smoke: AI reviewer assistant (D-070, D-071). OPTIONAL, owner: qa-tester.

    .venv\\Scripts\\python tests\\browser\\ai_smoke.py [--ref <commit>] [--shots <folder>]

Served from a ``git archive`` copy (no data/sealed; committed governance/ removed = fresh install),
scratch runs (the 3 official runs only) and settings, a free port (never 8000/8501/8502/8610/8611),
stopped by PID. The Anthropic client is a FAKE (tests/browser/ai_fake_server.py); ANTHROPIC_BASE_URL
points at a closed local port; the key variable holds a fake "sk-ant-QAFAKE..." value and the AI
settings copy names a scratch secrets file, so the real secrets.local.env is never read.
Checks, in English and in French, at 390 px (and 1280 px for the Proof panel):
1. You decide: "Ask AI for a suggestion" -> the card "AI suggestion – you decide" (FR: "Suggestion de l'IA
   – vous décidez") with the suggested decision, the draft reason and what to check; no sideways scroll;
2. "Use this suggestion" pre-fills the decision and the reason but saves NOTHING (no POST /reviews, the
   decision file and the AI log unchanged); only "Save my decision" saves -> outcome accepted_unchanged;
3. "Ignore" on another alert -> outcome "rejected" sent, no decision saved;
4. Proof: the RV-03 panel "AI suggestions in this check" shows the numbers of the API;
5. close review -> new proof version lists ai_suggestions.jsonl; Verify intact; more AI calls; Verify
   still intact; no "sk-ant" in any answer, page, server log, run file or ZIP.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from b1_smoke import free_port, get_json, playwright_and_edge_available  # noqa: E402
from b6_smoke import PROJECT_ROOT, REAL_FOLDERS, archive_head, real_changes, scratch, snapshot  # noqa: E402
from signin_helper import sign_in  # noqa: E402

REF_ID = "RUN-20261214-152919-reference-539c"
EMAIL = "qa.ai@example.com"
FAKE_KEY = "sk-ant-QAFAKE-browser-not-a-real-key-0000"
KEY_RE = re.compile(rb"sk-ant", re.I)
FORBIDDEN_PORTS = (8000, 8501, 8502, 8610, 8611)
T = {
    "en": {"ask": "Ask AI for a suggestion", "card": "AI suggestion – you decide", "use": "Use this suggestion",
           "ignore": "Ignore", "save": "Save my decision", "rv03": "AI suggestions in this check"},
    "fr": {"ask": "Demander une suggestion à l'IA", "card": "Suggestion de l'IA – vous décidez",
           "use": "Utiliser cette suggestion", "ignore": "Ignorer", "save": "Enregistrer ma décision",
           "rv03": "Suggestions de l'IA dans cette vérification"},
}


class FakeAiServer:
    def __init__(self, root: Path, sc: dict, port: int, log_file: Path, ai_settings: Path):
        self.root, self.sc, self.port, self.log_file, self.ai_settings = root, sc, port, log_file, ai_settings
        self.proc = None

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self, timeout: float = 60.0) -> None:
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "AEGIS_PUBLIC_MODE")}
        env.update(AEGIS_RUNS_DIR=str(self.sc["runs"]), AEGIS_APP_SETTINGS=str(self.sc["app"]),
                   AEGIS_IMPORTS_DIR=str(self.sc["imports"]), AEGIS_AI_ASSIST_SETTINGS=str(self.ai_settings),
                   ANTHROPIC_API_KEY=FAKE_KEY, ANTHROPIC_BASE_URL="http://127.0.0.1:9",
                   PYTHONPATH=str(self.root), PYTHONUNBUFFERED="1")
        self._log = open(self.log_file, "w", encoding="utf-8")
        self.proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve().parent / "ai_fake_server.py"),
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


def _lines(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.is_file() else []


def walk(base: str, runs: Path, shots: Path | None) -> list[str]:
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    console: list[str] = []
    bodies: list[bytes] = []
    run_dir = runs / REF_ID
    reviews, ailog = run_dir / "reviews.jsonl", run_dir / "ai_suggestions.jsonl"
    ids = [a["alert_id"] for a in get_json(f"{base}/api/runs/{REF_ID}/alerts")["alerts"]]

    def check(cond: bool, msg: str) -> None:
        if not cond:
            problems.append(msg)

    def shot(pg, name: str) -> None:
        if shots:
            pg.screenshot(path=str(shots / f"{name}.png"), full_page=True)

    def sideways(pg) -> int:
        return pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")

    st = get_json(f"{base}/api/assist/status")
    check(st.get("available") is True and st.get("model") == "claude-opus-5-5", f"status: {st}")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        for n, lang in enumerate(("en", "fr")):
            t = T[lang]
            accept_id, ignore_id = ids[2 * n], ids[2 * n + 1]
            ctx = browser.new_context(viewport={"width": 390, "height": 844})
            sign_in(ctx, base, EMAIL)
            ctx.add_init_script(f"window.localStorage.setItem('aegis_lang', '{lang}');"
                                f"window.localStorage.setItem('aegis.selectedRun', '{REF_ID}');")
            posts: list[tuple[str, int]] = []
            page = ctx.new_page()
            page.on("console", lambda m: console.append(f"{lang}: {m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: console.append(f"{lang}: pageerror {e}"))
            page.on("response", lambda r: posts.append((r.url.split(base, 1)[-1], r.status))
                    if r.request.method == "POST" else None)

            # ---- 1. ask
            page.goto(base + f"/decide/{quote(accept_id, safe='')}", wait_until="networkidle")
            ask = page.get_by_role("button", name=t["ask"])
            check(ask.count() == 1, f"{lang}: no '{t['ask']}' button on You decide")
            ask.first.click()
            card = page.locator("[data-testid='ai-suggestion']")
            card.wait_for(timeout=30000)
            txt = card.inner_text()
            check(t["card"] in txt, f"{lang}: card title '{t['card']}' missing: {txt[:120]!r}")
            check("compare with the BIS release notes" in txt, f"{lang}: draft reason not shown")
            check("Read the BIS release notes for this quarter" in txt, f"{lang}: what to check not shown")
            check(sideways(page) <= 1, f"{lang} 390px: You decide with the AI card scrolls sideways")
            shot(page, f"ai_1_card_{lang}_390")

            # ---- 2. use -> pre-filled, nothing saved
            rev_before, log_before = reviews.read_bytes() if reviews.is_file() else b"", ailog.read_bytes()
            page.get_by_role("button", name=t["use"]).click()
            time.sleep(1.5)
            checked = page.locator("input[name='status']:checked")
            check(checked.count() == 1 and checked.first.get_attribute("value") == "Expected movement",
                  f"{lang}: 'Use this suggestion' did not choose the suggested decision")
            reason = page.locator("#f-reason")
            check(reason.count() == 1 and "known break in the series" in reason.input_value(),
                  f"{lang}: 'Use this suggestion' did not copy the draft reason")
            check(not any("/reviews" in u for u, _ in posts), f"{lang}: a decision was sent without Save: {posts}")
            check((reviews.read_bytes() if reviews.is_file() else b"") == rev_before,
                  f"{lang}: decisions file changed without Save")
            check(ailog.read_bytes() == log_before, f"{lang}: AI log changed on 'Use this suggestion'")
            shot(page, f"ai_2_prefilled_{lang}_390")
            page.locator("#f-why_valid").fill("QA browser check: known series break.")
            page.get_by_role("button", name=t["save"]).click()
            page.wait_for_timeout(2500)
            saved = [s for u, s in posts if u.endswith("/reviews")]
            check(saved == [201], f"{lang}: Save gave {saved}")
            outs = [r for r in _lines(ailog) if r.get("type") == "outcome" and r.get("alert_id") == accept_id]
            check([o["outcome"] for o in outs] == ["accepted_unchanged"] and outs[0]["by"] == EMAIL,
                  f"{lang}: derived outcome {outs}")

            # ---- 3. ignore
            page.goto(base + f"/decide/{quote(ignore_id, safe='')}", wait_until="networkidle")
            rev_before = reviews.read_bytes()
            page.get_by_role("button", name=t["ask"]).click()
            page.locator("[data-testid='ai-suggestion']").wait_for(timeout=30000)
            page.get_by_role("button", name=t["ignore"]).click()
            page.wait_for_timeout(1500)
            check(page.locator("[data-testid='ai-suggestion']").count() == 0, f"{lang}: card still shown after Ignore")
            outs = [r for r in _lines(ailog) if r.get("type") == "outcome" and r.get("alert_id") == ignore_id]
            check([o["outcome"] for o in outs] == ["rejected"], f"{lang}: Ignore outcome {outs}")
            check(any(u.endswith("/outcome") and s == 201 for u, s in posts), f"{lang}: no outcome sent {posts}")
            check(reviews.read_bytes() == rev_before, f"{lang}: Ignore saved a decision")

            # ---- 4. Proof: RV-03 panel, 390 and 1280 px
            summ = get_json(f"{base}/api/runs/{REF_ID}/assist/summary")
            for width in (390, 1280):
                page.set_viewport_size({"width": width, "height": 900})
                page.goto(base + "/proof", wait_until="networkidle")
                panel = page.locator("[data-testid='rv03']")
                check(panel.count() == 1, f"{lang} {width}px: RV-03 panel not on Proof")
                if panel.count():
                    ptxt = panel.inner_text()
                    check(t["rv03"] in ptxt, f"{lang}: RV-03 title missing {ptxt[:100]!r}")
                    for num in (summ["accepted_unchanged"], summ["decided_after_suggestion"], summ["suggestions"]):
                        check(str(num) in ptxt, f"{lang}: RV-03 panel lacks {num}: {ptxt!r}")
                    check("RV-03" in ptxt and summ["status"] in ptxt, f"{lang}: RV-03 code/status missing")
                check(sideways(page) <= 1, f"{lang} {width}px: Proof scrolls sideways")
                shot(page, f"ai_4_proof_{lang}_{width}")
            bodies.append(page.content().encode("utf-8"))
            bodies.append(json.dumps(page.evaluate("() => ({...localStorage})")).encode("utf-8"))
            if lang == "fr":
                # ---- 5. close review, verify, more AI calls, verify again, ZIP
                r = ctx.request.post(base + f"/api/runs/{REF_ID}/close-review", data={"role": "reviewer"})
                check(r.status == 200, f"close review {r.status}")
                bodies.append(r.body())
                latest = max(int(x.name.split("_v")[1]) for x in run_dir.glob("evidence_v*"))
                man = json.loads((run_dir / f"evidence_v{latest}" / "manifest.json").read_text(encoding="utf-8"))
                check(any(f.get("path") == "ai_suggestions.jsonl" for f in man["files"]), "manifest lacks the AI log")
                v = ctx.request.post(base + f"/api/runs/{REF_ID}/verify", data={}).json()
                check(v.get("intact") is True, f"verify after close: {v}")
                for aid in ids[4:6]:
                    rr = ctx.request.post(base + f"/api/runs/{REF_ID}/alerts/{quote(aid, safe='')}/suggest")
                    check(rr.status == 200, f"suggest after close {rr.status}")
                    bodies.append(rr.body())
                for ver in range(1, latest + 1):
                    v = ctx.request.post(base + f"/api/runs/{REF_ID}/verify", data={"version": ver}).json()
                    check(v.get("intact") is True, f"verify v{ver} after more AI calls: {v}")
                z = ctx.request.get(base + f"/api/runs/{REF_ID}/evidence/{latest}/download?include=manifest")
                check(z.status == 200, f"zip {z.status}")
                with zipfile.ZipFile(io.BytesIO(z.body())) as zf:
                    for name in zf.namelist():
                        check(not KEY_RE.search(zf.read(name)), f"'sk-ant' in ZIP member {name}")
                for path in ("assist/summary", "reviews", "evidence", "files/ai_suggestions.jsonl"):
                    bodies.append(ctx.request.get(base + f"/api/runs/{REF_ID}/{path}").body())
            bodies.append(ctx.request.get(base + "/api/assist/status").body())
            ctx.close()
        browser.close()

    for b in bodies:
        check(not KEY_RE.search(b), f"'sk-ant' in an answer or page: {b[:120]!r}")
    for f in run_dir.rglob("*"):
        if f.is_file():
            check(not KEY_RE.search(f.read_bytes()), f"'sk-ant' in run file {f.name}")
    problems += [f"console: {c}" for c in console]
    return problems


def run(shots: Path | None, ref: str) -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="qa_ai_smoke_"))
    real_before = {f: snapshot(PROJECT_ROOT / f) for f in REAL_FOLDERS}
    code_root = archive_head(tmp, ref)
    sc = scratch(tmp, code_root)
    sc["imports"] = tmp / "imports"
    sc["imports"].mkdir()
    import yaml

    doc = yaml.safe_load((code_root / "config" / "ai_assist_settings_v1.0.yaml").read_text(encoding="utf-8"))
    doc["ai_assist_settings"]["secrets_file"] = str(tmp / "qa_no_secrets.env")  # never the real file
    ai_settings = tmp / "settings" / "ai_qa.yaml"
    ai_settings.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    port = free_port()
    assert port not in FORBIDDEN_PORTS
    server = FakeAiServer(code_root, sc, port, tmp / "server.log", ai_settings)
    try:
        server.start()
        print(f"server: {server.base} (PID {server.proc.pid}), ref: {ref}")
        problems = walk(server.base, sc["runs"], shots)
    finally:
        server.stop()
    log_bytes = (tmp / "server.log").read_bytes()
    if b"Traceback" in log_bytes:
        problems.append(f"server log contains a traceback: {tmp / 'server.log'}")
    if KEY_RE.search(log_bytes):
        problems.append("'sk-ant' in the server log")
    if b"api.anthropic.com" in log_bytes or b"127.0.0.1:9" in log_bytes:
        problems.append("the server tried to reach the Anthropic API")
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
    print("AI assistant smoke:", "PASS" if not found else f"FAIL ({len(found)} problems)")
    raise SystemExit(0 if not found else 1)
