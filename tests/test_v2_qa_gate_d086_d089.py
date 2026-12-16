"""QA gate of the V2 presentation-day deliveries D-086 .. D-089 (owner: qa-tester).

Independent acceptance checks, on top of the owners' tests:
- D-086 French display texts: every alert of the two OFFICIAL runs, served by the API, carries a French
  summary of <= 80 words, without English leftovers, without forbidden words, saying the alert is a
  possible issue to review (CLAUDE.md rule 5).
- D-086 nothing French is ever saved: the real runs/ official folders are byte-identical before and after
  read-only API calls served straight from runs/ (GET only), and no run file holds a French text.
- D-087 the English system prompt of the settings is exactly the one rebuilt from the training notebook
  (models/training/), and odd ``lang`` values are refused with 422 and nothing sent or logged.
- D-088 product wording: no "practice" / "answer card" / "We hid mistakes" left in the English words of
  the web bundle and of the v1.1 roles/accounts settings; /practice keeps working (SPA route).
- D-089 raw BIS import: a binary file, an empty file and a header-only BIS file are refused plainly and
  nothing is saved.
Never reads data/sealed/; data/raw/ is only read.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import re
import zlib
from pathlib import Path

import pytest
import yaml

from conftest import PROJECT_ROOT, sign_in

TestClient = pytest.importorskip("fastapi.testclient").TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261215-145947-reference-0bb2"
TEST_ID = "RUN-20261215-145950-test-4bf3"
OFFICIAL = (REF_ID, TEST_ID)
EXPECTED_ALERTS = {REF_ID: 65, TEST_ID: 85}
FR_FILE = PROJECT_ROOT / "config" / "french_texts_v1.0.yaml"

# English words that must not appear in a French text (whole words, any case). Words that are also
# French ("a", "on", "or", "date", "points", "score", "limite"...) are left out on purpose.
ENGLISH_WORDS = {
    "the", "of", "for", "and", "is", "was", "has", "from", "to", "by", "this", "it", "may", "needs", "need",
    "review", "quarter", "quarters", "above", "below", "limit", "changes", "changed",
    "versus", "usually", "around", "spread", "typical", "peer", "peers", "country", "countries", "value",
    "values", "row", "rows", "expected", "missing", "duplicate", "duplicated", "stands", "out", "most",
    "level", "lasted", "moved", "rose", "fell", "flagged", "checks", "also", "other", "same", "empty",
    "issue", "genuine", "break", "revision", "detection", "with", "where", "but", "one", "data", "could",
    "not", "check", "kept", "set", "aside", "record", "extract", "shows", "combination",
    "unusual", "trend", "average", "previous", "next", "back", "only", "series", "consistent", "imply",
    "implies", "together", "they", "that", "its", "over", "last", "first", "new", "shift", "beyond",
}
POSSIBLE_ISSUE = ("doit être revu", "possible", "peut")
NNBSP_OR_NBSP = re.compile(r"[  ]")


def _json(p: Path):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def _snapshot(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def _needs_official():
    missing = [r for r in OFFICIAL if not (RUNS / r).is_dir()]
    if missing:
        pytest.skip(f"official run(s) not present: {missing}")


@pytest.fixture(scope="module")
def fr_settings() -> dict:
    return yaml.safe_load(FR_FILE.read_text(encoding="utf-8"))["french_texts"]


def _french_problems(text: object, forbidden: list[str], max_words: int) -> list[str]:
    if not isinstance(text, str) or not text.strip():
        return ["no summary_fr"]
    out = []
    words = text.split()
    if len(words) > max_words:
        out.append(f"{len(words)} words > {max_words}")
    low = text.lower()
    for w in forbidden:
        if re.search(r"(?<![\w])" + re.escape(w.lower()), low):
            out.append(f"forbidden word '{w}'")
    tokens = re.findall(r"[A-Za-zÀ-ÿ']+", NNBSP_OR_NBSP.sub(" ", text))
    eng = sorted({t for t in tokens if t.lower() in ENGLISH_WORDS and not t.isupper()})   # IT.CREDIT is a code
    if eng:
        out.append(f"English leftover(s) {eng}")
    if not any(p in low for p in POSSIBLE_ISSUE):
        out.append("does not say it is a possible issue to review")
    if re.search(r"\d\.\d", text):
        out.append("English decimal point")
    return out


@pytest.fixture
def official_client(tmp_path, monkeypatch):
    """TestClient on a private copy of the two official runs (the real runs/ is compared after)."""
    _needs_official()
    real_before = {r: _snapshot(RUNS / r) for r in OFFICIAL}
    runs = tmp_path / "qa_gate_runs"
    runs.mkdir()
    import shutil

    for r in OFFICIAL:
        shutil.copytree(RUNS / r, runs / r)
    monkeypatch.delenv("AEGIS_FRENCH_TEXTS", raising=False)
    monkeypatch.delenv("AEGIS_APP_SETTINGS", raising=False)
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        sign_in(c)
        yield c, runs
    assert {r: _snapshot(RUNS / r) for r in OFFICIAL} == real_before, "real runs/ was changed"


# --------------------------------------------------------------------------- D-086
@pytest.mark.parametrize("run_id", OFFICIAL)
def test_D086_QA_every_official_alert_has_a_clean_french_summary(official_client, fr_settings, run_id) -> None:
    c, runs = official_client
    r = c.get(f"/api/runs/{run_id}/alerts")
    assert r.status_code == 200, r.text
    items = r.json()["alerts"]
    stored = _json(runs / run_id / "stage4_alerts.json")["alerts"]
    assert len(stored) == EXPECTED_ALERTS[run_id]
    assert {a["alert_id"] for a in stored} <= {x["alert_id"] for x in items}
    max_words = int(fr_settings["max_words"])
    problems = []
    for x in items:
        for p in _french_problems(x.get("summary_fr"), fr_settings["forbidden_words"], max_words):
            problems.append(f"{x['alert_id']} ({x.get('reason_code')}): {p}")
    assert not problems, "\n".join(problems[:40])
    # the detail view serves the same French text, and the English summary is the stored one
    by_id = {a["alert_id"]: a for a in stored}
    for x in items[:10]:
        d = c.get(f"/api/runs/{run_id}/alerts/{x['alert_id']}")
        assert d.status_code == 200, d.text
        assert d.json()["alert"]["summary_fr"] == x["summary_fr"]
        assert d.json()["alert"]["summary"] == by_id[x["alert_id"]]["summary"]


def test_D086_QA_real_runs_unchanged_and_no_french_saved() -> None:
    """GET calls served straight from the REAL runs/ (no copy): the two official run folders must be
    byte-identical afterwards, and no run file may hold a French display text."""
    _needs_official()
    before = {r: _snapshot(RUNS / r) for r in OFFICIAL}
    import os

    old = {k: os.environ.get(k) for k in ("AEGIS_RUNS_DIR", "AEGIS_APP_SETTINGS", "AEGIS_FRENCH_TEXTS")}
    for k in old:
        os.environ.pop(k, None)
    try:
        from api.main import app

        with TestClient(app, raise_server_exceptions=False) as c:
            sign_in(c)
            for rid in OFFICIAL:
                for url in (f"/api/runs/{rid}", f"/api/runs/{rid}/alerts", f"/api/runs/{rid}/evidence",
                            f"/api/runs/{rid}/alerts.csv", f"/api/review-rules?run_id={rid}"):
                    resp = c.get(url)
                    assert resp.status_code == 200, (url, resp.status_code, resp.text[:300])
                alerts = c.get(f"/api/runs/{rid}/alerts").json()["alerts"]
                assert all(a.get("summary_fr") for a in alerts)
                for a in alerts:
                    assert c.get(f"/api/runs/{rid}/alerts/{a['alert_id']}").status_code == 200
            assert c.get("/api/catalogue").status_code == 200
    finally:
        for k, v in old.items():
            if v is not None:
                os.environ[k] = v
    after = {r: _snapshot(RUNS / r) for r in OFFICIAL}
    assert after == before, "an API call changed a file of an official run"
    for rid in OFFICIAL:
        for p in (RUNS / rid).rglob("*"):
            if p.is_file() and p.suffix in (".json", ".jsonl", ".csv", ".md", ".txt", ".yaml"):
                t = p.read_text(encoding="utf-8", errors="replace")
                assert "summary_fr" not in t and "doit être revu" not in t and "name_fr" not in t, p


# --------------------------------------------------------------------------- D-087
def _notebook_en_prompt() -> str:
    nb = _json(PROJECT_ROOT / "models" / "training" / "AEGIS_Ministral_8B_FineTuning_T4.ipynb")
    src = "\n".join("".join(c["source"]) for c in nb["cells"])
    m = re.search(r'CONTROLS_B64\s*=\s*\(?\s*((?:"[^"]*"\s*)+)', src)
    assert m, "CONTROLS_B64 not found in the training notebook"
    b64 = "".join(re.findall(r'"([^"]*)"', m.group(1)))
    rows = list(csv.DictReader(io.StringIO(zlib.decompress(base64.b64decode(b64)).decode("utf-8"))))
    assert len(rows) == 31
    assert "SYSTEM_PROMPT_EN" in src and "Classify the input and reply ONLY" in src
    idx = " | ".join(f"{r['id']}:{r['control_en']}" for r in rows)
    return ("You are AEGIS, a banking data quality and governance expert. "
            f"Official 31-control catalogue: [{idx}]. "
            "Classify the input and reply ONLY with a valid JSON object containing exact keys in this order: "
            "control_name, stage, nature, explanation (<= 80 words), control_id, recommended_action.")


def test_D087_QA_english_prompt_is_the_training_notebook_prompt() -> None:
    nb_path = PROJECT_ROOT / "models" / "training" / "AEGIS_Ministral_8B_FineTuning_T4.ipynb"
    if not nb_path.is_file():
        pytest.skip("training notebook not present")
    cfg = yaml.safe_load((PROJECT_ROOT / "config" / "model_service_settings_v1.4.yaml").read_text(encoding="utf-8"))
    lg = cfg["model_service_settings"]["llm"]["languages"]
    assert lg["en"]["system_prompt"] == _notebook_en_prompt()
    assert lg["fr"]["system_prompt"] is None and lg["en"]["user_suffix"] == "" and lg["default"] == "fr"


# reuse the fake Ollama/model service fixtures of the owner's tests (never the real GPU server)
from test_llm_opinion import _chats, _llm_lines, _m2, _wait, llm  # noqa: E402,F401
from test_model_service import REF_ID as _MS_REF, _log, _never_the_real_service, env, real_before  # noqa: E402,F401


@pytest.mark.parametrize("bad", [123, ["en"], {"x": "en"}, "en-GB", "français", "e n"])
def test_D087_QA_odd_language_values_are_refused_and_not_logged(llm, bad) -> None:
    a = _m2(llm)
    before = len(_log(llm))
    r = llm.c.post(f"/api/runs/{_MS_REF}/alerts/{a['alert_id']}/model-opinion/llm", json={"lang": bad})
    assert r.status_code == 422, (bad, r.status_code, r.text)
    assert _chats(llm) == [] and len(_log(llm)) == before and not llm.lo._busy.locked()


def test_D087_QA_english_then_french_request_shapes(llm) -> None:
    a = _m2(llm)
    r = llm.c.post(f"/api/runs/{_MS_REF}/alerts/{a['alert_id']}/model-opinion/llm", json={"lang": " EN "})
    assert r.status_code == 202, r.text
    assert _wait(llm, r.json()["job_id"])["status"] == "DONE"
    msgs = _chats(llm)[-1]["json"]["messages"]
    assert [m["role"] for m in msgs] == ["system", "user"] and msgs[0]["content"] == _notebook_en_prompt()
    r = llm.c.post(f"/api/runs/{_MS_REF}/alerts/{a['alert_id']}/model-opinion/llm", json={"lang": "fr"})
    assert _wait(llm, r.json()["job_id"])["status"] == "DONE"
    msgs = _chats(llm)[-1]["json"]["messages"]
    assert [m["role"] for m in msgs] == ["user"], "a French request must carry no system message"
    blob = json.dumps(_log(llm))
    from test_model_service import FAKE_KEY, FAKE_LLM_KEY

    assert FAKE_KEY not in blob and FAKE_LLM_KEY not in blob


# --------------------------------------------------------------------------- D-088
BANNED_EN = ("practice", "answer card", "we hid mistakes")


def test_D088_QA_no_old_wording_in_english_words_and_settings() -> None:
    words = (PROJECT_ROOT / "web" / "src" / "lib" / "words.ts").read_text(encoding="utf-8")
    # only the displayed strings (values), not identifiers/keys
    values = re.findall(r':\s*(?:"((?:[^"\\]|\\.)*)"|`([^`]*)`|\'((?:[^\'\\]|\\.)*)\')', words)
    shown = [next(v for v in g if v) for g in values if any(g)]
    hits = [s for s in shown if any(b in s.lower() for b in BANNED_EN)]
    assert not hits, hits[:20]
    for name in ("roles_v1.1.yaml", "accounts_settings_v1.1.yaml"):
        text = (PROJECT_ROOT / "config" / name).read_text(encoding="utf-8")
        body = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
        body = re.sub(r"practice\.(freeze|evaluate)", "", body)     # permission identifiers, not wording
        bad = [b for b in BANNED_EN if b in body.lower()]
        assert not bad, (name, bad)


def test_D088_QA_validation_and_practice_addresses_serve_the_app(tmp_path, monkeypatch) -> None:
    if not (PROJECT_ROOT / "web" / "dist" / "index.html").is_file():
        pytest.skip("web/dist not built")
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(tmp_path))
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        sign_in(c)
        for path in ("/validation", "/practice"):
            r = c.get(path)
            assert r.status_code == 200 and "<div id=\"root\">" in r.text.replace("'", '"'), path


# --------------------------------------------------------------------------- D-089
@pytest.fixture
def imp(tmp_path, monkeypatch):
    from conftest import make_app_settings

    runs, imports = tmp_path / "runs", tmp_path / "imports"
    runs.mkdir()
    imports.mkdir()
    monkeypatch.delenv("AEGIS_IMPORT_SETTINGS", raising=False)
    monkeypatch.setenv("AEGIS_APP_SETTINGS", str(make_app_settings(tmp_path / "settings").source_path))
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    monkeypatch.setenv("AEGIS_IMPORTS_DIR", str(imports))
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        sign_in(c)
        yield c, imports


def _post(c, files):
    mp = [("file", (n, d, "application/zip" if n.endswith(".zip") else "text/csv")) for n, d in files]
    return c.post("/api/imports", files=mp)


@pytest.mark.parametrize("name,data", [
    ("empty.csv", b""),
    ("binary.csv", bytes(range(256)) * 4),
    ("header_only.csv", b"DATAFLOW,KEY,FREQ,TIME_PERIOD,OBS_VALUE\n"),
    ("fake.zip", b"PK\x03\x04 not really a zip"),
    ("utf16.csv", "series_id,country\n".encode("utf-16")),
])
def test_D089_QA_bad_files_refused_plainly_nothing_saved(imp, name, data) -> None:
    c, imports = imp
    r = _post(c, [(name, data)])
    assert r.status_code in (400, 413, 422), (name, r.status_code, r.text[:300])
    body = r.json()
    msg = json.dumps(body)
    assert "Traceback" not in msg and "Error(" not in msg and "Exception" not in msg, msg
    assert list(imports.iterdir()) == [], "a refused file left something in the imports folder"


def test_D089_QA_five_files_refused(imp) -> None:
    c, imports = imp
    r = _post(c, [(f"f{i}.csv", b"a,b\n1,2\n") for i in range(5)])
    assert r.status_code in (400, 413, 422), r.text
    assert list(imports.iterdir()) == []
