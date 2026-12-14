"""AEGIS – Run page (FR-UI-01): choose a dataset and a profile version, run the 6 stages, see the result."""
from __future__ import annotations

import threading
import time
from pathlib import Path

import streamlit as st

import ui  # noqa: F401 - makes the project root importable
from ui import actions, components as C, state
from ui.theme import DATASET_LABELS, GLOSSARY

STAGES = ("Load", "Quality", "Detect", "Explain", "Review", "Evidence")
STAGE_FILES = {
    "Load": "stage1_load.json",
    "Quality": "stage2_quality.json",
    "Detect": "stage3_detect.json",
    "Explain": "stage4_alerts.json",
    "Evidence": "evidence_v1/manifest.json",
}
FAILED_STAGE = {"FAILED_LOAD": "Load", "FAILED_QUALITY": "Quality", "FAILED_DETECT": "Detect",
                "FAILED_EXPLAIN": "Explain", "FAILED_EVIDENCE": "Evidence"}


def stage_states(run_dir: Path | None, status: str | None, reviews: int, running: bool = False) -> list[tuple[str, str, str]]:
    """Tracker states from the files each stage writes (FR-EVD-12) and the run status."""
    out = []
    failed = FAILED_STAGE.get(status or "")
    first_missing_seen = False
    for name in STAGES:
        if name == "Review":
            out.append((name, "done" if reviews else "later",
                        f"{reviews} decision(s)" if reviews else "done later, on the Review page"))
            continue
        present = bool(run_dir) and (Path(run_dir) / STAGE_FILES[name]).exists()
        if failed == name:
            out.append((name, "fail", "stopped here"))
            first_missing_seen = True
        elif present:
            out.append((name, "done", "finished"))
        elif running and not first_missing_seen:
            out.append((name, "run", "in progress"))
            first_missing_seen = True
        else:
            out.append((name, "todo", "not reached" if failed else "waiting"))
    return out


def _new_run_dir(root: Path, before: set[str]) -> Path | None:
    try:
        new = [p for p in root.iterdir() if p.is_dir() and p.name not in before]
    except OSError:
        return None
    return max(new, key=lambda p: p.stat().st_mtime) if new else None


def start_run(dataset: str, profile_path: str | None, run_by: str) -> None:
    if not actions.is_available(*actions.RUNNER):
        st.warning(actions.NOT_READY + " The Run button will start the six stages once the pipeline is connected.")
        return
    root = state.runs_root()
    root.mkdir(parents=True, exist_ok=True)
    before = {p.name for p in root.iterdir() if p.is_dir()}
    box: dict = {}

    def worker() -> None:
        box["outcome"] = actions.run_pipeline(dataset, profile_path, run_by)

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    tracker = st.empty()
    with st.spinner("AEGIS is running the checks. This usually takes less than a minute..."):
        while t.is_alive():
            rd = _new_run_dir(root, before)
            tracker.markdown(C.step_tracker(stage_states(rd, None, 0, running=True)), unsafe_allow_html=True)
            time.sleep(0.4)
        t.join()
    outcome: actions.Outcome = box.get("outcome") or actions.Outcome(ok=False, message="The run did not return a result.")
    state.refresh()
    if not outcome.ok:
        tracker.empty()
        st.error(outcome.message)
        return
    res = actions.as_dict(outcome.result)
    st.session_state["last_run_result"] = res
    if res.get("run_id"):
        state.set_run_id(res["run_id"])
    st.rerun()


def result_card(run: dict) -> None:
    ident = run.get("identity") or {}
    alerts = state.alerts_of(run)
    pct, ev_status = state.completion_of(state.latest_evidence(run))
    status = ident.get("status")
    st.subheader("Result")
    C.kpi_row([
        C.kpi_card("Run", ident.get("run_id"), C.run_status_chip(status), small=True),
        C.kpi_card("Alerts (possible issues)", len(alerts), C.severity_counts(alerts), "Alerts to review, by severity"),
        C.kpi_card("Evidence completion", C.fmt_pct(pct), C.evidence_chip(ev_status), GLOSSARY["completion"]),
        C.kpi_card("Rows loaded", (run.get("stage1") or {}).get("row_count"), "rows read from the saved file"),
    ])
    last = st.session_state.get("last_run_result") or {}
    if last.get("run_id") == ident.get("run_id") and last.get("message"):
        st.caption(last["message"])
    if status and status.startswith("FAILED"):
        st.error("The run stopped before the end. The partial evidence is kept: open the Evidence page to see what was saved.")


MULT = {"0": "", "3": " thousands", "6": " millions", "9": " billions", "12": " trillions"}


def dataset_info(dataset: str) -> None:
    """Download date, size, periods and units of the chosen dataset (from its description file)."""
    meta = state.dataset_meta(dataset)
    if not meta:
        st.caption("The description of this dataset is not available yet.")
        return
    per = meta.get("periods") or {}
    st.caption(f"File {meta.get('file_name', '?')} · {meta.get('row_count', '?')} rows · quarters {per.get('first', '?')} to "
               f"{per.get('last', '?')} · downloaded from the BIS on {meta.get('download_date', '?')}.")
    units = meta.get("units") or {}
    rows = []
    for series, u in units.items():
        by_c = (u or {}).get("source_units_by_country") or {}
        for c, info in sorted(by_c.items()):
            measure = ", ".join((info or {}).get("UNIT_MEASURE") or [])
            mult = ", ".join(MULT.get(m, f" x10^{m}") for m in (info or {}).get("UNIT_MULT") or [])
            if not measure or measure.isdigit():  # BIS code, not a currency: use the series unit
                measure, mult = (u or {}).get("unit") or measure, ""
            rows.append({"Series": series, "Country": c, "Unit": f"{measure}{mult}".strip()})
    if rows:
        with st.expander("Units by country"):
            st.caption("Credit is in each country's own currency, so levels cannot be compared across countries; "
                       "AEGIS compares quarterly changes instead.")
            st.dataframe(rows, hide_index=True, width="stretch")


def body() -> None:
    run = C.page_setup(
        "Run AEGIS",
        "Start a check of a saved BIS dataset: AEGIS loads it, checks its quality, looks for unusual values, "
        "explains each alert and saves the evidence.",
        needs_run=False,
    )
    try:
        datasets = list(state.app_settings().datasets)
    except Exception as exc:  # noqa: BLE001
        C.friendly_error("The application settings (config/app_settings_v1.0.yaml) could not be read.", exc)
        datasets = ["reference", "test"]
    profiles = state.profile_files()

    with st.container(border=True):
        c1, c2, c3 = st.columns([2, 2, 1.4])
        with c1:
            dataset = st.radio("Dataset", datasets, format_func=lambda d: DATASET_LABELS.get(d, d),
                               help="Reference = the BIS selection as downloaded. Test = a copy with deliberate changes, "
                                    "used to measure how many AEGIS finds.")
            dataset_info(dataset)
        with c2:
            active = state.active_profile_path()
            act_idx = next((i for i, p in enumerate(profiles) if active and p.resolve() == Path(active).resolve()),
                           max(0, len(profiles) - 1))
            prof = st.selectbox("Profile version", profiles, index=act_idx if profiles else None,
                                format_func=lambda p: p.stem.replace("profile_", "").replace("_", " ") + (
                                    "  (active)" if active and p.resolve() == Path(active).resolve() else ""),
                                help=GLOSSARY["profile"]) if profiles else None
            run_by = st.text_input("Run by (your name or ID)", value=state.get_reviewer_id() or "",
                                   placeholder="e.g. analyst.1", help="Recorded in the run identity for the audit trail.")
        with c3:
            st.write("")
            st.write("")
            go = st.button("Run AEGIS", type="primary", icon=":material/play_arrow:", width="stretch")
            st.caption("About 1 minute or less.")
    if go:
        if run_by:
            state.set_reviewer_id(run_by)
        start_run(dataset, str(prof) if prof else None, run_by or "ui")

    if run is None:
        C.empty_state("No run yet – choose a dataset above and press **Run AEGIS**.")
        return

    st.subheader("Steps of the selected run")
    status = (run.get("identity") or {}).get("status")
    run_dir = Path(run["run_dir"])
    C.html_block(C.step_tracker(stage_states(run_dir, status, len(run.get("reviews") or []))))
    result_card(run)
    if status and not status.startswith("FAILED"):
        C.next_step("look at the possible issues found, most important first.", "pages/1_Alerts.py", "Go to the alerts")
    else:
        C.next_step("see what was saved for this run.", "pages/3_Evidence.py", "Open the evidence pack")
    C.link("pages/4_Runs.py", "See all runs", icon=":material/list:")


C.guard(body)
