"""UI smoke and behaviour tests (FR-UI-01..12) with streamlit.testing.v1.AppTest (no server started).

Runs root: the app reads it from config/app_settings (no override yet, qa D-03). Until an override
exists the tests patch ``aegis.config.load_app_settings`` in-process so the app reads a tmp runs
folder (empty -> sample fixture; or the session's real reference/test runs).
SAFETY: the "Open error register and compare" button is never clicked; evaluate() is never called.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from conftest import PROJECT_ROOT, make_app_settings

APP = PROJECT_ROOT / "app"
PAGES = ["Home.py", "pages/1_Alerts.py", "pages/2_Review.py", "pages/3_Evidence.py", "pages/4_Runs.py",
         "pages/5_Evaluation.py", "pages/6_Reviewer_time_test.py", "pages/7_Monitoring.py",
         "pages/8_Governance.py"]
BANNER = "possible issue"
TIMEOUT = 120

st_testing = pytest.importorskip("streamlit.testing.v1")


def _texts(at) -> str:
    parts = []
    for kind in ("markdown", "caption", "info", "warning", "error", "success", "title", "subheader",
                 "header", "text"):
        for el in getattr(at, kind, []):
            parts.append(str(getattr(el, "value", "")))
    return "\n".join(parts)


@pytest.fixture
def point_app_at(monkeypatch):
    """Factory: point_app_at(app_settings) – the app (state.app_settings) then reads that runs folder."""
    import streamlit as st

    import aegis.config as config

    if str(APP) not in sys.path:
        sys.path.insert(0, str(APP))

    def _point(app_settings):
        monkeypatch.setattr(config, "load_app_settings", lambda path=None: app_settings)
        st.cache_resource.clear()
        st.cache_data.clear()

    yield _point
    st.cache_resource.clear()
    st.cache_data.clear()


def _run_page(page: str, state: dict | None = None):
    at = st_testing.AppTest.from_file(str(APP / page), default_timeout=TIMEOUT)
    for k, v in (state or {}).items():
        at.session_state[k] = v
    at.run()
    return at


def _no_exception(at, page: str) -> None:
    assert not at.exception, f"{page}: " + "; ".join(str(e.value) for e in at.exception)


# ------------------------------------------------------------------ (a) sample fixture

@pytest.mark.parametrize("page", PAGES)
def test_FR_UI_pages_start_on_sample_fixture(page, tmp_path, point_app_at) -> None:
    point_app_at(make_app_settings(tmp_path / "empty"))  # empty runs folder -> sample fixture
    at = _run_page(page)
    _no_exception(at, page)
    if page != "Home.py":
        assert "sample" in _texts(at).lower(), f"{page}: no 'Sample data' notice on fixture data"


# ------------------------------------------------------------------ (b) real runs in a tmp runs folder

@pytest.mark.parametrize("page", PAGES)
def test_FR_UI_pages_start_on_real_reference_run(page, reference_run, session_app, point_app_at) -> None:
    res, _ = reference_run
    point_app_at(session_app)
    at = _run_page(page, {"aegis_selected_run": res.run_id, "aegis_role": "Business reviewer"})
    _no_exception(at, page)
    assert "sample data" not in _texts(at).lower(), f"{page}: shows sample data instead of the real run"
    errors = [str(e.value) for e in at.error]
    assert not errors, f"{page} shows an error on a completed run: {errors}"


@pytest.mark.parametrize("page", ["pages/1_Alerts.py", "pages/2_Review.py"])
def test_FR_UI_alert_pages_show_possible_issue_banner(page, reference_run, session_app, point_app_at) -> None:
    res, _ = reference_run
    point_app_at(session_app)
    at = _run_page(page, {"aegis_selected_run": res.run_id})
    _no_exception(at, page)
    assert BANNER in _texts(at).lower(), f"{page}: banner 'possible issue' missing"


# ------------------------------------------------------------------ Review page (FR-UI-11, FR-REV-02)

def _review_widgets(at, alert_id: str):
    return {w.key: w for kind in ("radio", "text_input", "text_area", "selectbox", "date_input", "button")
            for w in getattr(at, kind) if getattr(w, "key", None) and alert_id in str(w.key)}


def test_FR_UI_11_review_disabled_for_other_roles(reference_run, session_app, point_app_at) -> None:
    res, _ = reference_run
    point_app_at(session_app)
    at = _run_page("pages/2_Review.py", {"aegis_selected_run": res.run_id, "aegis_role": "Production analyst"})
    _no_exception(at, "Review")
    aid = at.selectbox(key="rv_pick").value
    w = _review_widgets(at, aid)
    save = w.get(f"rv_save_{aid}")
    assert save is not None and save.disabled, "Save must be disabled for a non-Business-reviewer role"
    assert all(x.disabled for k, x in w.items() if k.endswith(("_status", "_reason", "_reviewer_id")))
    assert "Business reviewer" in _texts(at)


def test_FR_REV_02_review_page_refuses_missing_fields(reference_run, session_app, point_app_at, tmp_path) -> None:
    """Business reviewer clicks Save with an empty reason: refused, nothing written."""
    res, _ = reference_run
    point_app_at(session_app)
    run_dir = Path(res.run_dir)
    reviews = run_dir / "reviews.jsonl"
    before = reviews.read_bytes() if reviews.exists() else None
    at = _run_page("pages/2_Review.py", {"aegis_selected_run": res.run_id, "aegis_role": "Business reviewer"})
    aid = at.selectbox(key="rv_pick").value
    at.radio(key=f"rv_{aid}_status").set_value("Confirmed anomaly")
    at.run()
    at.text_input(key=f"rv_{aid}_reviewer_id").set_value("QA")
    at.button(key=f"rv_save_{aid}").click()
    at.run()
    _no_exception(at, "Review")
    msg = " ".join(str(e.value) for e in at.error)
    assert "not saved" in msg.lower() and "Reason" in msg, msg
    after = reviews.read_bytes() if reviews.exists() else None
    assert after == before, "an incomplete decision was written to reviews.jsonl"


# ------------------------------------------------------------------ Evaluation page (FR-UI-07)

def test_FR_UI_07_evaluation_locked_before_freeze(test_run, session_app, point_app_at) -> None:
    res, _ = test_run
    run_dir = Path(res.run_dir)
    assert not (run_dir / "frozen.json").exists()
    point_app_at(session_app)
    at = _run_page("pages/5_Evaluation.py", {"aegis_selected_run": res.run_id, "aegis_role": "Model / data specialist"})
    _no_exception(at, "Evaluation")
    text = _texts(at)
    assert "locked" in text.lower(), "locked state not shown before freeze"
    labels = [b.label for b in at.button]
    assert not any("compare" in str(lbl).lower() for lbl in labels), \
        "the compare button must not be offered before the alerts are frozen"
    assert not (run_dir / "evaluation.json").exists() and not (run_dir / "frozen.json").exists()
