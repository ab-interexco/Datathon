"""AEGIS – Reviewer-time test (FR-UI-08, FR-EVAL-05): the same alerts are decided in format A (bare list:
series, period, score) and format B (ranked, explained alerts); every decision is timed and saved through
aegis.evaluation.reviewer_time."""
from __future__ import annotations

import time
from datetime import datetime

import pandas as pd
import streamlit as st

import ui  # noqa: F401
from ui import actions, alert_view as AV, charts, components as C, state
from ui.theme import GLOSSARY

try:
    from aegis.evaluation import reviewer_time as RT
except Exception:  # noqa: BLE001 - not available yet
    RT = None

KEY = "rt_live"  # {session, phase, idx, shown_at, started_iso, alerts{A,B}}


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def rt_settings() -> dict:
    try:
        return RT.load_settings()
    except Exception:  # noqa: BLE001
        state.get_logger().exception("reviewer-time settings not readable")
        return {"min_alerts": 10, "max_alerts": 20, "default_alerts": 12, "orders": ["AB", "BA"], "labels": ["real", "rehearsal"]}


def label_banner(label: str | None, note: str | None = None) -> None:
    if (label or "").lower() == "real":
        C.html_block('<div class="aegis-runbar" style="border-left:4px solid #2E7D32"><b>REAL</b> – decisions by a real '
                     f'reviewer. {note or ""}</div>')
    else:
        C.html_block('<div class="aegis-sample"><b>REHEARSAL</b> – not a real reviewer measurement; never quote these '
                     f'times as a result. {note or ""}</div>')


def setup(run: dict, alerts: list[dict]) -> None:
    s = rt_settings()
    st.subheader("1. Set up a test session")
    st.markdown("A reviewer decides the **same alerts twice**: once in **format A** (a bare list: series, quarter, score) "
                "and once in **format B** (the ranked AEGIS alerts with their explanation). Each decision is timed. "
                "Alternate the order between reviewers (A then B, B then A) to limit the learning effect.")
    pool = sorted([a for a in alerts if a.get("method") != "EV"], key=lambda a: (a.get("rank") or 10**6, a["alert_id"]))
    if len(pool) < 1:
        st.info("This run has no alert to use in the test.")
        return
    lo, hi = min(int(s["min_alerts"]), len(pool)), min(int(s["max_alerts"]), len(pool))
    with st.container(border=True):
        c1, c2, c3 = st.columns(3)
        reviewer = c1.text_input("Reviewer ID *", value=state.get_reviewer_id(), placeholder="e.g. reviewer.2", key="rt_reviewer")
        order = c2.radio("Order of the formats", list(s["orders"]), horizontal=True,
                         format_func=lambda o: " then ".join(o), help="Half of the reviewers should start with A, the other half with B.")
        label = c3.radio("Kind of session", list(s["labels"]), index=list(s["labels"]).index("rehearsal") if "rehearsal" in s["labels"] else 0,
                         horizontal=True, format_func=lambda x: x.upper(),
                         help="REAL = a real reviewer; REHEARSAL = a try-out. Results are always labelled.")
        n = st.slider("Number of alerts", lo, hi, min(int(s["default_alerts"]), hi), key="rt_n") if hi > lo else hi
        how = st.radio("Which alerts", ["Automatic (reproducible choice, one per group)", "Choose them"], horizontal=True)
        chosen = None
        if how == "Choose them":
            chosen = st.multiselect("Alerts", [a["alert_id"] for a in pool], default=[a["alert_id"] for a in pool[:n]],
                                    max_selections=int(s["max_alerts"]))
    sample = bool(run.get("sample"))
    if sample:
        st.caption("Not available on sample data: open a real run.")
    if st.button("Start the test", type="primary", icon=":material/timer:", disabled=sample or RT is None, key="rt_start"):
        out = actions.call_backend("aegis.evaluation.reviewer_time", ["create_session"], run["run_dir"], reviewer, order,
                                   alert_ids=chosen or None, n_alerts=None if chosen else n, label=label,
                                   friendly="The test session could not be created.")
        if not out.ok:
            st.error(out.message)
            return
        sess = actions.as_dict(out.result)
        state.set_reviewer_id(reviewer.strip())
        st.session_state[KEY] = {"session": sess, "phase": 0, "idx": 0, "shown_at": None, "started_iso": None, "alerts": {}}
        st.rerun()


def fmt_alerts(live: dict, fmt: str) -> list[dict]:
    if fmt not in live["alerts"]:
        live["alerts"][fmt] = list(RT.session_alerts(live["session"]["session_id"], fmt) or [])
    return live["alerts"][fmt]


def advance(live: dict, n: int) -> None:
    live["idx"] += 1
    live["shown_at"] = None
    if live["idx"] >= n:
        live["phase"] += 1
        live["idx"] = 0


def running(live: dict, run: dict, profile) -> None:
    sess = live["session"]
    order = list(sess.get("format_order") or "AB")
    fmt = order[live["phase"]]
    items = fmt_alerts(live, fmt)
    n = len(items)
    if n == 0:
        st.warning("This session has no alert.")
        live["phase"] = 2
        return
    a = items[live["idx"]]
    label_banner(sess.get("label"))
    st.subheader(f"Format {fmt} – alert {live['idx'] + 1} of {n}  (part {live['phase'] + 1} of 2)")
    st.progress((live["phase"] * n + live["idx"]) / (2 * n))
    if live.get("shown_at") is None:
        live["shown_at"] = time.time()
        live["started_iso"] = _now_iso()
    st.caption("The timer started when this alert appeared. Decide as you would in real work, then record your decision.")
    with st.container(border=True):
        if fmt == "A":
            st.markdown("**Format A – bare list**")
            st.dataframe(pd.DataFrame([{"Series": a.get("series_id"), "Quarter": a.get("period"),
                                        "Score": a.get("score") if a.get("score") is not None else "rule check"}]),
                         hide_index=True, width="stretch")
        else:
            st.markdown("**Format B – AEGIS explained alert**")
            C.html_block(AV.chips_line(a))
            st.write("")
            AV.summary_box(a)
            if a.get("triggering_factors"):
                st.markdown("\n".join(f"- {f}" for f in a["triggering_factors"]))
            with st.expander("Chart and supporting values"):
                AV.alert_detail(a, run, key=f"rt-{a['alert_id']}")
    statuses = [s for s in profile.review.statuses if s != "New"]
    choice = st.radio("Your decision", statuses, index=None, horizontal=True, key=f"rt_choice_{sess['session_id']}_{fmt}_{live['idx']}")
    c1, c2, c3 = st.columns([1.2, 1.2, 2])
    if c1.button("Record and next", type="primary", icon=":material/check:", key="rt_record"):
        if choice is None:
            st.error("Choose a decision first, or use 'Skip' if you cannot decide.")
        else:
            secs = round(time.time() - live["shown_at"], 1)
            out = actions.call_backend("aegis.evaluation.reviewer_time", ["record_decision"], sess["session_id"], fmt,
                                       a["alert_id"], choice, secs, started_at=live.get("started_iso"), ended_at=_now_iso(),
                                       friendly="The decision could not be saved.")
            if out.ok:
                advance(live, n)
                st.rerun()
            else:
                st.error(out.message)
    if c2.button("Skip (cannot decide)", icon=":material/skip_next:", key="rt_skip",
                 help="No decision is recorded: the alert counts as unresolved."):
        advance(live, n)
        st.rerun()
    if c3.button("Stop and see the results", icon=":material/stop:", key="rt_stop"):
        live["phase"] = 2
        st.rerun()


def show_summary(summ: dict) -> None:
    label_banner(summ.get("label"), summ.get("label_note"))
    pf = summ.get("per_format") or {}
    a, b = pf.get("A") or {}, pf.get("B") or {}
    C.kpi_row([
        C.kpi_card("Median time – format A", f"{C.fmt_num(summ.get('median_seconds_A'), 1)} s" if summ.get("median_seconds_A") is not None else None,
                   f"{a.get('n', 0)} decision(s)", GLOSSARY["median"]),
        C.kpi_card("Median time – format B", f"{C.fmt_num(summ.get('median_seconds_B'), 1)} s" if summ.get("median_seconds_B") is not None else None,
                   f"{b.get('n', 0)} decision(s)", GLOSSARY["median"]),
        C.kpi_card("Agreement A vs B", C.fmt_pct(summ.get("agreement_pct")), f"on {summ.get('pairs_compared', 0)} alert(s) decided in both",
                   GLOSSARY["agreement"]),
        C.kpi_card("Unresolved", summ.get("unresolved"),
                   f"{summ.get('unresolved_no_decision', 0)} without decision, {summ.get('unresolved_deferred', 0)} deferred"),
    ])
    if summ.get("time_difference_pct") is not None:
        st.markdown(f"Time difference B vs A: **{C.fmt_num(summ['time_difference_pct'], 1)}%**")
    if summ.get("time_saving_note"):
        st.caption(summ["time_saving_note"])
    oe = summ.get("order_effect")
    if oe:
        with st.expander("Order effect (A first vs B first)"):
            st.json(oe, expanded=False)
    dis = summ.get("disagreements") or []
    if dis:
        with st.expander(f"Alerts decided differently in A and B ({len(dis)})"):
            st.dataframe(pd.DataFrame(dis), hide_index=True, width="stretch")


def results(live: dict) -> None:
    sess = live["session"]
    st.subheader("Results of this session")
    out = actions.call_backend("aegis.evaluation.reviewer_time", ["summarize"], sess["session_id"],
                               friendly="The results could not be computed.")
    if not out.ok:
        st.error(out.message)
    else:
        summ = actions.as_dict(out.result)
        show_summary(summ)
        try:
            recs = RT.decisions(sess["session_id"])
            if recs:
                st.plotly_chart(charts.reviewer_time_chart(recs), width="stretch", config=charts.chart_config(), key="rt_chart")
            md = RT.results_markdown(summ)
            st.download_button("Download the results (Markdown)", md.encode("utf-8"),
                               file_name=f"reviewer_time_{sess['session_id']}.md", icon=":material/download:")
        except Exception:  # noqa: BLE001
            state.get_logger().exception("reviewer-time extras failed")
    if st.button("Start a new session", icon=":material/restart_alt:", key="rt_new"):
        st.session_state.pop(KEY, None)
        st.rerun()


def all_sessions(run: dict) -> None:
    st.divider()
    st.subheader("All sessions")
    try:
        sess = RT.list_sessions()
    except Exception as exc:  # noqa: BLE001
        C.friendly_error("The list of sessions could not be read.", exc)
        return
    if not sess:
        st.caption("No session saved yet.")
        return
    df = pd.DataFrame(sess)
    cols = [c for c in ["session_id", "run_id", "reviewer_id", "label", "format_order", "n_alerts", "decided_A", "decided_B",
                        "complete", "created_at"] if c in df.columns]
    st.dataframe(df[cols], hide_index=True, width="stretch")
    pick = st.radio("Results for", ["real", "rehearsal"], horizontal=True, format_func=lambda x: f"all {x.upper()} sessions",
                    key="rt_all_label")
    out = actions.call_backend("aegis.evaluation.reviewer_time", ["summarize"], None, label=pick,
                               friendly="The results could not be computed.")
    if out.ok:
        summ = actions.as_dict(out.result)
        if summ.get("sessions"):
            show_summary(summ)
            st.download_button("Download these results (Markdown)", RT.results_markdown(summ).encode("utf-8"),
                               file_name=f"reviewer_time_{pick}.md", icon=":material/download:", key="rt_dl_all")
        else:
            st.caption(f"No {pick.upper()} session yet.")
    else:
        st.error(out.message)


def body() -> None:
    run = C.page_setup("Reviewer-time test", "Measure how long a reviewer needs to decide alerts with and without the AEGIS "
                                              "explanations, and whether the decisions agree.", alert_page=True)
    if RT is None:
        st.info(actions.NOT_READY)
        return
    try:
        profile, _ = state.settings()
    except Exception as exc:  # noqa: BLE001
        C.friendly_error("The profile settings could not be read.", exc)
        return
    live = st.session_state.get(KEY)
    if live and live["session"].get("run_id") != run["row"]["run_id"]:
        st.warning(f"A session is in progress on run {live['session'].get('run_id')}. Select that run in the sidebar to "
                   "continue, or start a new session.")
        if st.button("Leave it and start a new session", key="rt_discard"):
            st.session_state.pop(KEY, None)
            st.rerun()
        return
    if not live:
        setup(run, state.alerts_of(run))
    elif live["phase"] < 2:
        running(live, run, profile)
        return
    else:
        results(live)
    all_sessions(run)


C.guard(body)
