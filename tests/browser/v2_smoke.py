"""Browser smoke for V2 (D-074 ... D-080): accounts, roles and the experimental model opinion. Owner: qa-tester.

Run:  .venv\\Scripts\\python tests\\browser\\v2_smoke.py [--shots DIR]

Everything runs on a SCRATCH copy of the working tree (data/sealed, users/ and secrets.local.env skipped),
scratch runs/governance/reviewer_time, a scratch users folder with the REAL account rules (only
@societe-generale.fr; superadmin admin@societe-generale.fr) and a FAKE model service started here on a free
local port (AEGIS_MODEL_SERVICE_URL / _PREFIX); the key is a fake aegis_sk_QAFAKE value. The real model
service and secrets.local.env are never used. The real runs/, config/, governance/, reviewer_time/, users/
are checked unchanged.

Steps (French, 390 px phone width):
1. the superadmin signs in on the sign-in page; Settings shows "Gestion d'accès";
2. adds a person with a wrong domain -> refused with the domain message; adds a reviewer and a viewer;
3. the viewer: no "Gestion d'accès", read-only decision form, "Demander aux modèles" disabled, API 403s;
4. the reviewer saves a decision ("Enregistrée en version 1", recorded as the reviewer's address);
5. the reviewer asks the models: the panel shows the fake answer; the fake service got the fake key;
6. no "aegis_sk" in any API answer, run file, ZIP or server log; Verify intact; no page error; no sideways
   scroll at 390 px; real folders unchanged.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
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
PROJECT_ROOT = HERE.parents[1]

# --- scratch accounts with the REAL rules, set BEFORE signin_helper is imported (it keeps what is set)
_ACC = Path(tempfile.mkdtemp(prefix="qa_v2_accounts_"))
_acc = yaml.safe_load((PROJECT_ROOT / "config" / "accounts_settings_v1.1.yaml").read_text(encoding="utf-8"))   # D-088
_acc["accounts_settings"]["users_dir"] = (_ACC / "users").as_posix()
(_ACC / "accounts.yaml").write_text(yaml.safe_dump(_acc, allow_unicode=True, sort_keys=False), encoding="utf-8")
os.environ["AEGIS_USERS_DIR"] = str(_ACC / "users")
os.environ["AEGIS_ACCOUNTS_SETTINGS"] = str(_ACC / "accounts.yaml")
for _k in ("AEGIS_PUBLIC_MODE", "AEGIS_MODEL_API_KEY", "AEGIS_MODEL_SERVICE_URL", "AEGIS_MODEL_SERVICE_PREFIX",
           "AEGIS_MODEL_SERVICE_SETTINGS"):
    os.environ.pop(_k, None)

sys.path.insert(0, str(HERE))
from b1_smoke import free_port, playwright_and_edge_available  # noqa: E402
from b6_smoke import REAL_FOLDERS, REF_ID, Server, archive_head, real_changes, scratch, snapshot  # noqa: E402

SUPER = "admin@societe-generale.fr"
REVIEWER = "qa.v2.reviewer@societe-generale.fr"
VIEWER = "qa.v2.viewer@societe-generale.fr"
WRONG = "qa.v2.wrong@example.com"
FAKE_KEY = "aegis_sk_QAFAKE_smoke_not_a_real_key_000000"
PREFIX = "/qa-fake"
FORBIDDEN_PORTS = {8000, 8501, 8502, 8610, 8611}
W, H = 390, 844

PLAUS = {"label": "Implausible", "class_index": 2, "confidence_pct": 97.31,
         "probabilities": {"Plausible": 0.0069, "Doubtful": 0.02, "Implausible": 0.9731}, "latency_ms": 5.0}
VOLUME = {"label": "Stable", "class_index": 0, "confidence_pct": 98.0,
          "probabilities": {"Stable": 0.98, "Drifting": 0.015, "Broken": 0.005}, "latency_ms": 2.0}


def _pred(cid, p, en, fr):
    return {"control_id": cid, "probability": p, "confidence_pct": round(100 * p, 2),
            "metadata": {"control_en": en, "control_fr": fr, "stage_en": "Detect", "stage_fr": "Détecter"}}


CONTROLS = {"engine": "xlmr", "xlmr": {"text": "<alert>", "top_control": "DT-01", "confidence_pct": 81.0, "predictions": [
    _pred("DT-01", 0.81, "Unusual change", "Variation inhabituelle"),
    _pred("DT-04", 0.11, "Peer divergence", "Divergence par rapport aux pairs"),
    _pred("DQ-01", 0.05, "Completeness", "Complétude")]}}
MODELS = {"service": "qa-fake-models", "registry": {"created_at": "2026-12-15T10:00:00Z", "models": {
    "plausibility_xgb_gpu": {"algorithm": "XGBClassifier", "validation_macro_f1": 0.9},
    "volume_stability_xgb_gpu": {"algorithm": "XGBClassifier", "validation_macro_f1": 0.99},
    "controls_xlmr_gpu": {"algorithm": "xlm-roberta-base", "accuracy": 0.93}}},
    "plausibility": {"classes": ["Plausible", "Doubtful", "Implausible"],
                     "features": ["credit_chg_pct", "ratio_chg_pct", "implied_gdp_chg_pct", "credit_z", "ratio_z",
                                  "peer_dev_credit", "peer_dev_ratio"]},
    "volume_stability": {"classes": ["Stable", "Drifting", "Broken"],
                         "features": ["row_ratio_vs_baseline", "missing_rate_pct", "duplicate_rate_pct", "drift_4q_pct"]},
    "controls": {"count": 3, "labels": ["DQ-01", "DT-01", "DT-04"]}}
HEALTH = {"status": "ok", "service": "qa-fake-models", "models_loaded": True}


class FakeModelService:
    """Local stand-in for the team's model service; records path + key of every request."""

    def __init__(self):
        self.calls: list[dict] = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):  # quiet
                pass

            def _answer(self, body):
                path = self.path.split("?")[0]
                outer.calls.append({"method": self.command, "path": path, "key": self.headers.get("X-Api-Key"),
                                    "body": body})
                ans = {f"{PREFIX}/health": HEALTH, f"{PREFIX}/models": MODELS,
                       f"{PREFIX}/predict/plausibility": PLAUS, f"{PREFIX}/predict/controls": CONTROLS,
                       f"{PREFIX}/predict/volume-stability": VOLUME}.get(path)
                if self.headers.get("X-Api-Key") != FAKE_KEY:
                    code, ans = 401, {"detail": "bad key"}
                else:
                    code = 200 if ans is not None else 404
                data = json.dumps(ans if ans is not None else {"detail": "no"}).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._answer(None)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                self._answer(json.loads(raw) if raw else None)

        port = free_port()
        while port in FORBIDDEN_PORTS:
            port = free_port()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.port = port
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *a):
        self.httpd.shutdown()
        self.httpd.server_close()


def walk(base: str, sc: dict, fake: FakeModelService, shots: Path | None, log_file: Path) -> tuple[list[str], list[str]]:
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    info: list[str] = []
    page_errors: list[str] = []
    bodies: list[tuple[str, bytes]] = []

    def check(cond, msg):
        if not cond:
            problems.append(msg)

    def shot(page, name):
        if shots:
            page.screenshot(path=str(shots / f"v2_{name}.png"), full_page=True)

    def no_sideways(page, where):
        sw = page.evaluate("document.documentElement.scrollWidth")
        check(sw <= W + 1, f"{where}: sideways scroll at {W} px (scrollWidth {sw})")

    alerts = None
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)

        def new_ctx():
            c = browser.new_context(viewport={"width": W, "height": H}, locale="fr-FR")
            c.add_init_script("window.localStorage.setItem('aegis_lang', 'fr');")
            c.add_init_script(f"window.localStorage.setItem('aegis.selectedRun', '{REF_ID}');")
            return c

        def watch(page):
            page.on("pageerror", lambda e: page_errors.append(f"pageerror: {e}"))

            def keep(r):
                if "/api/" in r.url:
                    try:
                        bodies.append((r.url, r.body()))
                    except Exception:  # noqa: BLE001 - redirects / aborted
                        pass
            page.on("response", keep)

        def ui_sign_in(ctx, email):
            page = ctx.new_page()
            watch(page)
            page.goto(base + "/sign-in", wait_until="networkidle")
            check(page.evaluate("document.documentElement.lang") == "fr", f"sign-in ({email}): page not in French")
            page.locator("#signin-email").fill(email)
            page.locator("main button[type='submit']").click()
            try:
                page.wait_for_url(lambda u: "/sign-in" not in u, timeout=15000)
            except Exception:  # noqa: BLE001
                problems.append(f"sign-in: {email} stayed on the sign-in page "
                                f"({page.locator('#signin-error').inner_text() if page.locator('#signin-error').count() else ''})")
            return page

        def ui_sign_in_expect_refused(ctx, email) -> bool:
            pg = ctx.new_page()
            watch(pg)
            pg.goto(base + "/sign-in", wait_until="networkidle")
            pg.locator("#signin-email").fill(email)
            pg.locator("main button[type='submit']").click()
            time.sleep(1.5)
            err = pg.locator("#signin-error")
            return "/sign-in" in pg.url and err.count() == 1 and "accès" in err.inner_text()

        # ---- 1. superadmin
        adm = new_ctx()
        page = ui_sign_in(adm, SUPER)
        me = adm.request.get(base + "/api/auth/me").json()
        check(me.get("email") == SUPER and me.get("is_superadmin") is True, f"superadmin: /api/auth/me {me}")
        alerts = adm.request.get(f"{base}/api/runs/{REF_ID}/alerts").json()["alerts"]
        aid = next(a["alert_id"] for a in alerts if a.get("country"))
        page.goto(base + "/settings", wait_until="networkidle")
        access = page.get_by_role("heading", name="Gestion d'accès")
        check(access.count() == 1, "superadmin: no 'Gestion d'accès' section on Settings")
        no_sideways(page, "superadmin /settings")
        # D-083 Storage card (admin only); DATABASE_URL is not set here -> "kept on this computer only"
        check(page.get_by_role("heading", name="Stockage").count() == 1, "superadmin: no 'Stockage' card on Settings")
        st = adm.request.get(base + "/api/persistence/status")
        check(st.status == 200 and st.json().get("enabled") is False, f"persistence status: {st.status}")
        shot(page, "1_superadmin_settings")

        # ---- 2. add people
        def add(email, role_fr):
            page.locator("#new-user-email").fill(email)
            for lab in ("Lecteur", "Réviseur", "Analyste", "Approbateur", "Administrateur"):  # exactly one role
                box = page.locator("form label", has_text=lab).locator("input[type='checkbox']").first
                if box.count() and not box.is_disabled() and box.is_checked() != (lab == role_fr):
                    box.set_checked(lab == role_fr)
            page.get_by_role("button", name="Ajouter cette personne").click()
            time.sleep(1.2)

        add(WRONG, "Réviseur")
        err = page.locator("#new-user-email-error")
        check(err.count() == 1 and "@societe-generale.fr" in err.inner_text(),
              f"wrong domain: no domain message ({err.inner_text() if err.count() else 'none'})")
        r = adm.request.post(base + "/api/admin/users", data={"email": WRONG, "roles": ["reviewer"]})
        check(r.status == 422, f"wrong domain: API answered {r.status}")
        page.reload(wait_until="networkidle")
        add(REVIEWER, "Réviseur")
        check(page.get_by_text("peut maintenant se connecter").count() >= 1, "add reviewer: no French confirmation")
        page.reload(wait_until="networkidle")
        add(VIEWER, "Lecteur")
        people = {u["email"]: u for u in adm.request.get(base + "/api/admin/users").json()["users"]}
        check(WRONG not in people, "wrong domain: the person was added")
        check(people.get(REVIEWER, {}).get("roles") == ["reviewer"], f"reviewer not added as reviewer: {people.get(REVIEWER)}")
        check(people.get(VIEWER, {}).get("roles") == ["viewer"], f"viewer not added as viewer: {people.get(VIEWER)}")
        page.reload(wait_until="networkidle")
        check(page.get_by_text(REVIEWER).count() >= 1 and page.get_by_text(VIEWER).count() >= 1,
              "Gestion d'accès: the new people are not listed")
        no_sideways(page, "Gestion d'accès after adding")
        shot(page, "2_people_added")

        # ---- 3. viewer
        vctx = new_ctx()
        vpage = ui_sign_in(vctx, VIEWER)
        vpage.goto(base + "/settings", wait_until="networkidle")
        check(vpage.get_by_role("heading", name="Gestion d'accès").count() == 0, "viewer: sees 'Gestion d'accès'")
        check(vpage.get_by_text("Gestion d'accès").count() == 0, "viewer: 'Gestion d'accès' text shown")
        check(vpage.get_by_role("heading", name="Stockage").count() == 0, "viewer: sees the 'Stockage' card")
        check(vctx.request.get(base + "/api/persistence/status").status == 403, "viewer: persistence status not 403")
        no_sideways(vpage, "viewer /settings")
        vpage.goto(base + "/decide/" + quote(aid, safe=""), wait_until="networkidle")
        txt = vpage.locator("main").inner_text()
        check("Il faut le rôle" in txt, "viewer /decide: no 'Il faut le rôle' note")
        save = vpage.get_by_role("button", name="Enregistrer ma décision")
        check(save.count() == 0 or save.first.is_disabled(), "viewer /decide: Save is enabled")
        check(vpage.locator("#f-reason").count() == 0 or vpage.locator("#f-reason").is_disabled(),
              "viewer /decide: reason field editable")
        no_sideways(vpage, "viewer /decide")
        shot(vpage, "3_viewer_decide")
        vpage.goto(base + "/alerts/" + quote(aid, safe=""), wait_until="networkidle")
        ask = vpage.get_by_role("button", name="Demander aux modèles")
        check(ask.count() == 0 or ask.first.is_disabled(), "viewer: 'Demander aux modèles' is enabled")
        for meth, url, body in (("post", f"/api/runs/{REF_ID}/reviews",
                                 {"alert_id": aid, "status": "Expected movement", "reason": "x", "why_valid": "x"}),
                                ("post", "/api/admin/users", {"email": "qa.v2.x@societe-generale.fr", "roles": ["viewer"]}),
                                ("post", "/api/changes", {}), ("post", "/api/runs", {}),
                                ("get", f"/api/runs/{REF_ID}/alerts/{quote(aid, safe='')}/model-opinion", None)):
            n = len(fake.calls)
            r = getattr(vctx.request, meth)(base + url, **({"data": body} if body is not None else {}))
            check(r.status == 403, f"viewer: {meth.upper()} {url} -> {r.status} (expected 403)")
            check(len(fake.calls) == n, f"viewer: {url} reached the model service")
        shot(vpage, "3_viewer_alert")

        # ---- 4. reviewer saves a decision
        rctx = new_ctx()
        rpage = ui_sign_in(rctx, REVIEWER)
        rpage.goto(base + "/decide/" + quote(aid, safe=""), wait_until="networkidle")
        rpage.locator("[role='radiogroup'] label", has_text="Mouvement normal").first.click()
        rpage.locator("#f-reason").fill("QA v2 raison")
        rpage.locator("#f-why_valid").fill("QA v2 événement connu")
        rsave = rpage.get_by_role("button", name="Enregistrer ma décision")
        check(rsave.count() == 1 and rsave.is_enabled(), "reviewer /decide: Save not enabled")
        rsave.click()
        try:
            rpage.get_by_text("Enregistrée en version 1").first.wait_for(timeout=10000)
        except Exception:  # noqa: BLE001
            problems.append("reviewer: no 'Enregistrée en version 1'")
        no_sideways(rpage, "reviewer /decide")
        shot(rpage, "4_reviewer_saved")
        lines = [json.loads(x) for x in (sc["runs"] / REF_ID / "reviews.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        mine = [x for x in lines if x.get("alert_id") == aid]
        check(bool(mine) and mine[-1].get("reviewer_id") == REVIEWER,
              f"reviewer: decision not recorded as {REVIEWER}: {mine[-1].get('reviewer_id') if mine else None}")

        # ---- 5. reviewer asks the models (FAKE service)
        rpage.goto(base + "/alerts/" + quote(aid, safe=""), wait_until="networkidle")
        panel_title = rpage.get_by_text("Avis de modèle expérimental – pour information")
        check(panel_title.count() >= 1, "opinion: panel title not shown in French")
        ask = rpage.get_by_role("button", name="Demander aux modèles")
        check(ask.count() == 1 and ask.is_enabled(), "reviewer: 'Demander aux modèles' not enabled")
        n = len(fake.calls)
        try:
            with rpage.expect_response(lambda r: "/model-opinion" in r.url, timeout=30000) as resp:
                ask.click()
            res = resp.value
            check(res.status == 200, f"opinion: API answered {res.status}")
            rpage.get_by_text("Peu plausible").first.wait_for(timeout=10000)
        except Exception as e:  # noqa: BLE001
            problems.append(f"opinion: no answer shown ({type(e).__name__})")
        check(len(fake.calls) > n, "opinion: the fake service was not called")
        sect = rpage.locator("section", has_text="Avis de modèle expérimental").last.inner_text()
        check("97,3" in sect, "opinion: confidence 97,3 % not shown in French format")
        check("DT-01" in sect, "opinion: matching control DT-01 not shown")
        no_sideways(rpage, "reviewer opinion panel")
        shot(rpage, "5_opinion")
        keys = {c["key"] for c in fake.calls}
        check(keys == {FAKE_KEY}, f"fake service: unexpected keys {len(keys)}")
        st = rctx.request.get(base + "/api/model-service/status").json()
        check(st.get("service_host", "").startswith("127.0.0.1"), f"status: service_host {st.get('service_host')}")
        info.append(f"fake service calls: {sorted({c['path'] for c in fake.calls})}")

        # ---- 5b. D-081: the superadmin deletes the viewer from Gestion d'accès (confirm step), French, 390 px
        page.goto(base + "/settings", wait_until="networkidle")
        row = page.locator("li, article, section > div, div").filter(has_text=VIEWER).filter(
            has=page.get_by_role("button", name="Supprimer", exact=True)).last
        if row.count() == 0:
            info.append("D-081: no 'Supprimer' button in the built screens yet (UI step not run)")
        else:
            row.get_by_role("button", name="Supprimer", exact=True).first.click()
            dlg = page.get_by_role("alertdialog").filter(has_text=VIEWER)
            check(dlg.count() == 1, "D-081: no confirm step before deleting")
            check(vctx.request.get(base + "/api/runs").status == 200, "D-081: the viewer was deleted before confirming")
            shot(page, "5b_delete_confirm")
            no_sideways(page, "D-081 delete confirm")
            dlg.get_by_role("button", name="Supprimer", exact=True).click()
            time.sleep(1.5)
            people = [u["email"] for u in adm.request.get(base + "/api/admin/users").json()["users"]]
            check(VIEWER not in people, "D-081: the viewer is still in the list after Supprimer")
            check(vctx.request.get(base + "/api/runs").status == 401, "D-081: the deleted viewer is not signed out at once")
            c2 = new_ctx()
            p2 = ui_sign_in_expect_refused(c2, VIEWER)
            check(p2, "D-081: the deleted viewer can still sign in")
            c2.close()
            r = adm.request.post(base + "/api/admin/users", data={"email": VIEWER, "roles": ["viewer"]})
            check(r.status == 201, f"D-081: re-adding the deleted viewer -> {r.status}")
            shot(page, "5b_deleted")

        # ---- 6. no key anywhere; Verify intact
        zr = rctx.request.get(f"{base}/api/runs/{REF_ID}/evidence/1/download")
        check(zr.status == 200, f"ZIP download -> {zr.status}")
        if zr.status == 200:
            with zipfile.ZipFile(io.BytesIO(zr.body())) as zf:
                for name in zf.namelist():
                    check(b"aegis_sk" not in zf.read(name).lower(), f"ZIP: key in {name}")
        for v in (rctx.request.get(f"{base}/api/runs/{REF_ID}/evidence").json().get("versions") or [{"version": 1}]):
            ver = v.get("version", v) if isinstance(v, dict) else v
            res = rctx.request.post(f"{base}/api/runs/{REF_ID}/verify", data={"version": ver}).json()
            check(res.get("intact") is True, f"verify v{ver}: {res.get('intact')}")
        for url, b in bodies:
            check(b"aegis_sk" not in b.lower(), f"API answer contains the key: {url}")
        info.append(f"API answers checked for the key: {len(bodies)}")
        for c in (adm, vctx, rctx):
            c.close()
        browser.close()

    for f in (sc["runs"]).rglob("*"):
        if f.is_file():
            check(b"aegis_sk" not in f.read_bytes().lower(), f"run file contains the key: {f.name}")
    log = sc["runs"] / REF_ID / "model_opinions.jsonl"
    check(log.is_file() and log.stat().st_size > 0, "model_opinions.jsonl not written")
    check(not page_errors, f"page errors: {page_errors[:3]}")
    return problems, info


def run(shots: Path | None) -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="qa_v2_"))
    before = {f: snapshot(PROJECT_ROOT / f) for f in REAL_FOLDERS}
    server = None
    problems: list[str] = []
    try:
        root = archive_head(tmp)
        sc = scratch(tmp, root)
        ms = yaml.safe_load((root / "config" / "model_service_settings_v1.1.yaml").read_text(encoding="utf-8"))
        ms["model_service_settings"]["secrets_file"] = str(tmp / "qa_no_secrets.env")  # never the real file
        (tmp / "qa_ms.yaml").write_text(yaml.safe_dump(ms, allow_unicode=True, sort_keys=False), encoding="utf-8")
        with FakeModelService() as fake:
            os.environ.update(AEGIS_MODEL_SERVICE_URL=f"http://127.0.0.1:{fake.port}", AEGIS_MODEL_SERVICE_PREFIX=PREFIX,
                              AEGIS_MODEL_API_KEY=FAKE_KEY, AEGIS_MODEL_SERVICE_SETTINGS=str(tmp / "qa_ms.yaml"))
            port = free_port()
            while port in FORBIDDEN_PORTS or port == fake.port:
                port = free_port()
            log_file = tmp / "server.log"
            server = Server(root, sc, port, log_file)
            server.start()
            print(f"server PID {server.proc.pid} on {server.base}; fake model service on 127.0.0.1:{fake.port}")
            problems, info = walk(server.base, sc, fake, shots, log_file)
            server.stop()
            server = None
            for line in info:
                print("INFO", line)
            text = log_file.read_text(encoding="utf-8", errors="replace")
            if "aegis_sk" in text.lower():
                problems.append("server log contains the key")
            if "ia.blueseatra.com" in text:
                problems.append("server log mentions the real model service")
    finally:
        if server is not None:
            server.stop()
        for k in ("AEGIS_MODEL_SERVICE_URL", "AEGIS_MODEL_SERVICE_PREFIX", "AEGIS_MODEL_API_KEY", "AEGIS_MODEL_SERVICE_SETTINGS"):
            os.environ.pop(k, None)
        for f in REAL_FOLDERS:
            ch = real_changes(f, before[f], snapshot(PROJECT_ROOT / f))
            if ch:
                problems.append(f"the real {f}/ changed: {ch[:3]}")
        shutil.rmtree(tmp, ignore_errors=True)
    return problems


def test_V2_browser_smoke(tmp_path) -> None:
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
    print("V2 SMOKE", "PASS" if not probs else f"FAIL ({len(probs)})")
    sys.exit(1 if probs else 0)
