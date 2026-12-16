"""Web API tests – batch B3 "Things to check" (docs/API.md §4, docs/05_UI_REDESIGN.md §6; owner: qa-tester).

FR-UI-02 (ranked alert list, filters), FR-UI-03 (alert detail: summary, chart, usual range),
FR-UI-12 (CSV download), FR-DET-08 (ranking order kept), FR-EXP-01/05 (summary shown verbatim),
FR-REV-03 (current decision = latest version), decisions D-044..D-048, NFR-07 (D-07: foreign host
-> JSON 400).

SAFETY
- The API reads a temporary COPY of the two official runs (AEGIS_RUNS_DIR); the real runs/ folder is
  never written. A decision is recorded only on a second, separate tmp copy.
- Expected values are read directly from the run files (stage4_alerts.json / .csv, stage2_clean.csv),
  independently of api/ and aegis.pipeline.runs.
- Nothing under data/sealed/ is read; freeze/evaluate/replay are never called.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import shutil
from collections import Counter
from pathlib import Path
from urllib.parse import quote

import pytest

from conftest import PROJECT_ROOT, sign_in

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

RUNS = PROJECT_ROOT / "runs"
REF_ID = "RUN-20261214-152919-reference-539c"
TEST_ID = "RUN-20261214-152922-test-592b"
OFFICIAL = {REF_ID: 61, TEST_ID: 82}
STATUSES = ["New", "Confirmed anomaly", "Expected movement", "False positive", "Deferred"]
ITEM_KEYS = {"alert_id", "rank", "severity", "country", "country_name", "series", "series_id", "period",
             "reason_code", "anomaly_code", "control_id", "method", "methods", "also_flagged", "score",
             "threshold", "value", "expected_low", "expected_high", "summary", "summary_fr", "explanation_status",
             "group_id", "group_size", "review_status", "moved_back_next_quarter"}
LIST_KEYS = {"run_id", "total", "filtered", "counts", "facets", "alerts"}
DETAIL_KEYS = {"run_id", "alert", "item", "group", "model_evidence", "review", "chart"}
CHART_KEYS = {"country", "country_name", "series", "series_id", "source", "points", "alert_point",
              "usual_range", "usual_range_source", "levels", "repeated_periods", "peers", "other_series"}
TOL = 1e-9
TRACEBACK_RE = re.compile(r"Traceback|File \".*\", line \d+|\.py\", line|Exception:|Error\(")

pytestmark = pytest.mark.skipif(not all((RUNS / r).is_dir() for r in OFFICIAL),
                                reason="official runs not present")


# --------------------------------------------------------------------------- fixtures / helpers
def _copy_official(dst: Path) -> Path:
    dst.mkdir(parents=True, exist_ok=True)
    for rid in OFFICIAL:
        shutil.copytree(RUNS / rid, dst / rid)
    return dst


def _snapshot(folder: Path) -> dict[str, tuple[int, int, str]]:
    return {p.relative_to(folder).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns,
                                               hashlib.sha256(p.read_bytes()).hexdigest())
            for p in folder.rglob("*") if p.is_file()}


@pytest.fixture(scope="module")
def runs_copy(tmp_path_factory) -> Path:
    return _copy_official(tmp_path_factory.mktemp("qa_b3_runs") / "runs")


@pytest.fixture
def client(runs_copy, monkeypatch):
    monkeypatch.delenv("AEGIS_APP_SETTINGS", raising=False)
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs_copy))
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        yield sign_in(c)  # V2 (D-076): reading needs a signed-in account


@pytest.fixture
def own_copy(tmp_path, monkeypatch):
    """A private copy (decisions / evidence are written here only) + a client reading it."""
    runs = _copy_official(tmp_path / "qa_b3_own" / "runs")
    monkeypatch.delenv("AEGIS_APP_SETTINGS", raising=False)
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(runs))
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        yield runs, sign_in(c)  # V2 (D-076)


def _json(path: Path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


_STORED: dict[str, dict] = {}


def stored(run_id: str) -> dict:
    """Alerts and groups exactly as written by the run (read from RUNS, never via the API)."""
    if run_id not in _STORED:
        p = _json(RUNS / run_id / "stage4_alerts.json")
        _STORED[run_id] = {"alerts": p["alerts"], "groups": {g["group_id"]: g for g in p.get("groups") or []}}
    return _STORED[run_id]


def ways_of(a: dict, groups: dict) -> set[str]:
    """Every way the quarter was flagged (D-045): own method + group methods + also_flagged."""
    ms = {a["method"]}
    g = groups.get(a.get("group_id"))
    if g:
        ms |= set(g.get("methods") or [])
    rv = a.get("reference_values") or {}
    ms |= {x["method"] for x in rv.get("also_flagged") or [] if x.get("method")}
    return ms


def clean_points(run_id: str) -> dict[str, list[tuple[str, float | None]]]:
    out: dict[str, list] = {}
    with open(RUNS / run_id / "stage2_clean.csv", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            v = row["value"].strip()
            out.setdefault(row["series_id"], []).append((row["period"], float(v) if v else None))
    for pts in out.values():
        pts.sort()
    return out


def _alerts(client, run_id: str, **params) -> dict:
    r = client.get(f"/api/runs/{run_id}/alerts", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _detail(client, run_id: str, alert_id: str) -> dict:
    r = client.get(f"/api/runs/{run_id}/alerts/{quote(alert_id, safe='')}")
    assert r.status_code == 200, (alert_id, r.text)
    return r.json()


def _no_traceback(resp) -> None:
    assert not TRACEBACK_RE.search(resp.text), f"error body leaks technical text: {resp.text[:300]}"


def _one_per_reason(run_id: str) -> list[dict]:
    seen: dict[str, dict] = {}
    for a in stored(run_id)["alerts"]:
        seen.setdefault(a["reason_code"], a)
    return list(seen.values())


DETAIL_CASES = [(rid, a["alert_id"]) for rid in OFFICIAL for a in _one_per_reason(rid)] \
    if all((RUNS / r).is_dir() for r in OFFICIAL) else []


# --------------------------------------------------------------------------- list: totals, order, text
@pytest.mark.parametrize("run_id", list(OFFICIAL))
def test_FR_UI_02_totals_and_severity_counts_match_run_files(client, run_id) -> None:
    body = _alerts(client, run_id)
    st = stored(run_id)["alerts"]
    assert set(body) == LIST_KEYS
    assert body["run_id"] == run_id
    assert body["total"] == body["filtered"] == len(body["alerts"]) == len(st) == OFFICIAL[run_id]
    sev = Counter(a["severity"] for a in st)
    assert body["counts"]["by_severity"] == {"High": sev["High"], "Medium": sev["Medium"], "Low": sev["Low"]}
    assert body["counts"]["by_status"] == {s: (len(st) if s == "New" else 0) for s in STATUSES}
    assert body["counts"]["decided"] == 0 and body["counts"]["open"] == len(st)
    for it in body["alerts"]:
        assert set(it) == ITEM_KEYS, sorted(set(it) ^ ITEM_KEYS)
    f = body["facets"]
    assert {c["code"] for c in f["countries"]} == {a["country"] for a in st}
    assert all(c["name"] and c["name"] != c["code"] for c in f["countries"]), f["countries"]
    assert set(f["periods"]) == {a["period"] for a in st}
    assert set(f["methods"]) == {a["method"] for a in st}
    assert set(f["reasons"]) == {a["reason_code"] for a in st}
    assert set(f["series"]) == {a["series"] for a in st}
    assert f["statuses"] == STATUSES


@pytest.mark.parametrize("run_id", list(OFFICIAL))
def test_FR_EXP_01_summary_shown_exactly_as_stored(client, run_id) -> None:
    by_id = {a["alert_id"]: a for a in stored(run_id)["alerts"]}
    body = _alerts(client, run_id)
    bad = [it["alert_id"] for it in body["alerts"] if it["summary"] != by_id[it["alert_id"]]["summary"]]
    assert not bad, f"summaries differ from the stored text: {bad[:5]}"
    # the detail answer carries the same text (alert + item)
    for aid in list(by_id)[:: max(1, len(by_id) // 10)]:
        d = _detail(client, run_id, aid)
        assert d["alert"]["summary"] == d["item"]["summary"] == by_id[aid]["summary"]


@pytest.mark.parametrize("run_id", list(OFFICIAL))
def test_FR_DET_08_default_order_is_the_stored_ranking(client, run_id) -> None:
    st = stored(run_id)["alerts"]
    body = _alerts(client, run_id)
    assert [it["alert_id"] for it in body["alerts"]] == [a["alert_id"] for a in st]
    ranks = [it["rank"] for it in body["alerts"]]
    assert ranks == [a["rank"] for a in st]
    assert ranks == sorted(ranks) and ranks[0] == 1
    assert sorted(set(ranks)) == list(range(1, max(ranks) + 1)), "ranking has gaps"
    # "sort=rank" keeps it; "-score" = highest first, items without a score last
    assert [it["alert_id"] for it in _alerts(client, run_id, sort="rank")["alerts"]] == [a["alert_id"] for a in st]
    scores = [it["score"] for it in _alerts(client, run_id, sort="-score")["alerts"]]
    with_s = [s for s in scores if s is not None]
    assert with_s == sorted(with_s, reverse=True)
    assert all(s is None for s in scores[len(with_s):])


@pytest.mark.parametrize("run_id", list(OFFICIAL))
def test_FR_UI_02_list_rows_equal_stored_fields(client, run_id) -> None:
    st = stored(run_id)
    by_id = {a["alert_id"]: a for a in st["alerts"]}
    for it in _alerts(client, run_id)["alerts"]:
        a = by_id[it["alert_id"]]
        for k in ("rank", "severity", "country", "series", "series_id", "period", "reason_code",
                  "anomaly_code", "control_id", "method", "score", "threshold", "explanation_status", "group_id"):
            assert it[k] == a[k], (it["alert_id"], k, it[k], a[k])
        assert it["value"] == a["observed_value"]
        er = a["expected_range"]
        assert [it["expected_low"], it["expected_high"]] == (er if er else [None, None])
        assert set(it["methods"]) == ways_of(a, st["groups"]) and it["methods"] == sorted(it["methods"])
        g = st["groups"].get(a["group_id"])
        assert it["group_size"] == (len(g["alert_ids"]) if g else 1)
        assert it["review_status"] == "New"


# --------------------------------------------------------------------------- filters
def _expected(run_id: str, pred) -> list[str]:
    st = stored(run_id)
    return [a["alert_id"] for a in st["alerts"] if pred(a, st["groups"])]


FILTER_CASES = [
    ("country=IT", {"country": "IT"}, lambda a, g: a["country"] == "IT"),
    ("country=fr,de (lower case, list)", {"country": "fr,de"}, lambda a, g: a["country"] in ("FR", "DE")),
    ("period range", {"period_from": "2016-Q1", "period_to": "2020-Q4"},
     lambda a, g: "2016-Q1" <= a["period"] <= "2020-Q4"),
    ("period_from only", {"period_from": "2023-Q1"}, lambda a, g: a["period"] >= "2023-Q1"),
    ("period_to only", {"period_to": "2015-Q4"}, lambda a, g: a["period"] <= "2015-Q4"),
    ("severity=High", {"severity": "High"}, lambda a, g: a["severity"] == "High"),
    ("severity=medium (lower case)", {"severity": "medium"}, lambda a, g: a["severity"] == "Medium"),
    ("method=M1 any way", {"method": "M1"}, lambda a, g: "M1" in ways_of(a, g)),
    ("method=m3 any way", {"method": "m3"}, lambda a, g: "M3" in ways_of(a, g)),
    ("method=M0", {"method": "M0"}, lambda a, g: "M0" in ways_of(a, g)),
    ("status=New", {"status": "New"}, lambda a, g: True),
    ("status=Deferred", {"status": "Deferred"}, lambda a, g: False),
    ("reason=POINT_SPIKE", {"reason": "POINT_SPIKE"}, lambda a, g: a["reason_code"] == "POINT_SPIKE"),
    ("reason list, lower case", {"reason": "point_drop,peer_divergence"},
     lambda a, g: a["reason_code"] in ("POINT_DROP", "PEER_DIVERGENCE")),
    ("series=RATIO", {"series": "RATIO"}, lambda a, g: a["series"] == "RATIO"),
    ("q=country name", {"q": "italy"}, lambda a, g: a["country"] == "IT" or "italy" in a["summary"].lower()),
    ("q=quarter", {"q": "2016-Q1"}, lambda a, g: "2016-q1" in " ".join(
        str(a.get(k) or "") for k in ("alert_id", "period", "summary")).lower()),
    ("combined", {"country": "FR", "severity": "High", "series": "CREDIT"},
     lambda a, g: a["country"] == "FR" and a["severity"] == "High" and a["series"] == "CREDIT"),
]


@pytest.mark.parametrize("run_id", list(OFFICIAL))
@pytest.mark.parametrize("name,params,pred", FILTER_CASES, ids=[c[0] for c in FILTER_CASES])
def test_FR_UI_02_each_filter_returns_only_matching_rows(client, run_id, name, params, pred) -> None:
    full = _alerts(client, run_id)
    body = _alerts(client, run_id, **params)
    got = [it["alert_id"] for it in body["alerts"]]
    assert got == _expected(run_id, pred), name
    assert body["filtered"] == len(got) and body["total"] == full["total"]
    # counts and facets always describe the WHOLE run, not the filtered rows
    assert body["counts"] == full["counts"] and body["facets"] == full["facets"]


def test_FR_UI_02_filters_actually_reduce_and_method_is_any_way(client) -> None:
    full = _alerts(client, TEST_ID)["total"]
    for p in ({"country": "IT"}, {"severity": "High"}, {"method": "M1"}, {"series": "RATIO"},
              {"reason": "POINT_SPIKE"}, {"period_from": "2023-Q1"}):
        n = _alerts(client, TEST_ID, **p)["filtered"]
        assert 0 < n < full, (p, n)
    # D-045: 'Found by M1' also lists alerts whose own method is not M1 (same quarter found by M1)
    m1 = _alerts(client, TEST_ID, method="M1")["alerts"]
    assert any(it["method"] != "M1" for it in m1), "method filter only matches the alert's own method"
    assert all("M1" in it["methods"] for it in m1)


def test_FR_UI_02_free_text_search_on_summary_words(client) -> None:
    a = stored(TEST_ID)["alerts"][5]
    word = "moved back"  # text used by summaries of a move reversed next quarter
    hits = _alerts(client, TEST_ID, q=word)["alerts"]
    assert all(word in it["summary"].lower() or word in it["alert_id"].lower() for it in hits)
    one = _alerts(client, TEST_ID, q=a["alert_id"])["alerts"]
    assert [it["alert_id"] for it in one] == [a["alert_id"]]
    assert _alerts(client, TEST_ID, q="zzz-no-such-text")["filtered"] == 0


@pytest.mark.parametrize("params,field", [
    ({"severity": "Huge"}, "severity"),
    ({"severity": "High,Urgent"}, "severity"),
    ({"status": "Maybe"}, "status"),
    ({"status": "confirmed"}, "status"),
    ({"period_from": "2016Q1"}, "period_from"),
    ({"period_to": "abc"}, "period_to"),
    ({"period_from": "2016-Q5"}, "period_from"),
    ({"sort": "colour"}, "sort"),
    ({"sort": "-nothing"}, "sort"),
])
def test_FR_UI_02_invalid_filter_is_422_with_field(client, params, field) -> None:
    r = client.get(f"/api/runs/{TEST_ID}/alerts", params=params)
    assert r.status_code == 422, (params, r.status_code, r.text[:200])
    assert r.headers["content-type"].startswith("application/json")
    body = r.json()
    assert isinstance(body["detail"], str) and body["detail"]
    assert [f["field"] for f in body["fields"]] == [field], body
    assert all(isinstance(f["message"], str) and f["message"] for f in body["fields"])
    _no_traceback(r)


@pytest.mark.parametrize("path", ["/alerts", "/alerts.csv", "/alerts/AN03-FR-CREDIT-2016Q1-M2"])
def test_FR_UI_02_unknown_run_is_404_json(client, path) -> None:
    r = client.get(f"/api/runs/RUN-19990101-000000-test-0000{path}")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    assert isinstance(r.json()["detail"], str)
    _no_traceback(r)


@pytest.mark.parametrize("alert_id", ["AN03-XX-CREDIT-2016Q1-M2", "nothing", "AN03-FR-CREDIT-2016Q1-M2x"])
def test_FR_UI_03_unknown_alert_is_404_json(client, alert_id) -> None:
    r = client.get(f"/api/runs/{TEST_ID}/alerts/{quote(alert_id, safe='')}")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    assert r.json()["detail"] == f"No alert with the ID {alert_id} in this check."
    _no_traceback(r)


# --------------------------------------------------------------------------- detail + chart
@pytest.mark.parametrize("run_id,alert_id", DETAIL_CASES, ids=[f"{r[-8:]}:{a}" for r, a in DETAIL_CASES])
def test_FR_UI_03_detail_one_alert_of_each_reason_code(client, run_id, alert_id) -> None:
    st = stored(run_id)
    a = next(x for x in st["alerts"] if x["alert_id"] == alert_id)
    d = _detail(client, run_id, alert_id)
    assert set(d) == DETAIL_KEYS and d["run_id"] == run_id
    # every stored field, unchanged (review_status = current decision, New here)
    for k, v in a.items():
        if k != "review_status":
            assert d["alert"][k] == v, (alert_id, k)
    assert d["alert"]["review_status"] == "New"
    assert d["alert"]["country_name"] and set(d["alert"]["methods"]) == ways_of(a, st["groups"])
    assert d["item"]["alert_id"] == alert_id and set(d["item"]) == ITEM_KEYS
    # group (FR-DET-08) and model evidence of the alert's ways
    g = st["groups"][a["group_id"]]
    assert d["group"]["group_id"] == g["group_id"] and d["group"]["rank"] == g["rank"] == a["rank"]
    assert d["group"]["alert_ids"] == g["alert_ids"]
    assert sorted(o["alert_id"] for o in d["group"]["other_alerts"]) == sorted(
        x for x in g["alert_ids"] if x != alert_id)
    assert {m["method"] for m in d["model_evidence"]} <= set(d["alert"]["methods"])
    assert a["method"] == "M0" or a["method"] in {m["method"] for m in d["model_evidence"]}
    assert d["review"] == {"current_status": "New", "latest": None, "history": []}
    # chart: the series of the cleaned dataset, the alert point, per-reason extras
    c = d["chart"]
    assert c is not None and set(c) >= CHART_KEYS
    assert c["series_id"] == a["series_id"] and c["source"] == "clean_dataset"
    exp_pts = clean_points(run_id).get(a["series_id"], [])
    assert [(p["period"], p["value"]) for p in c["points"]] == exp_pts
    assert c["alert_point"] == {"period": a["period"], "value": a["observed_value"]}
    rv = a.get("reference_values") or {}
    rc = a["reason_code"]
    if a["method"] == "M2":
        assert c["usual_range_source"] == "rebuilt_series"
    elif a["expected_range"]:
        assert c["usual_range_source"] == "stored_point"
        assert c["usual_range"] == [{"period": a["period"], "low": a["expected_range"][0],
                                     "high": a["expected_range"][1]}]
    else:
        assert c["usual_range_source"] is None and c["usual_range"] is None
    if rc == "PERSISTENT_SHIFT":
        assert c["levels"]["before"] == {"periods": rv["before_periods"], "mean": rv["before_mean"]}
        assert c["levels"]["after"] == {"periods": rv["after_periods"], "mean": rv["after_mean"]}
        assert c["levels"]["expected_after"]["mean"] == rv["expected_after_mean"]
    else:
        assert c["levels"] is None
    if rc == "STALE_SERIES":
        assert c["repeated_periods"] == rv["repeated_periods"] and c["repeated_periods"]
    else:
        assert c["repeated_periods"] is None
    if rc == "PEER_DIVERGENCE":
        assert [p["series_id"] for p in c["peers"]] == a["comparison_group"]
        clean = clean_points(run_id)
        for p in c["peers"]:
            assert [(x["period"], x["value"]) for x in p["points"]] == clean.get(p["series_id"], [])
        assert c["peer_changes"]["values"] == rv["peer_values"]
        assert c["peer_changes"]["median"] == rv["peer_median"]
    else:
        assert c["peers"] is None
    if rc == "CROSS_SERIES_INCONSISTENCY":
        assert c["other_series"]["series_id"] == rv["other_series_id"]
        assert [(x["period"], x["value"]) for x in c["other_series"]["points"]] == \
            clean_points(run_id)[rv["other_series_id"]]
    else:
        assert c["other_series"] is None


@pytest.mark.parametrize("run_id", list(OFFICIAL))
def test_D_044_every_M2_band_is_rebuilt_and_equals_stored_range(client, run_id) -> None:
    m2 = [a for a in stored(run_id)["alerts"] if a["method"] == "M2"]
    assert m2, "no M2 alert in the official run"
    bad = []
    for a in m2:
        c = _detail(client, run_id, a["alert_id"])["chart"]
        if c["usual_range_source"] != "rebuilt_series":
            bad.append((a["alert_id"], c["usual_range_source"]))
            continue
        band = c["usual_range"]
        assert len(band) > 1 and all(b["low"] <= b["high"] for b in band)
        periods = [b["period"] for b in band]
        assert periods == sorted(periods) and len(set(periods)) == len(periods)
        assert set(periods) <= {p for p, _ in clean_points(run_id)[a["series_id"]]}
        at = [b for b in band if b["period"] == a["period"]]
        lo, hi = sorted(a["expected_range"])
        if len(at) != 1 or abs(at[0]["low"] - lo) > TOL or abs(at[0]["high"] - hi) > TOL:
            bad.append((a["alert_id"], at, (lo, hi)))
    assert not bad, f"{len(bad)} M2 alerts without a matching rebuilt band: {bad[:5]}"
    expected = {REF_ID: 35, TEST_ID: 41}[run_id]
    assert len(m2) == expected  # D-047: 76 M2 alerts on the official runs


@pytest.mark.parametrize("run_id", list(OFFICIAL))
def test_FR_UI_03_chart_never_null_for_a_series_alert(client, run_id) -> None:
    for a in stored(run_id)["alerts"]:
        d = _detail(client, run_id, a["alert_id"])
        assert d["chart"] is not None, a["alert_id"]
        if a["method"] != "M2":
            assert d["chart"]["usual_range_source"] in (None, "stored_point"), a["alert_id"]


def test_FR_UI_03_run_level_AN08_listed_first_without_chart(own_copy) -> None:
    """Delete a blocker (input copy) on a private copy, rebuild evidence -> AN08 (EVIDENCE_GAP)."""
    from aegis.evidence.pack import build_evidence

    runs, c = own_copy
    run_dir = runs / REF_ID
    for f in (run_dir / "input").glob("*.sha256"):
        f.unlink()
    out = build_evidence(run_dir, trigger="manual")
    assert out["status"] == "INCOMPLETE"
    an08 = _json(run_dir / f"evidence_v{out['version']}" / "an08_alert.json")
    body = _alerts(c, REF_ID)
    assert body["total"] == OFFICIAL[REF_ID] + 1
    first = body["alerts"][0]
    assert first["alert_id"] == an08["alert_id"] and first["reason_code"] == "EVIDENCE_GAP"
    assert first["rank"] is None and first["summary"] == an08["summary"]
    assert [it["alert_id"] for it in body["alerts"][1:]] == [a["alert_id"] for a in stored(REF_ID)["alerts"]]
    d = _detail(c, REF_ID, an08["alert_id"])
    assert d["chart"] is None and d["group"] is None
    assert d["alert"]["summary"] == an08["summary"]
    # filter on the code finds it; the stored alerts files were not touched by the API
    assert [it["alert_id"] for it in _alerts(c, REF_ID, reason="EVIDENCE_GAP")["alerts"]] == [an08["alert_id"]]


# --------------------------------------------------------------------------- CSV + decisions
def _csv_lines(text: str) -> list[str]:
    return text.split("\n")[:-1] if text.endswith("\n") else text.split("\n")


@pytest.mark.parametrize("run_id", list(OFFICIAL))
def test_FR_UI_12_csv_is_stored_file_plus_current_decision(client, run_id) -> None:
    r = client.get(f"/api/runs/{run_id}/alerts.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert f'filename="{run_id}_alerts.csv"' in r.headers["content-disposition"]
    stored_lines = _csv_lines((RUNS / run_id / "stage4_alerts.csv").read_bytes().decode("utf-8"))
    got_lines = _csv_lines(r.content.decode("utf-8"))
    assert len(got_lines) == len(stored_lines) == OFFICIAL[run_id] + 1
    assert got_lines[0] == stored_lines[0] + ",current_decision"
    for g, s in zip(got_lines[1:], stored_lines[1:]):
        assert g == s + ",New", f"row differs from the stored bytes:\n{s[:120]}\n{g[:120]}"
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8"))))
    assert [x["alert_id"] for x in rows] == [a["alert_id"] for a in stored(run_id)["alerts"]]


def test_FR_REV_03_decision_changes_status_list_detail_and_csv(own_copy) -> None:
    from aegis.pipeline.review import record_decision

    runs, c = own_copy
    run_dir = runs / TEST_ID
    target = stored(TEST_ID)["alerts"][3]["alert_id"]
    csv_hash = hashlib.sha256((run_dir / "stage4_alerts.csv").read_bytes()).hexdigest()
    json_hash = hashlib.sha256((run_dir / "stage4_alerts.json").read_bytes()).hexdigest()
    record_decision(run_dir, {"alert_id": target, "status": "Expected movement", "reviewer_id": "qa-b3",
                              "reason": "QA test decision", "why_valid": "QA synthetic check"})
    body = _alerts(c, TEST_ID)
    row = next(it for it in body["alerts"] if it["alert_id"] == target)
    assert row["review_status"] == "Expected movement"
    assert body["counts"]["decided"] == 1 and body["counts"]["open"] == OFFICIAL[TEST_ID] - 1
    assert body["counts"]["by_status"]["Expected movement"] == 1
    flt = _alerts(c, TEST_ID, status="Expected movement")
    assert [it["alert_id"] for it in flt["alerts"]] == [target]
    assert _alerts(c, TEST_ID, status="New")["filtered"] == OFFICIAL[TEST_ID] - 1
    d = _detail(c, TEST_ID, target)
    assert d["review"]["current_status"] == "Expected movement"
    assert len(d["review"]["history"]) == 1 and d["review"]["latest"]["version"] == 1
    assert d["review"]["latest"]["reviewer_id"] == "qa-b3"
    # second decision -> version 2 is the current one
    record_decision(run_dir, {"alert_id": target, "status": "False positive", "reviewer_id": "qa-b3",
                              "reason": "QA second look", "feedback_label": "method_limitation"})
    d = _detail(c, TEST_ID, target)
    assert d["review"]["current_status"] == "False positive"
    assert [h["version"] for h in d["review"]["history"]] == [1, 2]
    # CSV: only the decided row changes, in the last column; the stored cells are unchanged
    lines = _csv_lines(c.get(f"/api/runs/{TEST_ID}/alerts.csv").content.decode("utf-8"))
    stored_lines = _csv_lines((run_dir / "stage4_alerts.csv").read_text(encoding="utf-8"))
    for g, s in zip(lines[1:], stored_lines[1:]):
        expect = "False positive" if f",{target}," in s else "New"
        assert g == f"{s},{expect}", s[:80]
    assert sum(1 for g in lines[1:] if g.endswith(",False positive")) == 1
    assert hashlib.sha256((run_dir / "stage4_alerts.csv").read_bytes()).hexdigest() == csv_hash
    assert hashlib.sha256((run_dir / "stage4_alerts.json").read_bytes()).hexdigest() == json_hash


# --------------------------------------------------------------------------- safety
@pytest.mark.parametrize("host", ["evil.example.com", "192.168.1.20:8501"])
def test_NFR_07_D07_foreign_host_is_json_400(client, host) -> None:
    for path in ("/api/health", f"/api/runs/{TEST_ID}/alerts", f"/api/runs/{TEST_ID}/alerts.csv", "/alerts"):
        r = client.get(path, headers={"Host": host})
        assert r.status_code == 400, (path, r.status_code)
        assert r.headers["content-type"].startswith("application/json"), r.headers["content-type"]
        body = r.json()
        assert set(body) == {"detail"} and isinstance(body["detail"], str) and body["detail"]
        assert "alert_id" not in r.text
        _no_traceback(r)


def test_NFR_06_GET_endpoints_never_write_the_runs_folder(client, runs_copy) -> None:
    before = _snapshot(runs_copy)
    for rid in OFFICIAL:
        _alerts(client, rid)
        for p in ({"country": "IT"}, {"method": "M2", "sort": "-score"}, {"q": "France"}):
            _alerts(client, rid, **p)
        client.get(f"/api/runs/{rid}/alerts", params={"severity": "bad"})
        for a in stored(rid)["alerts"]:
            _detail(client, rid, a["alert_id"])
        assert client.get(f"/api/runs/{rid}/alerts.csv").status_code == 200
        client.get(f"/api/runs/{rid}/alerts/no-such-alert")
    assert _snapshot(runs_copy) == before, "a GET wrote to the runs folder"
