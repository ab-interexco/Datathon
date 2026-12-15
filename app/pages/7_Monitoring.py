"""AEGIS – Monitoring (FR-UI-09): alerts over time and per method, thresholds in use, found/missed per run."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import ui  # noqa: F401
from ui import alert_view as AV, charts, components as C, state

MAX_RUNS = 15


def thresholds(profile) -> pd.DataFrame:
    d = profile.detection
    rows = [
        ("M1", d.rules.stale.control_id, "Stale series: identical values in a row", d.rules.stale.min_identical),
        ("M1", d.rules.cross_series.control_id, "Cross-series: largest implied GDP change (%)", d.rules.cross_series.max_implied_gdp_change_pct),
        ("M2", d.robust_z.control_id, "Robust z-score alert limit", d.robust_z.threshold),
        ("M2", d.robust_z.control_id, "Robust z-score: High severity from", d.robust_z.high_if_score_at_least),
        ("M2", d.robust_z.control_id, "History window (quarters)", d.robust_z.window),
        ("M3", d.changepoint.control_id, "Change-point: minimum relative shift", d.changepoint.min_relative_shift),
        ("M3", d.changepoint.control_id, "Change-point: minimum duration (quarters)", d.changepoint.min_duration_quarters),
        ("M3", d.changepoint.control_id, "Change-point penalty", d.changepoint.penalty),
        ("M4", d.peers.control_id, "Peer divergence alert limit", d.peers.threshold),
        ("M4", d.peers.control_id, "History window (quarters)", d.peers.window),
        ("M5", "–", "Isolation forest switched on", "yes" if d.iforest.enabled else "no"),
        ("EV", "EV-01", "Evidence completion minimum (%)", profile.evidence.completion_threshold_pct),
        ("EV", "EV-04", "Replay score tolerance", profile.evidence.replay_score_tolerance),
    ]
    return pd.DataFrame(rows, columns=["Method", "Control", "Setting", "Value"]).astype({"Value": str})


def body() -> None:
    run = C.page_setup("Monitoring", "Follow the alerts over time and by method, the thresholds in use, and how many "
                                     "deliberate changes each evaluated test run found.")
    alerts = state.alerts_of(run)
    st.subheader("Selected run")
    if alerts:
        st.plotly_chart(charts.alerts_by_period_chart(alerts), width="stretch", config=charts.chart_config(), key="by_period")
        m = pd.Series([a.get("method") for a in alerts]).value_counts().rename_axis("Method").reset_index(name="Alerts")
        m["Method"] = m["Method"].map(AV.method_label)
        st.dataframe(m, hide_index=True)
    else:
        st.caption("No alert in this run.")
    skipped = (run.get("stage3") or {}).get("method_skipped") or (run.get("stage3") or {}).get("skipped") or []
    if skipped:
        with st.expander(f"Methods that could not run on some series ({len(skipped)})"):
            # entries may carry extra keys (e.g. M5 adds "period"): known columns first, the rest after
            sk = pd.DataFrame([s for s in skipped if isinstance(s, dict)])
            first = [c for c in ("method", "series_id", "period", "reason") if c in sk.columns]
            sk = sk[first + [c for c in sk.columns if c not in first]].fillna("")
            st.dataframe(sk, hide_index=True, width="stretch")

    st.divider()
    st.subheader("Across runs")
    rows = state.list_runs()[:MAX_RUNS]
    per_run, evals = [], []
    for r in reversed(rows):
        try:
            data = state.load_run(r["run_dir"])
        except Exception:  # noqa: BLE001
            state.get_logger().exception("could not load %s", r.get("run_id"))
            continue
        label = f"{r['run_id'][4:19]} {r.get('dataset') or ''}"
        for meth, n in pd.Series([a.get("method") for a in data.get("alerts") or []]).value_counts().items():
            per_run.append({"run": label, "method": meth, "n": int(n)})
        ev = data.get("evaluation")
        if ev:
            evals.append({"Run": r["run_id"], "Found": ev.get("errors_found"), "Missed": ev.get("errors_missed"),
                          "Total": ev.get("errors_total"),
                          "Recall %": round(100 * ev["recall"], 1) if ev.get("recall") is not None else None,
                          "Precision %": round(100 * ev["precision"], 1) if ev.get("precision") is not None else None})
    if per_run:
        st.plotly_chart(charts.alerts_per_run_chart(per_run), width="stretch", config=charts.chart_config(), key="per_run")
        st.caption(f"The {len(rows)} most recent runs.")
    st.markdown("**Deliberate changes found or missed, per evaluated test run**")
    C.df_or_empty(pd.DataFrame(evals), "No test run has been evaluated yet (see the Evaluation page).")

    st.divider()
    st.subheader("Thresholds in use")
    try:
        profile, _ = state.settings()
        st.caption(f"From profile {profile.profile.id} version {profile.version}. They are changed only through the "
                   "Governance page, which creates a new profile version.")
        tdf = thresholds(profile)
        st.dataframe(tdf, hide_index=True, width="stretch", height=38 + 35 * len(tdf))
    except Exception as exc:  # noqa: BLE001
        C.friendly_error("The profile could not be read.", exc)


C.guard(body)
