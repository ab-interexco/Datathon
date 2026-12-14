"""AEGIS – Evaluation (FR-UI-07, FR-EVAL-01..03): freeze the alerts of a test run, then compare them with the
answer key of deliberate changes. The page itself never opens the answer key: it calls aegis.evaluation
after the freeze and shows the saved evaluation.json."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import ui  # noqa: F401
from ui import actions, components as C, state
from ui.theme import GLOSSARY, GREEN, RED

LOCKED_TITLE = "Error register locked"


def locked_card(text: str) -> None:
    C.html_block(f'<div class="aegis-locked"><div style="font-size:2rem">🔒</div><b>{LOCKED_TITLE}</b>'
                 f'<div class="aegis-muted" style="margin-top:.3rem">{text}</div></div>')


def results(ev: dict, run: dict) -> None:
    cnt = ev.get("counts") or ev
    total = cnt.get("errors_total")
    found = cnt.get("errors_found")
    recall = ev.get("recall")
    precision = ev.get("precision")
    C.kpi_row([
        C.kpi_card("Deliberate changes found", f"{found} / {total}" if total is not None else None,
                   f"{cnt.get('errors_missed', '–')} missed", "Deliberate changes in the test data found by at least one alert"),
        C.kpi_card("Recall", C.fmt_pct(100 * recall if recall is not None else None), "changes found ÷ all changes",
                   GLOSSARY["recall"], GREEN if (recall or 0) >= 9 / 11 else None),
        C.kpi_card("Precision", C.fmt_pct(100 * precision if precision is not None else None),
                   f"{cnt.get('alerts_matching', '–')} of {cnt.get('alerts_total', '–')} alerts match a change", GLOSSARY["precision"]),
        C.kpi_card("Precision by group", C.fmt_pct(100 * ev["group_precision"]) if ev.get("group_precision") is not None else None,
                   f"{cnt.get('groups_matching', '–')} of {cnt.get('groups_total', '–')} alert groups", GLOSSARY["group"]),
        C.kpi_card("Other alerts", cnt.get("alerts_unmatched", len(ev.get("unmatched_alerts") or [])),
                   "not linked to a deliberate change (may be genuine)"),
    ])
    reg = ev.get("register") or {}
    hc = reg.get("hash_check")
    note = ""
    if hc is not None:
        ok = hc in (True, "PASS", "OK", "match") or (isinstance(hc, dict) and hc.get("ok"))
        note = " Answer-key fingerprint check: " + ("matches the recorded one." if ok else "DOES NOT match the recorded one.")
    st.caption(f"Evaluated {C.fmt_time(ev.get('evaluated_at'))} with matching rule v{ev.get('matching_rule_version', '?')}. "
               "Target: at least 9 of 11 deliberate changes found." + note)
    errs = pd.DataFrame(ev.get("errors") or [])
    st.subheader("Each deliberate change: found or missed")
    if errs.empty:
        st.caption("No per-change detail saved.")
    else:
        def col(*names: str) -> list:
            for n in names:
                if n in errs.columns:
                    return list(errs[n])
            return [None] * len(errs)

        def join(m) -> str:
            return ", ".join(map(str, m)) if isinstance(m, (list, tuple)) and len(m) else "–"

        def periods(p) -> str:
            if isinstance(p, (list, tuple)):
                return p[0] if len(p) == 1 else (f"{p[0]} to {p[-1]}" if p else "–")
            return str(p) if p else "–"

        view = pd.DataFrame({
            "Change": col("id", "error_id"),
            "Type": col("error_type"),
            "Series": col("series_id"),
            "Quarter(s)": [periods(p) for p in col("periods", "first_period")],
            "Result": ["Found" if x else "Missed" for x in col("found")],
            "Found by method": [join(m) for m in col("methods")],
            "Matching alerts": [join(m) for m in col("matching_alert_ids", "matched_alert_ids")],
            "Window searched": [periods(w) for w in col("match_window")],
        })
        st.dataframe(view.style.map(lambda v: f"color:{GREEN if v == 'Found' else RED};font-weight:600",
                                    subset=["Result"]), hide_index=True, width="stretch")
        st.caption("An alert matches a change when it is on the same series (for credit/ratio checks, the other series of "
                   "the same country also counts) and its quarter falls in the window searched.")
    bt = ev.get("by_error_type") or {}
    if bt:
        rows = [{"Type of change": k, "Changes": v.get("errors"), "Found": v.get("found"), "Missed": v.get("missed"),
                 "Methods that found them": ", ".join(f"{m} ({n})" for m, n in (v.get("methods") or {}).items()) or "–"}
                for k, v in bt.items()]
        with st.expander("Results by type of change"):
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.subheader("Alerts not linked to a deliberate change")
    st.caption("These may be genuine movements in the real data (for example COVID-19 in 2020). They are not counted as "
               "found changes and lower the precision; each needs a review like any other alert.")
    um = pd.DataFrame(ev.get("unmatched_alerts") or [])
    C.df_or_empty(um.rename(columns={"alert_id": "Alert", "series_id": "Series", "period": "Quarter", "method": "Method",
                                     "anomaly_code": "Type", "reason_code": "Reason", "severity": "Severity", "rank": "Rank",
                                     "note": "Note"}) if not um.empty else um,
                  "Every alert matches a deliberate change.")
    md = state.read_run_bytes(run["run_dir"], "evaluation.md")
    js = state.read_run_bytes(run["run_dir"], "evaluation.json")
    c1, c2, _ = st.columns([1, 1, 3])
    if md:
        c1.download_button("Evaluation report (MD)", md, file_name=f"{run['row']['run_id']}_evaluation.md", icon=":material/download:")
    if js:
        c2.download_button("Evaluation (JSON)", js, file_name=f"{run['row']['run_id']}_evaluation.json", icon=":material/download:")


def body() -> None:
    run = C.page_setup("Evaluation", "Measure how many of the deliberate changes in the test data AEGIS found, once the "
                                     "alerts are frozen so they cannot be adjusted afterwards.")
    if state.get_role() != "Model / data specialist":
        st.caption("This page is mainly for the Model / data specialist role (choose it in the sidebar).")
    if not state.is_test_run(run):
        st.info("Evaluation applies to runs on the **test** dataset (the copy with deliberate changes). The selected run "
                "uses the reference dataset.")
        tests = [r for r in state.list_runs() if r.get("dataset") == "test"]
        if tests:
            if st.button(f"Switch to the latest test run ({tests[0]['run_id']})", type="primary"):
                state.set_run_id(tests[0]["run_id"])
                st.rerun()
        else:
            C.empty_state("No test run yet – start one on the Run page with the Test dataset.", "Home.py")
        return

    frozen = run.get("frozen")
    ev = run.get("evaluation")
    sample = bool(run.get("sample"))
    st.markdown("**Step 1 – Freeze the alerts** " + C.outline_chip("?", GLOSSARY["freeze"]), unsafe_allow_html=True)
    if not frozen:
        locked_card("The answer key stays closed until the alerts of this run are frozen. Freezing saves a fingerprint of "
                    "the alert list, so nobody can change the alerts after seeing the answers.")
        st.write("")
        if st.button("Freeze the alerts of this run", type="primary", icon=":material/ac_unit:", disabled=sample, key="freeze"):
            with st.spinner("Freezing..."):
                out = actions.freeze(run["run_dir"], frozen_by=f"ui:{state.get_reviewer_id() or state.get_role()}")
            if out.ok:
                state.refresh()
                st.success("Alerts frozen.")
                st.rerun()
            elif not out.available:
                st.info(out.message)
            else:
                st.error(out.message)
        if sample:
            st.caption("Not available on sample data.")
        st.write("")
        st.markdown("**Step 2 – Compare with the answer key**")
        st.caption("Available once the alerts are frozen.")
        return
    st.success(f"Alerts frozen on {C.fmt_time(frozen.get('frozen_at'))} – {frozen.get('alert_count', frozen.get('alerts_count', '?'))} alerts, "
               f"fingerprint `{str(frozen.get('sha256', ''))[:16]}…`")

    st.markdown("**Step 2 – Compare with the answer key**")
    if not ev:
        locked_card("The alerts are frozen. You can now open the answer key and compare.")
        st.write("")
        if st.button("Open error register and compare", type="primary", icon=":material/lock_open:", disabled=sample,
                     key="evaluate"):
            with st.spinner("Comparing the frozen alerts with the answer key..."):
                out = actions.evaluate(run["run_dir"])
            if out.ok:
                state.refresh()
                st.rerun()
            elif not out.available:
                st.info(out.message)
            else:
                st.error(out.message)
        return
    results(ev, run)
    C.next_step("follow alerts, thresholds and found/missed results across runs.", "pages/7_Monitoring.py",
                "Go to the Monitoring page")


C.guard(body)
