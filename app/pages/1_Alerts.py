"""AEGIS – Alerts dashboard (FR-UI-02, FR-UI-03): KPIs, combined filters, ranked alert groups, alert detail."""
from __future__ import annotations

import streamlit as st

import ui  # noqa: F401
from ui import alert_view as AV, components as C, state
from ui.theme import GLOSSARY, reason_label


def kpis(run: dict, alerts: list[dict]) -> None:
    s1 = run.get("stage1") or {}
    checks = state.checks_of(run)
    passed = sum(1 for c in checks if c.get("result") == "PASS")
    warned = sum(1 for c in checks if c.get("result") == "WARN")
    failed = sum(1 for c in checks if c.get("result") == "FAIL")
    pct, ev_status = state.completion_of(state.latest_evidence(run))
    status = (run.get("identity") or {}).get("status")
    C.kpi_row([
        C.kpi_card("Rows loaded", s1.get("row_count"),
                   f"{s1['expected_rows']} expected" if s1.get("expected_rows") else "from the saved file"),
        C.kpi_card("Checks passed", f"{passed} / {len(checks)}" if checks else None,
                   f"{warned} warning(s), {failed} failed",
                   "Load and data-quality controls (LD, DQ) and the explanation check EX-01 (every alert fully explained). "
                   "A failed data-quality check raises alerts; it does not stop the run."),
        C.kpi_card("Alerts", len(alerts), C.severity_counts(alerts), "Possible issues to review, by severity"),
        C.kpi_card("Evidence completion", C.fmt_pct(pct), C.evidence_chip(ev_status), GLOSSARY["completion"]),
        C.kpi_card("Still to decide", sum(1 for a in alerts if (a.get("review_status") or "New") in ("New", "Deferred")),
                   "alerts New or Deferred", "Alerts without a final review decision"),
    ])


def filters(alerts: list[dict]) -> list[dict]:
    countries = sorted({a.get("country") for a in alerts if a.get("country")})
    periods = sorted({a.get("period") for a in alerts if a.get("period") and a.get("period") != "N/A"})
    methods = sorted({a.get("method") for a in alerts if a.get("method")})
    statuses = sorted({a.get("review_status") or "New" for a in alerts})
    with st.container(border=True):
        c1, c2, c3, c4, c5 = st.columns([1.2, 2, 1.2, 1.2, 1.4])
        f_c = c1.multiselect("Country", countries, placeholder="All")
        if len(periods) >= 2:
            f_p = c2.select_slider("Period range", options=periods, value=(periods[0], periods[-1]),
                                   help="Run-level alerts (evidence) have no period and are always shown.")
        else:
            f_p = None
            c2.caption("Period range: only one quarter has alerts.")
        f_s = c3.multiselect("Severity", ["High", "Medium", "Low"], placeholder="All", help=GLOSSARY["severity"])
        f_m = c4.multiselect("Method", methods, placeholder="All", format_func=AV.method_label,
                             help="M0 data quality, M1 rules, M2 robust z-score, M3 change-point, M4 peers, M5 machine learning (isolation forest), EV evidence.")
        f_r = c5.multiselect("Review status", statuses, placeholder="All")
    out = []
    for a in alerts:
        if f_c and a.get("country") not in f_c and a.get("country") != "RUN":
            continue
        if f_p and a.get("period") not in (None, "N/A") and not (f_p[0] <= a["period"] <= f_p[1]):
            continue
        if f_s and a.get("severity") not in f_s:
            continue
        if f_m and a.get("method") not in f_m:
            continue
        if f_r and (a.get("review_status") or "New") not in f_r:
            continue
        out.append(a)
    return out


def body() -> None:
    run = C.page_setup("Alerts", "See the possible issues found in the selected run, most important first, and open any "
                                 "of them to understand why it was raised.", alert_page=True)
    alerts = state.alerts_of(run)
    kpis(run, alerts)
    st.write("")
    if run.get("alerts") is None:
        C.empty_state("This run has no alert list yet (the Explain step did not finish). Open the Evidence page to see "
                      "what was saved.", "pages/3_Evidence.py", "Open the evidence")
        return
    if not alerts:
        st.success("No alert in this run: no check or method found a possible issue.")
        return

    shown = filters(alerts)
    df = AV.group_rows(shown)
    st.markdown(f"**{len(df)} alert group(s), {len(shown)} alert(s)** shown out of {len(alerts)}. "
                "Alerts on the same series and quarter are grouped and share one rank. "
                "**Tick a row** to see its details below; the first row is shown by default.")
    if df.empty:
        st.info("No alert matches these filters. Clear a filter to see more.")
        return
    order = ["Rank", "Severity", "Status", "Series", "Period", "Reason", "Methods", "Alerts", "Score / threshold"]
    view = df.drop(columns=["group_id"])[order]
    event = st.dataframe(
        C.style_chips(view), hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
        key="alerts_table", height=min(460, 38 + 35 * len(view)),
        column_config={
            "Rank": st.column_config.NumberColumn(help=GLOSSARY["rank"], width=55),
            "Severity": st.column_config.TextColumn(help=GLOSSARY["severity"], width=80),
            "Status": st.column_config.TextColumn(help="Review status: New until a reviewer records a decision", width=95),
            "Series": st.column_config.TextColumn(help="Country code and series: CREDIT, RATIO (credit-to-GDP) or GAP", width=95),
            "Period": st.column_config.TextColumn(width=75),
            "Reason": st.column_config.TextColumn(help="Why the alert was raised, in plain words", width=330),
            "Methods": st.column_config.TextColumn(help="M0 data quality, M1 rules, M2 robust z-score, M3 change-point, "
                                                        "M4 peers, M5 machine learning, EV evidence", width=90),
            "Alerts": st.column_config.NumberColumn(help="Number of alerts (methods) in the group", width=60),
            "Score / threshold": st.column_config.TextColumn(help=GLOSSARY["score"] + " " + GLOSSARY["threshold"], width="medium"),
        },
    )
    rows = list(getattr(getattr(event, "selection", None), "rows", []) or [])
    idx = min(rows[0], len(df) - 1) if rows else 0
    gid = df.iloc[idx]["group_id"]
    st.download_button("Download the filtered alerts (CSV)", view.to_csv(index=False).encode("utf-8"),
                       file_name=f"{run['row']['run_id']}_alerts.csv", mime="text/csv", icon=":material/download:")

    group_alerts = [a for a in shown if (a.get("group_id") or a.get("alert_id")) == gid]
    first = group_alerts[0]
    st.divider()
    st.subheader(f"Rank {first.get('rank')} – {first.get('series_id')} · {first.get('period')}")
    if len(group_alerts) > 1:
        st.caption(f"{len(group_alerts)} methods flagged this series and quarter: one tab per alert.")
    tabs = st.tabs([f"{a.get('method')} · {reason_label(a.get('reason_code'))}" for a in group_alerts])
    for tab, a in zip(tabs, group_alerts):
        with tab:
            AV.alert_detail(a, run, key=f"al-{a.get('alert_id')}")
            if st.button("Review this alert", key=f"rev-{a.get('alert_id')}", type="primary", icon=":material/rate_review:"):
                st.session_state["review_alert_id"] = a.get("alert_id")
                C.go("pages/2_Review.py")
    C.next_step("record a decision on each alert (Business reviewer role).", "pages/2_Review.py", "Go to the Review page")


C.guard(body)
