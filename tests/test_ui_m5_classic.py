"""Classic Streamlit app (app/) shows an M5 alert (D-067): AppTest, no server. Owner: qa-tester.

A v1.1 reference run is made with the CLI into a scratch runs folder (qa_ prefix); the real runs/ is
never written. The Alerts page is filtered on method M5, the Review page opened on an M5 alert.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import make_app_settings

st_testing = pytest.importorskip("streamlit.testing.v1")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP = PROJECT_ROOT / "app"
TIMEOUT = 180


@pytest.fixture(scope="module")
def m5_run(tmp_path_factory):
    app = make_app_settings(tmp_path_factory.mktemp("qa_m5_classic"))
    env = {k: v for k, v in os.environ.items() if not k.startswith("AEGIS_")}
    env.update(AEGIS_RUNS_DIR=str(app.runs_path), AEGIS_APP_SETTINGS=str(app.source_path))
    r = subprocess.run([sys.executable, "-m", "aegis", "run", "--dataset", "reference", "--profile",
                        "config/profile_bis_credit_v1.1.yaml", "--run-by", "qa-m5-classic", "--json"],
                       cwd=PROJECT_ROOT, env=env, capture_output=True, text=True, timeout=600)
    res = json.loads(re.search(r"\{.*\}", r.stdout, re.S).group(0))
    assert res["status"] == "COMPLETED" and Path(res["run_dir"]).parent == Path(app.runs_path)
    alerts = json.loads((Path(res["run_dir"]) / "stage4_alerts.json").read_text(encoding="utf-8"))["alerts"]
    m5 = [a for a in alerts if a["method"] == "M5"]
    assert len(m5) == 4
    return app, res["run_id"], m5


@pytest.fixture
def point(monkeypatch, m5_run):
    import streamlit as st

    app, _, _ = m5_run
    if str(APP) not in sys.path:
        sys.path.insert(0, str(APP))
    monkeypatch.setenv("AEGIS_APP_SETTINGS", str(app.source_path))
    monkeypatch.setenv("AEGIS_RUNS_DIR", str(app.runs_path))
    st.cache_resource.clear()
    st.cache_data.clear()
    yield
    st.cache_resource.clear()
    st.cache_data.clear()


def _md(at) -> str:
    return "\n".join(str(getattr(el, "value", "")) for kind in ("markdown", "caption", "subheader", "info", "warning")
                     for el in getattr(at, kind, []))


def _m5_frames(at) -> list:
    return [df.value for df in at.dataframe if "Usual range" in list(getattr(df.value, "columns", []))]


def test_D067_classic_alerts_page_shows_m5_detail(m5_run, point) -> None:
    _, run_id, m5 = m5_run
    at = st_testing.AppTest.from_file(str(APP / "pages" / "1_Alerts.py"), default_timeout=TIMEOUT)
    at.session_state["aegis_selected_run"] = run_id
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    method = next(w for w in at.multiselect if w.label == "Method")
    assert "M5" in method.options or any("M5" in str(o) for o in method.options)
    method.set_value(["M5"]).run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert not at.error, [str(e.value) for e in at.error]
    text = _md(at)
    assert "What moved this quarter" in text
    frames = _m5_frames(at)
    assert frames and len(frames[0]) == 4, frames
    assert list(frames[0].columns) == ["Movement", "This quarter", "Usual range", "Outside?"]
    assert any("stands out most" in str(x) for x in frames[0]["Movement"])
    assert "possible issue" in text.lower()


def test_D067_classic_review_page_opens_m5_alert(m5_run, point) -> None:
    _, run_id, m5 = m5_run
    at = st_testing.AppTest.from_file(str(APP / "pages" / "2_Review.py"), default_timeout=TIMEOUT)
    at.session_state["aegis_selected_run"] = run_id
    at.session_state["aegis_role"] = "Business reviewer"
    at.session_state["review_alert_id"] = m5[0]["alert_id"]
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert not at.error, [str(e.value) for e in at.error]
    text = _md(at)
    assert m5[0]["alert_id"] in text or m5[0]["series_id"] in text
    assert "What moved this quarter" in text and _m5_frames(at)
