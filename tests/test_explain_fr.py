"""French display text of the alert explanations and French control names (decision D-086; owner:
pipeline-engineer).

The official explanation stays the English ``summary`` saved in stage4_alerts.json. ``summary_fr`` and
``name_fr`` are computed on demand by the API (aegis/pipeline/explain_fr.py, config/french_texts_v1.0.yaml)
and never written to a run file. Every saved run under runs/ is only READ here (stage4_alerts.json and
config_snapshot/ are run outputs, not the sealed register); API calls go to a private copy and the real
runs/ folder is checked byte-identical before and after.
SRS: FR-EXP-03 (<= max_words, template per reason code, no forbidden word), NFR-01 (settings in config),
CLAUDE.md rule 5 (an alert is a possible issue, never a confirmed error).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest
import yaml

from conftest import PROJECT_ROOT

from aegis.config import load_profile
from aegis.pipeline import explain_fr
from aegis.pipeline.explain import TEMPLATES, fmt_score, fmt_threshold
from aegis.pipeline.explain_fr import control_name_fr, load_french_texts, summary_fr

RUNS = PROJECT_ROOT / "runs"
FR_FILE = PROJECT_ROOT / "config" / "french_texts_v1.0.yaml"
PRACTICE_ID = "RUN-20261215-145950-test-4bf3"          # official practice run (profile v1.1)
NNBSP, NBSP = " ", " "

CONTROLS_FR = {
    "LD-01": "Schéma", "LD-02": "Types et formats", "LD-03": "Intégrité de la source", "LD-04": "Nombre de lignes",
    "LD-05": "Âge des données", "DQ-01": "Complétude", "DQ-02": "Unicité", "DQ-03": "Validité",
    "DQ-04": "Fraîcheur", "DQ-05": "Réconciliation", "DT-01": "Variation inhabituelle", "DT-02": "Série figée",
    "DT-03": "Cohérence entre séries", "DT-04": "Divergence par rapport aux pairs", "EX-01": "Explication complète",
    "RV-01": "Revue complète", "RV-02": "Suivi des alertes différées",
    "RV-03": "Échantillonnage des propositions acceptées", "EV-01": "Complétude des preuves",
    "EV-02": "Éléments bloquants", "EV-03": "Vérification d'intégrité", "EV-04": "Reproduction",
    "HR-01": "Effectif paie et effectif du système Ressources Humaines",
    "HR-02": "Cohérence des entrées et des sorties", "HR-03": "Minimisation des données personnelles",
    "FIN-01": "Équilibre de la balance", "FIN-02": "Réconciliation intragroupe",
    "FIN-03": "Validité des taux de change", "REG-01": "Taxonomie réglementaire",
    "REG-02": "Cohérence entre états", "REG-03": "Usage des valeurs par défaut",
}
ENGLISH_LEFTOVERS = ("moved from", "needs review", "above the limit", "above the alert limit", " for ", " the ",
                     "quarter", "This ", "It may", "scores", "changed by", "peer countries", "Detection",
                     "versus", "usually", "Stands out", "lasted")
DECIMAL_POINT = re.compile(r"\d\.\d")


def _json(p: Path):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def _snapshot(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def _run_profile(run_dir: Path):
    snaps = sorted((run_dir / "config_snapshot").glob("profile_*.yaml"))
    return load_profile(snaps[0])


@pytest.fixture(scope="module")
def fr() -> dict:
    return load_french_texts(FR_FILE)


@pytest.fixture(autouse=True)
def _default_settings(monkeypatch):
    monkeypatch.delenv(explain_fr.ENV_VAR, raising=False)


def _fr_num(x: str) -> str:
    """Expected French writing of an English-formatted number (same rule as the module, written out)."""
    sign = x[0] if x[:1] in "+-" else ""
    body = x[len(sign):]
    ip, _, dp = body.partition(".")
    groups = []
    while len(ip) > 3:
        groups.insert(0, ip[-3:])
        ip = ip[:-3]
    groups.insert(0, ip)
    return sign + NNBSP.join(groups) + ("," + dp if dp else "")


def _check_text(a: dict, text: str, fr: dict, max_words: int) -> list[str]:
    """Problems of one French text (empty list = fine)."""
    p = []
    if not text or not text.strip():
        return ["empty"]
    if len(text.split()) > max_words:
        p.append(f"{len(text.split())} words")
    low = text.lower()
    for w in fr["forbidden_words"]:
        if re.search(r"\b" + re.escape(w.lower()), low):
            p.append(f"forbidden {w}")
    for w in ENGLISH_LEFTOVERS:
        if w in text:
            p.append(f"English '{w}'")
    if DECIMAL_POINT.search(text.replace("completeness.json", "")):
        p.append("decimal point")
    if "None" in text or "nan" in low.split():
        p.append("None/nan")
    if a.get("method") not in ("M0", "EV") and a.get("score") is not None and a.get("threshold") is not None:
        if _fr_num(fmt_score(a["score"])) not in text:
            p.append(f"score {fmt_score(a['score'])} not quoted")
        if _fr_num(fmt_threshold(a["threshold"])) not in text:
            p.append(f"threshold {fmt_threshold(a['threshold'])} not quoted")
    if re.search(r"\b\d{4}-Q[1-4]\b", text):
        p.append("quarter not in French form")
    return p


# --------------------------------------------------------------------------- settings
def test_settings_file_is_valid_and_versioned(fr) -> None:
    raw = FR_FILE.read_text(encoding="utf-8")
    assert raw.startswith("# AEGIS French display texts v1.0 (decision D-086")
    assert "DISPLAY ONLY" in raw
    assert fr["version"] == "1.0" and int(fr["max_words"]) == 80
    assert fr["number_format"]["decimal_separator"] == ","
    assert fr["number_format"]["thousands_separator"] == NNBSP


def test_the_31_control_names_exactly(fr) -> None:
    assert fr["controls"] == CONTROLS_FR
    for cid, name in CONTROLS_FR.items():
        assert control_name_fr(cid) == name
        assert control_name_fr(cid.lower()) == name
    assert control_name_fr("XX-99") is None and control_name_fr(None) is None


def test_every_catalogue_control_has_a_french_name() -> None:
    for cat in sorted((PROJECT_ROOT / "config").glob("control_catalogue_v*.yaml")):
        ids = [c["id"] for c in yaml.safe_load(cat.read_text(encoding="utf-8"))["controls"]]
        assert ids and all(i in CONTROLS_FR for i in ids), cat.name


def test_every_profile_country_and_series_has_french_names(fr) -> None:
    for p in sorted((PROJECT_ROOT / "config").glob("profile_*.yaml")):
        prof = load_profile(p)
        assert set(prof.countries) <= set(fr["countries"]), p.name
        assert set(prof.series) <= set(fr["series"]), p.name


def test_one_french_template_per_english_template() -> None:
    assert set(explain_fr.TEMPLATES_FR) == set(TEMPLATES)


# --------------------------------------------------------------------------- the user's example
def test_exact_text_of_the_practice_run_cross_series_alert(fr) -> None:
    run = RUNS / PRACTICE_ID
    if not run.is_dir():
        pytest.skip("official practice run not present")
    a = next(x for x in _json(run / "stage4_alerts.json")["alerts"]
             if x["reason_code"] == "CROSS_SERIES_INCONSISTENCY" and x["country"] == "FR" and x["period"] == "2016-Q1")
    assert a["summary"].startswith("For France in 2016-Q1, FR.CREDIT moved from 4288.51 to 5463.81")
    got = summary_fr(a, _run_profile(run), fr)
    expected = (f"Pour la France au T1 2016, FR.CREDIT est passé de 4{NNBSP}288,51 à 5{NNBSP}463,81 et FR.RATIO "
                f"de 194,70 à 193,60. Ensemble, ils impliquent une variation du PIB de +28,13{NBSP}% en un "
                f"trimestre. Une variation de 28,13{NBSP}% dépasse la limite de 6{NBSP}%, les deux séries ne "
                f"sont donc peut-être pas cohérentes. Ce point doit être revu.")
    assert got == expected
    # read the same way as the user saw it (ordinary spaces)
    assert got.replace(NNBSP, " ").replace(NBSP, " ") == (
        "Pour la France au T1 2016, FR.CREDIT est passé de 4 288,51 à 5 463,81 et FR.RATIO de 194,70 à 193,60. "
        "Ensemble, ils impliquent une variation du PIB de +28,13 % en un trimestre. Une variation de 28,13 % "
        "dépasse la limite de 6 %, les deux séries ne sont donc peut-être pas cohérentes. Ce point doit être revu.")


# --------------------------------------------------------------------------- every saved alert
def _saved_alert_files() -> list[Path]:
    return sorted(RUNS.glob("RUN-*/stage4_alerts.json")) + sorted(RUNS.glob("RUN-*/evidence_v*/an08_alert.json"))


def test_every_alert_of_every_saved_run_gets_a_french_text(fr) -> None:
    files = _saved_alert_files()
    if not files:
        pytest.skip("no saved run")
    before = {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    seen: dict[str, int] = {}
    problems = []
    for f in files:
        run_dir = f.parent if f.name == "stage4_alerts.json" else f.parent.parent
        prof = _run_profile(run_dir)
        doc = _json(f)
        alerts = doc["alerts"] if isinstance(doc, dict) and "alerts" in doc else [doc]
        for a in alerts:
            copy = json.loads(json.dumps(a))
            text = summary_fr(a, prof, fr)
            assert a == copy, "summary_fr changed the alert"
            seen[a["reason_code"]] = seen.get(a["reason_code"], 0) + 1
            for p in _check_text(a, text or "", fr, int(prof.explanation.max_words)):
                problems.append(f"{run_dir.name} {a['alert_id']}: {p}")
    assert not problems, "\n".join(problems[:30])
    # the reason codes that occur in the saved runs (all 12 are covered with the synthetic alerts below)
    assert {"POINT_SPIKE", "POINT_DROP", "PERSISTENT_SHIFT", "PEER_DIVERGENCE", "CROSS_SERIES_INCONSISTENCY",
            "STALE_SERIES", "DUPLICATE", "MISSING_PERIOD", "MISSING_VALUE"} <= set(seen)
    assert before == {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}, "a run file was changed"


def test_every_alert_of_the_fixture_runs_gets_a_french_text(fr, reference_run, test_run) -> None:
    seen = set()
    problems = []
    for res, _sec in (reference_run, test_run):
        run_dir = Path(res.run_dir)
        prof = _run_profile(run_dir)
        for a in _json(run_dir / "stage4_alerts.json")["alerts"]:
            seen.add(a["reason_code"])
            for p in _check_text(a, summary_fr(a, prof, fr) or "", fr, int(prof.explanation.max_words)):
                problems.append(f"{a['alert_id']}: {p}")
    assert not problems, "\n".join(problems[:30])
    assert len(seen) >= 8


# --------------------------------------------------------------------------- synthetic alerts (all 12 codes)
@pytest.fixture(scope="module")
def prof():
    return load_profile(PROJECT_ROOT / "config" / "profile_bis_credit_v1.2.yaml")


def _base(**over) -> dict:
    a = {"alert_id": "X", "country": "FR", "series": "RATIO", "series_id": "FR.RATIO", "period": "2020-Q2",
         "method": "M0", "reason_code": "OUT_OF_LIMITS", "severity": "High", "score": None, "threshold": None,
         "observed_value": 1234.5, "reference_values": {"limits": {"min": 0, "max": 1000}}}
    a.update(over)
    return a


SYNTHETIC = {
    "OUT_OF_LIMITS": _base(),
    "EVIDENCE_GAP": _base(country="RUN", series="EVIDENCE", series_id="RUN.EVIDENCE", period="N/A", method="EV",
                          reason_code="EVIDENCE_GAP", score=88.5, threshold=95.0,
                          reference_values={"evidence_version": 2, "completion_pct": 88.5, "threshold_pct": 95.0,
                                            "missing_required_count": 3, "blockers": ["environment"],
                                            "missing_items": ["a", "b", "c"]}),
    "EVIDENCE_GAP_stage4": _base(country="RUN", series="EVIDENCE", series_id="RUN.EVIDENCE", period="N/A",
                                 method="EV", reason_code="EVIDENCE_GAP",
                                 reference_values={"missing": ["a", "b", "c", "d", "e"]}),
    "UNUSUAL_COMBINATION": _base(method="M5", reason_code="UNUSUAL_COMBINATION", score=0.77, threshold=0.7,
                                 reference_values={"standout_feature": "peer_dev_credit", "features": {
                                     "peer_dev_credit": {"kind": "peer_deviation", "series": "CREDIT", "unit_label": "%",
                                                         "value": 3.2, "usual_low": -1.1, "usual_high": 1.4},
                                     "change_ratio": {"kind": "change", "series": "RATIO", "value": 1.0,
                                                      "usual_low": -1, "usual_high": 1}}}),
    "PERSISTENT_SHIFT": _base(series="CREDIT", series_id="FR.CREDIT", method="M3", reason_code="PERSISTENT_SHIFT",
                              score=9.43, threshold=3.5,
                              reference_values={"before_mean": 4214.56, "after_mean": 5566.19,
                                                "expected_after_mean": 4384.01, "signed_relative_shift": 0.27,
                                                "before_periods": ["a"] * 4, "after_periods": ["b"] * 4,
                                                "change_period": "2016-Q1", "duration_quarters": 4,
                                                "also_flagged": [{"method": "M2"}]}),
}


@pytest.mark.parametrize("name", sorted(SYNTHETIC))
def test_synthetic_alerts(fr, prof, name) -> None:
    a = SYNTHETIC[name]
    text = summary_fr(a, prof, fr)
    assert text, name
    assert not _check_text(a, text, fr, 80), (name, _check_text(a, text, fr, 80), text)


def test_synthetic_texts_say_what_they_should(fr, prof) -> None:
    t = summary_fr(SYNTHETIC["OUT_OF_LIMITS"], prof, fr)
    assert t.startswith("Au T2 2020, le crédit au secteur privé non financier (% du PIB) de la France vaut "
                        f"1{NNBSP}234,5, au-dessus du maximum de 1{NNBSP}000 fixé dans le profil.")
    t = summary_fr(SYNTHETIC["EVIDENCE_GAP"], prof, fr)
    assert f"88,50{NBSP}% des éléments applicables" in t and f"(limite 95{NBSP}%)" in t and "environment" in t
    t = summary_fr(SYNTHETIC["EVIDENCE_GAP_stage4"], prof, fr)
    assert t.startswith(f"Il manque 5 élément(s) requis") and "et 2 autre(s)" in t
    t = summary_fr(SYNTHETIC["PERSISTENT_SHIFT"], prof, fr)
    assert t.startswith("Dès le T1 2016,") and f"(+27{NBSP}%)" in t and t.endswith(
        "D'autres contrôles ont aussi signalé cet épisode.")
    t = summary_fr(SYNTHETIC["UNUSUAL_COMBINATION"], prof, fr)
    assert "par rapport à la médiane des pays comparables" in t and f"+3,20{NBSP}%" in t


def test_unknown_reason_uses_the_french_fallback(fr, prof) -> None:
    t = summary_fr(_base(reason_code="SOMETHING_NEW", method="M2", score=4.25, threshold=3.5), prof, fr)
    assert t.endswith("Ce point doit être revu.") and "le score z robuste" in t and "4,25" in t


def test_no_french_text_when_a_name_is_missing_or_settings_broken(fr, prof) -> None:
    fr2 = dict(fr, countries={k: v for k, v in fr["countries"].items() if k != "FR"})
    assert summary_fr(_base(), prof, fr2) is None              # profile has FR, French list does not
    assert summary_fr(_base(), None, fr) is None
    assert summary_fr("not an alert", prof, fr) is None          # type: ignore[arg-type]
    fr3 = dict(fr, forbidden_words=["crédit"])                    # a forbidden word in the text -> None
    assert summary_fr(_base(), prof, fr3) is None


def test_long_texts_are_cut_to_the_limit(fr, prof) -> None:
    a = _base(reason_code="EVIDENCE_GAP", method="EV", country="RUN", series="EVIDENCE",
              reference_values={"evidence_version": 1, "completion_pct": 50.0, "threshold_pct": 95.0,
                                "missing_required_count": 9, "blockers": [f"blocker_{i}" for i in range(40)]})
    t = summary_fr(a, prof, fr)
    assert t and len(t.split()) == 80


def test_broken_or_missing_settings_file_gives_none(tmp_path, monkeypatch, prof) -> None:
    bad = tmp_path / "fr_bad.yaml"
    bad.write_text("french_texts: [this is: not valid", encoding="utf-8")
    monkeypatch.setenv(explain_fr.ENV_VAR, str(bad))
    assert explain_fr.get_french_texts() is None
    assert summary_fr(_base(), prof) is None and control_name_fr("DT-03") is None
    monkeypatch.setenv(explain_fr.ENV_VAR, str(tmp_path / "missing.yaml"))
    assert explain_fr.get_french_texts() is None
    incomplete = tmp_path / "fr_incomplete.yaml"
    incomplete.write_text("french_texts:\n  version: '9'\n", encoding="utf-8")
    monkeypatch.setenv(explain_fr.ENV_VAR, str(incomplete))
    assert explain_fr.get_french_texts() is None
    with pytest.raises(explain_fr.FrenchTextsError):
        load_french_texts(incomplete)


# --------------------------------------------------------------------------- API
@pytest.fixture
def api(tmp_path, monkeypatch):
    if not (RUNS / PRACTICE_ID).is_dir():
        pytest.skip("official practice run not present")
    from test_api_b6 import _client, make_scratch

    real_before = _snapshot(RUNS / PRACTICE_ID)
    sc = make_scratch(tmp_path / "pe_fr", run_ids=[PRACTICE_ID])
    copy_before = _snapshot(sc["runs"] / PRACTICE_ID)
    with _client(sc, monkeypatch) as c:
        yield c, sc
    assert _snapshot(sc["runs"] / PRACTICE_ID) == copy_before, "the API wrote into the run folder"
    assert _snapshot(RUNS / PRACTICE_ID) == real_before, "real runs/ was changed"


def test_api_alerts_carry_summary_fr(api) -> None:
    c, sc = api
    r = c.get(f"/api/runs/{PRACTICE_ID}/alerts")
    assert r.status_code == 200, r.text
    items = r.json()["alerts"]
    assert items and all(isinstance(x.get("summary_fr"), str) and x["summary_fr"] for x in items)
    stored = {a["alert_id"]: a["summary"] for a in _json(sc["runs"] / PRACTICE_ID / "stage4_alerts.json")["alerts"]}
    assert all(x["summary"] == stored[x["alert_id"]] for x in items if x["alert_id"] in stored)
    cross = next(x for x in items if x["reason_code"] == "CROSS_SERIES_INCONSISTENCY" and x["country"] == "FR"
                 and x["period"] == "2016-Q1")
    assert cross["summary_fr"].startswith("Pour la France au T1 2016, FR.CREDIT est passé de")
    d = c.get(f"/api/runs/{PRACTICE_ID}/alerts/{cross['alert_id']}")
    assert d.status_code == 200
    body = d.json()
    assert body["alert"]["summary_fr"] == body["item"]["summary_fr"] == cross["summary_fr"]
    assert body["alert"]["summary"] == stored[cross["alert_id"]]
    # French words can be searched too
    q = c.get(f"/api/runs/{PRACTICE_ID}/alerts", params={"q": "pays comparables"}).json()
    assert q["filtered"] > 0 and all("pays comparables" in x["summary_fr"] for x in q["alerts"])
    # downloads are unchanged: no French column
    csv_text = c.get(f"/api/runs/{PRACTICE_ID}/alerts.csv").text
    assert "summary_fr" not in csv_text and "Ce point doit être revu" not in csv_text


def test_api_control_names_fr(api) -> None:
    c, _sc = api
    cat = c.get("/api/catalogue").json()
    assert cat["controls"] and all(x["name_fr"] == CONTROLS_FR[x["id"]] for x in cat["controls"])
    assert all(isinstance(x["name"], str) and x["name"] for x in cat["controls"])   # English kept
    rr = c.get(f"/api/review-rules?run_id={PRACTICE_ID}").json()
    assert rr["controls"] and all(x["name_fr"] == CONTROLS_FR[x["id"]] for x in rr["controls"])
    ev = c.get(f"/api/runs/{PRACTICE_ID}/evidence").json()
    assert ev["controls"] and all(v["name_fr"] == CONTROLS_FR[k] for k, v in ev["controls"].items())
    run = c.get(f"/api/runs/{PRACTICE_ID}").json()
    lc = run["input"]["load_checks"]
    assert lc and all(x["name_fr"] == CONTROLS_FR[x["control_id"]] for x in lc)


def test_api_reviewer_time_alerts_carry_summary_fr(api) -> None:
    c, _sc = api
    r = c.post("/api/reviewer-time/sessions", json={"run_id": PRACTICE_ID, "reviewer_id": "pe-fr",
                                                    "format_order": "AB", "n_alerts": 10, "label": "rehearsal"})
    assert r.status_code == 201, r.text
    sid = r.json()["session_id"]
    b = c.get(f"/api/reviewer-time/sessions/{sid}/alerts", params={"format": "B"})
    assert b.status_code == 200
    assert len(b.json()) == 10 and all(x["summary_fr"] for x in b.json())
    a = c.get(f"/api/reviewer-time/sessions/{sid}/alerts", params={"format": "A"}).json()
    assert a and all("summary_fr" not in x and "summary" not in x for x in a)   # format A shows no text


def test_api_with_broken_french_settings_still_answers(api, tmp_path, monkeypatch) -> None:
    c, _sc = api
    bad = tmp_path / "fr_broken.yaml"
    bad.write_text("french_texts: {controls: [", encoding="utf-8")
    monkeypatch.setenv(explain_fr.ENV_VAR, str(bad))
    r = c.get(f"/api/runs/{PRACTICE_ID}/alerts")
    assert r.status_code == 200 and all(x["summary_fr"] is None for x in r.json()["alerts"])
    aid = r.json()["alerts"][0]["alert_id"]
    d = c.get(f"/api/runs/{PRACTICE_ID}/alerts/{aid}")
    assert d.status_code == 200 and d.json()["alert"]["summary_fr"] is None
    cat = c.get("/api/catalogue")
    assert cat.status_code == 200 and all(x["name_fr"] is None for x in cat.json()["controls"])
    assert c.get(f"/api/runs/{PRACTICE_ID}/evidence").status_code == 200
    assert c.get(f"/api/runs/{PRACTICE_ID}").status_code == 200


def test_llm_answer_gets_french_control_names() -> None:
    from api.llm_opinion import with_french_names

    llm = {"control_id": "DT-03", "aegis_control_id": "DT-01", "control_name": "x"}
    out = with_french_names(llm)
    assert out["control_name_fr"] == "Cohérence entre séries" and out["aegis_control_name_fr"] == "Variation inhabituelle"
    assert out["control_name_en"] == "Cross-series consistency" and out["aegis_control_name_en"] == "Unusual change"
    assert (out["stage_en"], out["stage_fr"]) == ("3. Detection", "3. Détection")
    assert "control_name_fr" not in llm and with_french_names(None) is None


def test_model_opinion_controls_get_the_team_french_names() -> None:
    from api.model_service import _team_french_names

    engines = [{"engine": "xlmr", "top": [{"control_id": "DT-04", "name_fr": "autre nom"},
                                          {"control_id": "GV-07", "name_fr": "Validation du modèle"},
                                          {"control_id": "dq-01", "name_fr": None}]}]
    _team_french_names(engines)
    assert [x["name_fr"] for x in engines[0]["top"]] == ["Divergence par rapport aux pairs", "Validation du modèle",
                                                          "Complétude"]
