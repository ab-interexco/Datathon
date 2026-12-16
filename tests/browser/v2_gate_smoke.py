"""QA gate smoke for the V2 presentation-day deliveries D-088 / D-089 (owner: qa-tester).

OPTIONAL - not collected by ``python -m pytest -q`` (no ``test_`` prefix). Run:

    .venv\\Scripts\\python tests\\browser\\v2_gate_smoke.py [--shots DIR]

What it does (working tree code, scratch folders only):
1. copies the two official runs (RUN-20261215-145947-reference-0bb2, RUN-20261215-145950-test-4bf3) into a
   temporary runs folder, with scratch governance / reviewer-time storage, a scratch users folder
   (signin_helper) and AEGIS_IMPORTS_DIR = a temporary folder;
2. starts ``uvicorn api.main:app`` on 127.0.0.1 and a free port;
3. D-089 through the HTTP API: the two raw BIS zips of data/raw (READ only) -> 1188 rows, saved file
   byte-identical to data/reference/reference_v1.csv; a semicolon CSV and a random CSV refused with
   their explanations; WS_TC alone -> the credit-gap note; nothing saved for refused files;
4. D-088 in Microsoft Edge (Playwright, headless): /validation in English and French at 1280 and 390 px:
   no console error, no failed request, no sideways scroll, the official run shows 11 of 11 and
   precision 29 % (25 of 85); English page without "practice" / "answer card" / "We hid mistakes";
   /practice lands on /validation;
5. stops the server by its PID (always). data/raw is only read; data/sealed is never opened.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import signin_helper  # noqa: E402  (sets the scratch accounts env BEFORE the server starts)
from b6_smoke import Server, _dump, _yaml  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REF_ID = "RUN-20261215-145947-reference-0bb2"
TEST_ID = "RUN-20261215-145950-test-4bf3"
RAW = PROJECT_ROOT / "data" / "raw"
REF_CSV = PROJECT_ROOT / "data" / "reference" / "reference_v1.csv"
BANNED_EN = ("practice", "answer card", "we hid mistakes")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def make_scratch(tmp: Path) -> dict:
    runs = tmp / "runs"
    runs.mkdir()
    for rid in (REF_ID, TEST_ID):
        shutil.copytree(PROJECT_ROOT / "runs" / rid, runs / rid)
    rt = tmp / "reviewer_time"
    shutil.copytree(PROJECT_ROOT / "reviewer_time", rt)
    gov = tmp / "governance"
    gov.mkdir()
    imports = tmp / "imports"
    imports.mkdir()
    cfg = tmp / "settings"
    cfg.mkdir()
    r = _yaml(PROJECT_ROOT / "config" / "reviewer_time_test_v1.0.yaml")
    r["reviewer_time_test"]["storage_dir"] = str(rt)
    g = _yaml(PROJECT_ROOT / "config" / "governance_v1.0.yaml")
    g["governance"]["storage_dir"] = str(gov)
    a = _yaml(PROJECT_ROOT / "config" / "app_settings_v1.0.yaml")
    for ds in a["datasets"].values():
        ds["file"], ds["meta"] = str(PROJECT_ROOT / ds["file"]), str(PROJECT_ROOT / ds["meta"])
    for k in ("default_profile", "catalogue", "evidence_checklist", "matching_rule"):
        a[k] = str(PROJECT_ROOT / a[k])
    a["runs_dir"] = str(runs)
    a["reviewer_time_settings"] = str(_dump(cfg / "rt.yaml", r))
    a["governance_settings"] = str(_dump(cfg / "gov.yaml", g))
    return {"runs": runs, "rt": rt, "gov": gov, "imports": imports, "app": _dump(cfg / "app.yaml", a)}


def post_files(base: str, files: list[tuple[str, bytes]]) -> tuple[int, dict]:
    boundary = uuid.uuid4().hex
    body = b""
    for name, data in files:
        ctype = "application/zip" if name.endswith(".zip") else "text/csv"
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
                 f"Content-Type: {ctype}\r\n\r\n").encode() + data + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    url = base + "/api/imports"
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                                          "Cookie": signin_helper.api_cookie(url)})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8") or "{}")


def import_checks(base: str, imports: Path, found: list[str]) -> None:
    def check(cond, msg):
        print(("ok   " if cond else "FAIL ") + msg)
        if not cond:
            found.append(msg)

    tc, gap = (RAW / "WS_TC_csv_flat.zip").read_bytes(), (RAW / "WS_CREDIT_GAP_csv_flat.zip").read_bytes()
    code, b = post_files(base, [("WS_TC_csv_flat.zip", tc), ("WS_CREDIT_GAP_csv_flat.zip", gap)])
    check(code == 201, f"import both zips -> 201 (got {code})")
    if code == 201:
        check(b.get("rows") == 1188, f"both zips -> 1188 rows (got {b.get('rows')})")
        saved = imports / b["file_name"]
        check(saved.is_file() and saved.read_bytes() == REF_CSV.read_bytes(),
              "saved import byte-identical to data/reference/reference_v1.csv")
        check(isinstance(b.get("converted_from"), list) and len(b["converted_from"]) == 2, "converted_from lists 2 files")
        check(isinstance(b.get("notes"), list) and b["notes"], f"notes present: {b.get('notes')}")
    n_before = len(list(imports.iterdir()))

    semi = "\n".join(l.replace(",", ";") for l in REF_CSV.read_text(encoding="utf-8").splitlines()[:5]).encode()
    code, b = post_files(base, [("excel_fr.csv", semi)])
    msg = json.dumps(b, ensure_ascii=False)
    print("     semicolon ->", code, msg)
    check(code == 422 and "';' as separator" in msg, "semicolon CSV refused with the explanation")

    code, b = post_files(base, [("random.csv", b"alpha,beta,gamma\n1,2,3\n4,5,6\n")])
    msg = json.dumps(b, ensure_ascii=False)
    print("     random ->", code, msg)
    check(code == 422 and "neither" in msg.lower(), "random CSV refused with the 'neither format' message")
    check(len(list(imports.iterdir())) == n_before, "refused files saved nothing")

    code, b = post_files(base, [("WS_TC_csv_flat.zip", tc)])
    print("     WS_TC only ->", code, json.dumps(b.get("notes"), ensure_ascii=False))
    check(code == 201 and b.get("rows") == 792, f"WS_TC alone -> 201, 792 rows (got {code}, {b.get('rows')})")
    check(any("credit gap" in n.lower() for n in b.get("notes") or []), "WS_TC alone -> the credit-gap note")


def browser_checks(base: str, shots: Path | None, found: list[str]) -> None:
    from playwright.sync_api import sync_playwright

    def check(cond, msg):
        print(("ok   " if cond else "FAIL ") + msg)
        if not cond:
            found.append(msg)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        try:
            for lang in ("en", "fr"):
                for width in (1280, 390):
                    ctx = browser.new_context(viewport={"width": width, "height": 900})
                    signin_helper.sign_in(ctx, base, "qa.gate@example.com")
                    ctx.add_init_script(f"window.localStorage.setItem('aegis_lang', '{lang}');")
                    page = ctx.new_page()
                    errors, failed = [], []
                    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on("requestfailed", lambda r: failed.append(r.url))
                    page.on("response", lambda r: failed.append(f"{r.status} {r.url}") if r.status >= 400 else None)
                    tag = f"{lang} {width}px"
                    page.goto(base + "/validation", wait_until="networkidle")
                    page.wait_for_timeout(1500)
                    text = " ".join(page.inner_text("body").split())
                    nb = text.replace(" ", " ").replace(" ", " ")
                    check(not errors, f"{tag}: no console error {errors[:3]}")
                    check(not failed, f"{tag}: no failed request {failed[:3]}")
                    sw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
                    check(sw[0] <= sw[1] + 1, f"{tag}: no sideways scroll (scrollWidth {sw[0]} vs {sw[1]})")
                    of = "of" if lang == "en" else "sur"
                    check(re.search(rf"\b11 {of} 11\b", nb) is not None, f"{tag}: '11 {of} 11' shown")
                    check(re.search(rf"\b25 (alerts |alertes )?{of} 85\b", nb) is not None, f"{tag}: '25 [alerts] {of} 85' shown")
                    check(re.search(r"\b29 ?%", nb) is not None, f"{tag}: precision 29 % shown")
                    if lang == "en":
                        bad = [b for b in BANNED_EN if b in nb.lower()]
                        check(not bad, f"{tag}: no old wording {bad}")
                    if shots:
                        shots.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(shots / f"validation_{lang}_{width}.png"), full_page=True)
                    if width == 1280:
                        page.goto(base + "/practice", wait_until="networkidle")
                        check(page.url.rstrip("/").endswith("/validation"), f"{tag}: /practice -> /validation ({page.url})")
                    # D-089 import screen: refused semicolon file explained, then the two BIS zips accepted
                    page.goto(base + "/", wait_until="networkidle")
                    page.locator("label", has_text="Your own file" if lang == "en" else "Votre propre fichier").first.click()
                    semi = "\n".join(l.replace(",", ";") for l in REF_CSV.read_text(encoding="utf-8").splitlines()[:5])
                    page.locator("#import-file").set_input_files(files=[{"name": "excel.csv", "mimeType": "text/csv",
                                                                       "buffer": semi.encode("utf-8")}])
                    refused = "The file was not imported." if lang == "en" else "Le fichier n'a pas été importé."
                    sep = "';' as separator" if lang == "en" else "« ; » comme séparateur"
                    try:
                        page.get_by_text(refused).first.wait_for(timeout=15000)
                        body = page.inner_text("main")
                        check(sep.replace(" ", " ") in body.replace(" ", " ").replace(" ", " "),
                              f"{tag}: import refusal explains the separator")
                    except Exception as exc:  # noqa: BLE001
                        check(False, f"{tag}: semicolon refusal not shown ({exc})")
                    if shots:
                        page.screenshot(path=str(shots / f"import_refused_{lang}_{width}.png"), full_page=True)
                    page.locator("#import-file").set_input_files(
                        [str(RAW / "WS_TC_csv_flat.zip"), str(RAW / "WS_CREDIT_GAP_csv_flat.zip")])
                    to_check = "The file to check" if lang == "en" else "Le fichier à vérifier"
                    try:
                        page.get_by_text(to_check).first.wait_for(timeout=60000)
                        body = " ".join(page.inner_text("main").split())
                        note = ("Converted from the BIS downloads: 1188 rows kept" if lang == "en"
                                else "Converti à partir des téléchargements de la BRI : 1188 lignes gardées")
                        check(note in body.replace(" ", " ").replace(" ", " "), f"{tag}: import note shown ({note})")
                    except Exception as exc:  # noqa: BLE001
                        check(False, f"{tag}: BIS zips not accepted on screen ({exc})")
                    sw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
                    check(sw[0] <= sw[1] + 1, f"{tag}: import screen no sideways scroll ({sw[0]} vs {sw[1]})")
                    real = [e for e in errors if "status of 422" not in e]   # the refused upload's own 422 is expected
                    check(not real, f"{tag}: import screen no console error {real[:3]}")
                    if shots:
                        page.screenshot(path=str(shots / f"import_done_{lang}_{width}.png"), full_page=True)
                    ctx.close()
        finally:
            browser.close()


def run(shots: Path | None) -> list[str]:
    found: list[str] = []
    raw_before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in RAW.iterdir() if p.is_file()}
    tmp = Path(tempfile.mkdtemp(prefix="qa_v2_gate_"))
    sc = make_scratch(tmp)
    os.environ["AEGIS_IMPORTS_DIR"] = str(sc["imports"])
    os.environ.pop("AEGIS_IMPORT_SETTINGS", None)
    # never the real model / GPU server: any accidental call goes to a closed local port with a fake key
    os.environ.update(AEGIS_MODEL_SERVICE_URL="http://127.0.0.1:9", AEGIS_LLM_URL="http://127.0.0.1:9",
                      AEGIS_MODEL_API_KEY="qa-fake-key", MINISTRAL_MODEL_API_KEY="qa-fake-key")
    server = Server(PROJECT_ROOT, sc, free_port(), tmp / "server.log")
    try:
        server.start()
        print(f"server: {server.base} (PID {server.proc.pid}), scratch: {tmp}")
        import_checks(server.base, sc["imports"], found)
        browser_checks(server.base, shots, found)
    finally:
        server.stop()
    raw_after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in RAW.iterdir() if p.is_file()}
    if raw_after != raw_before:
        found.append("data/raw changed")
    shutil.rmtree(tmp, ignore_errors=True)
    return found


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", type=Path, default=None)
    a = ap.parse_args()
    problems = run(a.shots)
    print("\nRESULT:", "PASS" if not problems else f"FAIL ({len(problems)})")
    for p in problems:
        print(" -", p)
    sys.exit(1 if problems else 0)
