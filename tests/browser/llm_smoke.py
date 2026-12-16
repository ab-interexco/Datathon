"""Browser + API smoke for D-084, the language-model opinion. Owner: qa-tester.

    .venv\\Scripts\\python tests\\browser\\llm_smoke.py [--shots DIR]

It uses a FAKE Ollama and a FAKE model service started here on a free local port. The real model is never
called. The keys are fake: MINISTRAL_MODEL_API_KEY = aegis_sk_QALLM..., AEGIS_MODEL_API_KEY = aegis_sk_QAMS...,
and the settings copy names a scratch secrets file. The server is a working-tree copy with scratch runs and
scratch accounts.

Checks:
1. reviewer, English, 1280 px, reference run: click "Ask the language model". After a reload the
   spinner is still shown (the question resumes). The answer appears: control DT-04, "Different control"
   or "Same control", and the invented example shown apart under "Example given by the model".
2. French, 390 px: the latest answer is shown with "Exemple donné par le modèle", and there is no
   sideways scroll.
3. practice (test) run (D-085, settings v1.3): the API answers 202, the job ends DONE and the answer is shown.
   viewer: the button is disabled and the API answers 403. Busy: a second question answers 409.
4. the fake received keep_alive and the LANGUAGE-MODEL key (never the model-service key) on /api/chat.
5. no "aegis_sk" in any API answer, run file, ZIP or server log; Verify intact; model_opinions.jsonl
   append-only with kind "llm"; stage4_alerts.json and the scores are unchanged.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import signin_helper  # noqa: E402,F401 - scratch accounts BEFORE the server starts
from b1_smoke import free_port, playwright_and_edge_available  # noqa: E402
from b6_smoke import PROJECT_ROOT, REAL_FOLDERS, REF_ID, Server, archive_head, real_changes, scratch, snapshot  # noqa: E402
from signin_helper import sign_in  # noqa: E402

TEST_ID = "RUN-20261214-152922-test-592b"
LLM_KEY = "aegis_sk_QALLM_fake_language_model_key_0000"
MS_KEY = "aegis_sk_QAMS_fake_model_service_key_00000"
FORBIDDEN = {8000, 8501, 8502, 8610, 8611}
EXAMPLE = "Exemple : en 2019, un pays fictif a vu son crédit bondir de 40 %."
PRACTICE = "The language model is not used on the practice data, so the practice result stays independent."
BUSY = "The language model is already answering a question. Please wait."
ANSWER = {"control_id": "DT-04", "control_name": "Divergence par rapport aux pairs", "stage": "Détection",
          "nature": "Détective",
          "explanation": "La variation s'écarte nettement de celle des pays comparables ce trimestre. " + EXAMPLE,
          "recommended_action": "Comparer avec les publications nationales et documenter la cause."}
IDS = ["DQ-01", "DT-01", "DT-02", "DT-03", "DT-04", "EX-01", "RV-01"]


class FakeOllama:
    def __init__(self, delay: float):
        self.calls: list[dict] = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, obj, code=200):
                b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                outer.calls.append({"m": "GET", "path": self.path, "key": self.headers.get("X-Api-Key")})
                if self.path.endswith("/api/tags"):
                    return self._send({"models": [{"name": "aegis-ministral:v2", "digest": "sha256:qafake"}]})
                if self.path.endswith("/models"):
                    return self._send({"controls": {"labels": IDS, "count": len(IDS)}})
                if self.path.endswith("/health"):
                    return self._send({"status": "ok"})
                self._send({"detail": "no"}, 404)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                outer.calls.append({"m": "POST", "path": self.path, "key": self.headers.get("X-Api-Key"), "body": body})
                if self.path.endswith("/api/chat"):
                    time.sleep(outer.delay)
                    return self._send({"model": "aegis-ministral:v2", "done": True,
                                       "message": {"role": "assistant", "content": json.dumps(ANSWER, ensure_ascii=False)}})
                self._send({"detail": "no"}, 404)

        self.delay = delay
        port = free_port()
        while port in FORBIDDEN:
            port = free_port()
        self.port = port
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def walk(base: str, sc: dict, fake: FakeOllama, shots: Path | None) -> tuple[list[str], list[str]]:
    from playwright.sync_api import sync_playwright

    problems, info, page_errors, bodies = [], [], [], []

    def check(c, m):
        if not c:
            problems.append(m)

    def shot(pg, name):
        if shots:
            pg.screenshot(path=str(shots / f"llm_{name}.png"), full_page=True)

    run = sc["runs"] / REF_ID
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in run.iterdir() if p.is_file()}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)

        def ctx(w=1280, lang="en", email="qa.llm@example.com", roles=None):
            c = browser.new_context(viewport={"width": w, "height": 900})
            c.add_init_script(f"window.localStorage.setItem('aegis_lang', '{lang}');")
            c.add_init_script(f"if (!sessionStorage.getItem('qa_run_set')) {{ localStorage.setItem('aegis.selectedRun', '{REF_ID}'); sessionStorage.setItem('qa_run_set', '1'); }}")
            sign_in(c, base, email, roles)
            return c

        def watch(pg):
            pg.on("pageerror", lambda e: page_errors.append(str(e)))

            def keep(r):
                if "/api/" in r.url:
                    try:
                        bodies.append((r.url, r.body()))
                    except Exception:  # noqa: BLE001
                        pass
            pg.on("response", keep)

        rc = ctx(roles=["reviewer"])
        alerts = rc.request.get(f"{base}/api/runs/{REF_ID}/alerts").json()["alerts"]
        aid = next(a["alert_id"] for a in alerts if a.get("country"))
        qa = quote(aid, safe="")
        scores = {a["alert_id"]: a.get("score") for a in alerts}
        pg = rc.new_page()
        watch(pg)
        pg.goto(f"{base}/alerts/{qa}", wait_until="networkidle")
        ask = pg.get_by_role("button", name="Ask the language model (about 40 s)")
        check(ask.count() == 1 and ask.is_enabled(), "EN: 'Ask the language model' button missing or disabled")
        ask.click()
        time.sleep(1.5)
        # busy: a second question while the first runs
        r = rc.request.post(f"{base}/api/runs/{REF_ID}/alerts/{qa}/model-opinion/llm")
        check(r.status == 409 and r.json().get("detail") == BUSY, f"busy: {r.status} {r.text()[:120]}")
        pg.reload(wait_until="networkidle")
        check(pg.get_by_text("Asking the language model…").count() >= 1, "reload: the spinner did not survive the reload")
        shot(pg, "1_spinner_after_reload")
        try:
            pg.get_by_text("DT-04").first.wait_for(timeout=60000)
        except Exception:  # noqa: BLE001
            problems.append("EN: no answer shown")
        summ = pg.get_by_text("What the model says and suggests")
        if summ.count():
            summ.first.click()
            time.sleep(0.5)
        txt = pg.locator("main").inner_text()
        check("Example given by the model" in txt, "EN: the invented example is not shown apart")
        check("Peer divergence" in txt, "EN: control name not shown in English")
        check("Different control from AEGIS" in txt or "Same control" in txt or "same control" in txt.lower(),
              "EN: agrees/different-from-AEGIS line missing")
        shot(pg, "2_answer_en")
        # FR 390
        fr = ctx(390, "fr")
        pf = fr.new_page()
        watch(pf)
        pf.goto(f"{base}/alerts/{qa}", wait_until="networkidle")
        try:
            pf.get_by_text("DT-04").first.wait_for(timeout=15000)
            for el in pf.locator("summary").all():
                if "modèle" in el.inner_text():
                    el.click()
            pf.get_by_text("Exemple donné par le modèle").first.wait_for(timeout=15000)
        except Exception:  # noqa: BLE001
            problems.append("FR: 'Exemple donné par le modèle' not shown")
        check("Divergence par rapport aux pairs" in pf.locator("main").inner_text(), "FR: control name not shown in French")
        check(pf.get_by_role("button", name="Interroger à nouveau le modèle de langage (environ 40 s)").count() == 1,
              "FR: 'Interroger à nouveau' button missing")
        sw = pf.evaluate("document.documentElement.scrollWidth")
        check(sw <= 391, f"FR 390: sideways scroll {sw}")
        shot(pf, "3_answer_fr_390")
        # practice run (D-085, settings v1.3): the language model answers there too
        talerts = rc.request.get(f"{base}/api/runs/{TEST_ID}/alerts").json()["alerts"]
        tid = quote(talerts[0]["alert_id"], safe="")
        n = len(fake.calls)
        r = rc.request.post(f"{base}/api/runs/{TEST_ID}/alerts/{tid}/model-opinion/llm")
        check(r.status == 202, f"practice: {r.status} {r.text()[:120]}")
        if r.status == 202:
            jid = r.json()["job_id"]
            for _ in range(120):
                st = rc.request.get(f"{base}/api/jobs/{jid}").json()
                if st.get("status") != "RUNNING":
                    break
                time.sleep(0.5)
            check(st.get("status") == "DONE", f"practice: job {st.get('status')}")
        check(any(c["path"].endswith("/api/chat") for c in fake.calls[n:]), "practice: the model was not called")
        pg.evaluate(f"localStorage.setItem('aegis.selectedRun', '{TEST_ID}')")
        pg.goto(f"{base}/alerts/{tid}", wait_until="networkidle")
        check(pg.get_by_text(PRACTICE).count() == 0, "practice: the old refusal text is still shown")
        try:
            pg.get_by_text("DT-04").first.wait_for(timeout=15000)
        except Exception:  # noqa: BLE001
            problems.append("practice: the answer is not shown on the screen")
        shot(pg, "4_practice_answer")
        # viewer
        vc = ctx(email="qa.llm.viewer@example.com", roles=["viewer"])
        r = vc.request.post(f"{base}/api/runs/{REF_ID}/alerts/{qa}/model-opinion/llm")
        check(r.status == 403, f"viewer: {r.status}")
        pv = vc.new_page()
        watch(pv)
        pv.goto(f"{base}/alerts/{qa}", wait_until="networkidle")
        b = pv.get_by_role("button", name="Ask the language model again (about 40 s)")
        b2 = pv.get_by_role("button", name="Ask the language model (about 40 s)")
        check(all(x.count() == 0 or x.is_disabled() for x in (b, b2)), "viewer: button enabled")
        # evidence and files
        for v in (1,):
            res = rc.request.post(f"{base}/api/runs/{REF_ID}/verify", data={"version": v}).json()
            check(res.get("intact") is True, f"verify v{v}: {res.get('intact')}")
        z = rc.request.get(f"{base}/api/runs/{REF_ID}/evidence/1/download?include=manifest")
        with zipfile.ZipFile(io.BytesIO(z.body())) as zf:
            check(not any(b"aegis_sk" in zf.read(x).lower() for x in zf.namelist()), "ZIP contains a key")
        for c in (rc, fr, vc):
            c.close()
        browser.close()
    for u, bd in bodies:
        check(b"aegis_sk" not in bd.lower(), f"answer contains a key: {u}")
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in run.iterdir() if p.is_file()}
    changed = sorted(k for k in before if after.get(k) != before[k])
    check(changed == [] or changed == ["model_opinions.jsonl"], f"run files changed: {changed}")
    new = sorted(set(after) - set(before))
    check(set(new) <= {"model_opinions.jsonl"}, f"new run files: {new}")
    lf = run / "model_opinions.jsonl"
    log = [json.loads(x) for x in lf.read_text(encoding="utf-8").splitlines() if x.strip()] if lf.is_file() else []
    check(any(x.get("kind") == "llm" for x in log), "model_opinions.jsonl: no llm entry "
          f"(logs found: {[str(q.relative_to(sc['runs'].parent)) for q in sc['runs'].parent.rglob('model_opinions.jsonl')]})")
    for f in sc["runs"].rglob("*"):
        if f.is_file():
            check(b"aegis_sk" not in f.read_bytes().lower(), f"run file contains a key: {f.name}")
    chats = [c for c in fake.calls if c["path"].endswith("/api/chat")]
    check(len(chats) == 2, f"/api/chat called {len(chats)} times (expected 2: reference + practice, D-085)")
    check(all(c["key"] == LLM_KEY for c in chats), "chat: not the language-model key")
    check(all(c["body"].get("keep_alive") for c in chats), "chat: keep_alive not sent")
    check(all(c["body"].get("stream") is False for c in chats), "chat: stream not false")
    # D-087: the English screen asks in English (system message = the English training prompt, from the
    # settings), a request without a language is French (no system message, as before)
    if len(chats) == 2:
        import yaml as _yaml_mod

        cfg = _yaml_mod.safe_load((PROJECT_ROOT / "config" / "model_service_settings_v1.4.yaml").read_text(encoding="utf-8"))
        en_prompt = cfg["model_service_settings"]["llm"]["languages"]["en"]["system_prompt"]
        m0, m1 = chats[0]["body"].get("messages") or [], chats[1]["body"].get("messages") or []
        check([m.get("role") for m in m0] == ["system", "user"] and m0[0].get("content") == en_prompt,
              f"D-087: the English screen did not send the English system prompt (roles {[m.get('role') for m in m0]})")
        check([m.get("role") for m in m1] == ["user"], "D-087: a request without a language carried a system message")
    info.append(f"fake calls: {sorted({c['path'] for c in fake.calls})}; answers checked {len(bodies)}")
    check(not page_errors, f"page errors: {page_errors[:2]}")
    del scores
    return problems, info


def run(shots: Path | None) -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="qa_llm_"))
    before = {f: snapshot(PROJECT_ROOT / f) for f in REAL_FOLDERS}
    server, fake, problems = None, None, []
    saved = {k: os.environ.get(k) for k in ("AEGIS_MODEL_SERVICE_URL", "AEGIS_MODEL_SERVICE_PREFIX", "AEGIS_MODEL_API_KEY",
                                            "MINISTRAL_MODEL_API_KEY", "AEGIS_MODEL_SERVICE_SETTINGS", "AEGIS_LLM_URL")}
    try:
        root = archive_head(tmp)
        sc = scratch(tmp, root)
        ms_file = root / "config" / "model_service_settings_v1.4.yaml"      # D-087 (v1.3 in an older archive)
        if not ms_file.is_file():
            ms_file = root / "config" / "model_service_settings_v1.3.yaml"
        ms = yaml.safe_load(ms_file.read_text(encoding="utf-8"))
        ms["model_service_settings"]["secrets_file"] = str(tmp / "qa_no_secrets.env")
        (tmp / "ms.yaml").write_text(yaml.safe_dump(ms, allow_unicode=True, sort_keys=False), encoding="utf-8")
        fake = FakeOllama(delay=8)
        os.environ.pop("AEGIS_LLM_URL", None)
        os.environ.update(AEGIS_MODEL_SERVICE_URL=f"http://127.0.0.1:{fake.port}", AEGIS_MODEL_SERVICE_PREFIX="/aegis",
                          AEGIS_MODEL_API_KEY=MS_KEY, MINISTRAL_MODEL_API_KEY=LLM_KEY,
                          AEGIS_MODEL_SERVICE_SETTINGS=str(tmp / "ms.yaml"))
        port = free_port()
        while port in FORBIDDEN or port == fake.port:
            port = free_port()
        server = Server(root, sc, port, tmp / "server.log")
        server.start()
        print(f"server PID {server.proc.pid} {server.base}; fake Ollama 127.0.0.1:{fake.port}")
        problems, info = walk(server.base, sc, fake, shots)
        server.stop()
        server = None
        for i in info:
            print("INFO", i)
        logt = (tmp / "server.log").read_text(encoding="utf-8", errors="replace").lower()
        if "aegis_sk" in logt:
            problems.append("server log contains a key")
        if "ia.blueseatra.com" in logt:
            problems.append("server log mentions the real service")
    finally:
        if server is not None:
            server.stop()
        if fake is not None:
            fake.close()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        for f in REAL_FOLDERS:
            ch = real_changes(f, before[f], snapshot(PROJECT_ROOT / f))
            if ch:
                problems.append(f"the real {f}/ changed: {ch[:3]}")
        shutil.rmtree(tmp, ignore_errors=True)
    return problems


def test_D084_llm_browser_smoke() -> None:
    import pytest

    if not playwright_and_edge_available():
        pytest.skip("playwright / Edge not available")
    assert run(None) == []


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", type=Path)
    a = ap.parse_args()
    if a.shots:
        a.shots.mkdir(parents=True, exist_ok=True)
    probs = run(a.shots)
    for pr in probs:
        print("PROBLEM", pr)
    print("LLM SMOKE", "PASS" if not probs else f"FAIL ({len(probs)})")
    sys.exit(1 if probs else 0)
