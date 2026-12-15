"""Web API tests – batch B1 (docs/05_UI_REDESIGN.md §3, docs/API.md; owner: qa-tester).

FR-UI-01 (start page / last check), FR-UI-05 (run list), FR-UI-06 (evidence summary), NFR-02 (the API
only reshapes aegis results), NFR-07 (local only), plus the static host of the React build (web/dist).

SAFETY
- The API is pointed at a temporary COPY of the official runs (AEGIS_RUNS_DIR); the real runs/ folder
  is never written. Only GET requests are sent; evaluate/freeze/replay are never called.
- Nothing under data/sealed/ is read. evaluation.json is only used for its timestamp, never printed.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from conftest import PROJECT_ROOT, sign_in

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261214-152919-reference-539c"
TEST_ID = "RUN-20261214-152922-test-592b"
STAGES = ["load", "quality", "detect", "explain", "review", "evidence"]
LIST_KEYS = {"run_id", "started_at", "ended_at", "dataset", "run_by", "status", "recorded_status",
             "profile_version", "catalogue_version", "replay_of", "evidence_version", "completion_pct",
             "evidence_status", "alerts_total", "alerts_by_severity", "frozen", "evaluated"}
DETAIL_KEYS = {"run_id", "status", "recorded_status", "dataset", "run_by", "started_at", "ended_at",
               "profile_id", "profile_version", "catalogue_version", "checklist_version",
               "aegis_version", "replay_of", "retention_until", "failure_message", "input", "stages",
               "counts", "evidence", "frozen", "frozen_at", "evaluated", "evaluated_at", "replays"}
COUNT_KEYS = {"rows_loaded", "rows_excluded", "rows_clean", "alerts_total", "groups_total",
              "alerts_by_severity", "alerts_by_method", "review_status", "alerts_decided",
              "alerts_open", "decisions_recorded"}
EVIDENCE_KEYS = {"version", "versions", "status", "completion_pct", "threshold_pct", "missing_count",
                 "blockers", "status_reason", "controls"}
STAGE_ROW_KEYS = {"key", "status", "started_at", "ended_at", "duration_s", "rows_in", "rows_out",
                  "warnings", "message"}
TRACEBACK_RE = re.compile(r"Traceback|File \".*\", line \d+|\.py\", line|Exception:|Error\(")

pytestmark = pytest.mark.skipif(not (RUNS / REF_ID).is_dir() or not (RUNS / TEST_ID).is_dir(),
                                reason="official runs not present")


# --------------------------------------------------------------------------- fixtures
def _snapshot(folder: Path) -> dict[str, tuple[int, int]]:
    return {p.relative_to(folder).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in folder.rglob("*") if p.is_file()}


@pytest.fixture(scope="session")
def runs_copy(tmp_path_factory) -> Path:
    """A tmp copy of the three official runs only (the API reads it through AEGIS_RUNS_DIR). Never the
    whole runs/ folder: users start checks on the live app while the tests run."""
    dst = tmp_path_factory.mktemp("api_runs") / "runs"
    dst.mkdir()
    for rid in ("RUN-20261214-152919-reference-539c", "RUN-20261214-152922-test-592b",
                "RUN-20261214-152928-reference-7c3d"):
        if (RUNS / rid).is_dir():
            shutil.copytree(RUNS / rid, dst / rid)
    return dst


@pytest.fixture
def client(runs_copy, monkeypatch):
    monkeypatch.delenv("AEGIS_APP_SETTINGS", raising=False)
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs_copy))
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        yield sign_in(c)


def _json(path: Path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _run_facts(run_dir: Path) -> dict:
    """Expected numbers read directly from the run files (independent of aegis.pipeline.runs)."""
    payload = _json(run_dir / "stage4_alerts.json")
    alerts = payload["alerts"]
    by_sev = {"High": 0, "Medium": 0, "Low": 0}
    by_method: dict[str, int] = {}
    for a in alerts:
        by_sev[a["severity"]] = by_sev.get(a["severity"], 0) + 1
        by_method[a["method"]] = by_method.get(a["method"], 0) + 1
    evs = sorted(int(p.name.split("_v")[1]) for p in run_dir.glob("evidence_v*") if p.is_dir())
    comp = _json(run_dir / f"evidence_v{evs[-1]}" / "completeness.json")
    reviews = run_dir / "reviews.jsonl"
    n_reviews = (sum(1 for line in reviews.read_text(encoding="utf-8").splitlines() if line.strip())
                 if reviews.is_file() else 0)
    return {
        "alerts": alerts, "groups": payload.get("groups") or [], "by_sev": by_sev,
        "by_method": by_method, "evs": evs, "comp": comp, "n_reviews": n_reviews,
        "stage1": _json(run_dir / "stage1_load.json"),
        "stage2": _json(run_dir / "stage2_quality.json"),
        "run": _json(run_dir / "run.json"),
    }


def _no_traceback(resp) -> None:
    assert not TRACEBACK_RE.search(resp.text), f"error body leaks technical text: {resp.text[:300]}"


# --------------------------------------------------------------------------- health / list
def test_API_health(client) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["aegis_version"] and body["api_version"]
    assert r.headers.get("cache-control") == "no-store"


def test_FR_UI_05_api_runs_newest_first_with_documented_keys(client, runs_copy) -> None:
    r = client.get("/api/runs")
    assert r.status_code == 200
    rows = r.json()
    on_disk = sorted(p.name for p in runs_copy.iterdir() if p.is_dir() and p.name.startswith("RUN-"))
    assert sorted(x["run_id"] for x in rows) == on_disk
    for row in rows:
        assert set(row) == LIST_KEYS, f"{row['run_id']}: keys {sorted(set(row) ^ LIST_KEYS)}"
        assert "run_dir" not in row
    starts = [x["started_at"] or "" for x in rows]
    assert starts == sorted(starts, reverse=True), "runs are not newest first"
    # the local folder path is never sent to the browser
    assert str(runs_copy) not in r.text and runs_copy.as_posix() not in r.text
    by_id = {x["run_id"]: x for x in rows}
    for run_id in (REF_ID, TEST_ID):
        facts = _run_facts(runs_copy / run_id)
        row = by_id[run_id]
        assert row["alerts_total"] == len(facts["alerts"])
        assert row["alerts_by_severity"] == facts["by_sev"]
        assert row["evidence_version"] == facts["evs"][-1]
        assert row["evidence_status"] == facts["comp"]["status"]
        assert row["dataset"] == facts["run"]["dataset"]
    assert by_id[REF_ID]["alerts_total"] == 61 and by_id[TEST_ID]["alerts_total"] == 82
    assert by_id[REF_ID]["frozen"] is False and by_id[REF_ID]["evaluated"] is False
    assert by_id[TEST_ID]["frozen"] is True and by_id[TEST_ID]["evaluated"] is True


# --------------------------------------------------------------------------- run detail
@pytest.mark.parametrize("run_id,dataset,n_alerts,frozen", [
    (REF_ID, "reference", 61, False),
    (TEST_ID, "test", 82, True),
])
def test_FR_UI_01_api_run_detail_matches_run_files(client, runs_copy, run_id, dataset, n_alerts,
                                                   frozen) -> None:
    r = client.get(f"/api/runs/{run_id}")
    assert r.status_code == 200, r.text
    body = r.json()
    facts = _run_facts(runs_copy / run_id)
    assert set(body) == DETAIL_KEYS, sorted(set(body) ^ DETAIL_KEYS)
    assert body["run_id"] == run_id and body["dataset"] == dataset
    assert body["status"] == "COMPLETED"

    # 6 steps, fixed order, documented keys
    assert [s["key"] for s in body["stages"]] == STAGES
    for s in body["stages"]:
        assert STAGE_ROW_KEYS <= set(s) <= STAGE_ROW_KEYS | {"warning_messages"}  # D-18 adds warning_messages
    st = {s["key"]: s for s in body["stages"]}
    for k in ("load", "quality", "detect", "explain", "evidence"):
        assert st[k]["status"] == "done", (k, st[k])
    n_open = len(facts["alerts"]) if facts["n_reviews"] == 0 else None
    if n_open:
        assert st["review"]["status"] == "waiting"
    assert st["load"]["rows_out"] == facts["stage1"]["row_count"]

    # counts == run files
    c = body["counts"]
    assert set(c) == COUNT_KEYS
    assert c["alerts_total"] == len(facts["alerts"]) == n_alerts
    assert c["groups_total"] == len(facts["groups"])
    assert c["alerts_by_severity"] == facts["by_sev"]
    assert c["alerts_by_method"] == facts["by_method"]
    assert c["rows_loaded"] == facts["stage1"]["row_count"]
    assert c["rows_clean"] == facts["stage2"]["counts"]["rows_passed"]
    assert c["rows_excluded"] == facts["stage2"]["counts"]["rows_excluded"]
    assert c["decisions_recorded"] == facts["n_reviews"]
    assert sum(c["review_status"].values()) == n_alerts
    assert c["alerts_decided"] + c["alerts_open"] == n_alerts
    assert set(c["review_status"]) >= {"New", "Confirmed anomaly", "Expected movement",
                                       "False positive", "Deferred"}

    # evidence (latest version) == completeness.json
    e = body["evidence"]
    comp = facts["comp"]
    assert set(e) == EVIDENCE_KEYS
    assert e["versions"] == facts["evs"] and e["version"] == facts["evs"][-1]
    assert e["status"] == comp["status"] == "COMPLETE"
    assert e["completion_pct"] == pytest.approx(100.0)
    assert e["completion_pct"] >= e["threshold_pct"] >= 95.0
    assert e["blockers"] == comp["blockers"] == []
    assert e["missing_count"] == comp.get("missing_count")
    assert set(e["controls"]) >= {"EV-01", "EV-02", "EV-03", "EV-04"}
    for cid, res in e["controls"].items():
        expected = comp["controls"][cid]
        assert res == (expected.get("result") if isinstance(expected, dict) else expected)

    # frozen / evaluated flags and timestamps
    assert body["frozen"] is frozen and body["evaluated"] is frozen
    if frozen:
        assert body["frozen_at"] == _json(runs_copy / run_id / "frozen.json").get("frozen_at")
        assert body["evaluated_at"] == _json(runs_copy / run_id / "evaluation.json").get("evaluated_at")
        assert body["frozen_at"] and body["evaluated_at"]
    else:
        assert body["frozen_at"] is None and body["evaluated_at"] is None

    # input identity
    assert body["input"]["sha256"] == facts["stage1"]["sha256"]
    assert body["input"]["row_count"] == facts["stage1"]["row_count"]


def test_EV_04_api_reference_detail_shows_identical_replay(client, runs_copy) -> None:
    replays = sorted(runs_copy.joinpath(REF_ID).glob("replay_*.json"))
    if not replays:
        pytest.skip("no replay file in the official reference run")
    body = client.get(f"/api/runs/{REF_ID}").json()
    assert body["replays"]["count"] == len(replays)
    last = body["replays"]["last"]
    assert last["identical"] is True
    assert last["max_score_diff"] is not None and last["max_score_diff"] <= 1e-9


def test_API_partial_run_folder_is_shown_not_an_error(runs_copy, tmp_path, monkeypatch) -> None:
    """A run folder with nothing in it (crashed before stage 1) is listed and opened, never a 500."""
    root = tmp_path / "runs"
    shutil.copytree(runs_copy / REF_ID, root / REF_ID)
    (root / "RUN-20261214-235959-reference-dead").mkdir()
    monkeypatch.delenv("AEGIS_APP_SETTINGS", raising=False)
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(root))
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        sign_in(c)  # V2 (D-076): reading needs a signed-in account
        rows = c.get("/api/runs").json()
        assert {x["run_id"] for x in rows} == {REF_ID, "RUN-20261214-235959-reference-dead"}
        r = c.get("/api/runs/RUN-20261214-235959-reference-dead")
        assert r.status_code == 200, r.text
        body = r.json()
        assert [s["key"] for s in body["stages"]] == STAGES
        assert all(s["status"] == "not_run" for s in body["stages"])
        assert body["counts"]["alerts_total"] is None and body["evidence"]["version"] is None


def test_API_reads_never_write_the_runs_folder(client, runs_copy) -> None:
    before = _snapshot(runs_copy)
    for path in ("/api/health", "/api/runs", f"/api/runs/{REF_ID}", f"/api/runs/{TEST_ID}"):
        assert client.get(path).status_code == 200
    assert _snapshot(runs_copy) == before


# --------------------------------------------------------------------------- errors
@pytest.mark.parametrize("run_id", ["RUN-20990101-000000-reference-0000", "not-a-run", "RUN-..",
                                    "RUN-x%5c..%5cRUN-20261214-152919-reference-539c"])
def test_API_unknown_run_is_404_plain_detail(client, run_id) -> None:
    r = client.get(f"/api/runs/{run_id}")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")
    body = r.json()
    assert isinstance(body["detail"], str) and body["detail"]
    _no_traceback(r)


@pytest.mark.parametrize("path", ["/api/nope", "/api/runs/x/y/z", "/api/", "/api/health/extra"])
def test_API_unknown_api_path_is_404_json(client, path) -> None:
    r = client.get(path)
    assert r.status_code == 404, (path, r.status_code)
    assert r.headers["content-type"].startswith("application/json")
    assert isinstance(r.json()["detail"], str)
    _no_traceback(r)


def test_API_wrong_method_is_405_json(client) -> None:
    r = client.delete("/api/runs")
    assert r.status_code == 405
    assert isinstance(r.json()["detail"], str)
    _no_traceback(r)


def test_API_unexpected_error_is_500_generic_without_traceback(client, monkeypatch) -> None:
    import api.views as views

    def boom(*a, **k):
        raise RuntimeError("secret internal detail C:\\Users\\x\\file.py line 12")

    monkeypatch.setattr(views, "run_detail", boom)
    r = client.get(f"/api/runs/{REF_ID}")
    assert r.status_code == 500
    assert r.headers["content-type"].startswith("application/json")
    assert "secret internal detail" not in r.text and "RuntimeError" not in r.text
    assert isinstance(r.json()["detail"], str)
    _no_traceback(r)


@pytest.mark.parametrize("host", ["evil.example.com", "192.168.1.20", "aegis.attacker.net:8501"])
def test_NFR_07_foreign_host_header_refused(client, host) -> None:
    for path in ("/api/health", "/api/runs", "/"):
        r = client.get(path, headers={"Host": host})
        assert r.status_code == 400, (host, path, r.status_code)
        assert REF_ID not in r.text and "<div id=\"root\">" not in r.text
        _no_traceback(r)


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "localhost:8501", "127.0.0.1:8501"])
def test_NFR_07_local_host_header_accepted(client, host) -> None:
    assert client.get("/api/health", headers={"Host": host}).status_code == 200


# --------------------------------------------------------------------------- static React build
DIST = PROJECT_ROOT / "web" / "dist"
needs_dist = pytest.mark.skipif(not (DIST / "index.html").is_file(), reason="web/dist not built")


@needs_dist
@pytest.mark.parametrize("path", ["/", "/alerts", "/decide/x", "/decide/AN08-RUN-EVIDENCE-N%2FA",
                                  "/proof", "/practice", "/checks", "/timing-test", "/trends",
                                  "/settings", "/some/unknown/page"])
def test_FR_UI_spa_fallback_returns_index(client, path) -> None:
    r = client.get(path)
    assert r.status_code == 200, (path, r.status_code)
    assert r.headers["content-type"].startswith("text/html")
    assert r.text == (DIST / "index.html").read_text(encoding="utf-8")


@needs_dist
def test_FR_UI_sg_logo_served_as_png(client) -> None:
    r = client.get("/logos/sg-logo.png")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert r.content == (DIST / "logos" / "sg-logo.png").read_bytes()
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"


@needs_dist
def test_FR_UI_assets_served_with_right_content_types(client) -> None:
    js = sorted((DIST / "assets").glob("*.js"))
    css = sorted((DIST / "assets").glob("*.css"))
    assert js and css
    for f in js:
        r = client.get(f"/assets/{f.name}")
        assert r.status_code == 200
        assert r.headers["content-type"].split(";")[0] in ("text/javascript", "application/javascript")
        assert r.content == f.read_bytes()
    for f in css:
        r = client.get(f"/assets/{f.name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/css")
    for f in (DIST / "assets").glob("*.woff2"):
        r = client.get(f"/assets/{f.name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("font/woff2")


@needs_dist
@pytest.mark.parametrize("path", ["/assets/missing.js", "/logos/missing.png", "/missing.css",
                                  "/favicon.ico"])
def test_FR_UI_missing_static_file_is_404_not_html(client, path) -> None:
    r = client.get(path)
    assert r.status_code == 404
    assert "<div id=\"root\">" not in r.text
    assert r.headers["content-type"].startswith("application/json")


@needs_dist
@pytest.mark.parametrize("path", [
    "/..%2f..%2fREADME.md",
    "/..%2f..%2fapi%2fmain.py",
    "/assets/..%2f..%2f..%2fREADME.md",
    "/assets/..%5c..%5c..%5cREADME.md",
    "/logos/%2e%2e/%2e%2e/%2e%2e/README.md",
    "/%2e%2e%2f%2e%2e%2fconfig%2fapp_settings_v1.0.yaml",
    "/..%5c..%5crequirements.txt",
    "/C:%2fWindows%2fwin.ini",
    "/C:%5cWindows%5cwin.ini",
    "/%5c%5clocalhost%5cc$%5cWindows%5cwin.ini",
])
def test_FR_UI_path_traversal_refused(client, path) -> None:
    secret_files = [PROJECT_ROOT / "README.md", PROJECT_ROOT / "api" / "main.py",
                    PROJECT_ROOT / "requirements.txt", PROJECT_ROOT / "config" / "app_settings_v1.0.yaml"]
    r = client.get(path)
    assert r.status_code in (400, 404) or (
        r.status_code == 200 and r.text == (DIST / "index.html").read_text(encoding="utf-8")), \
        (path, r.status_code)
    for f in secret_files:
        if f.is_file():
            assert r.content != f.read_bytes(), f"{path} served {f.name}"
    assert "[fonts]" not in r.text.lower() and "extensions" not in r.text.lower()  # win.ini markers
    _no_traceback(r)


@needs_dist
def test_FR_UI_index_html_is_not_cached_and_assets_are(client) -> None:
    r = client.get("/")
    assert "no-cache" in r.headers.get("cache-control", "")
    js = sorted((DIST / "assets").glob("*.js"))[0]
    assert "immutable" in client.get(f"/assets/{js.name}").headers.get("cache-control", "")
