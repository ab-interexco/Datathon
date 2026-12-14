"""AEGIS – Runs (FR-UI-05): every saved run, searchable and filterable; open any run."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import ui  # noqa: F401
from ui import components as C, state
from ui.theme import DATASET_LABELS, GLOSSARY


def body() -> None:
    C.page_setup("Runs", "Find any saved run – by ID, date, dataset, status or evidence completion – and open it.",
                 needs_run=False)
    rows = state.list_runs()
    if not rows:
        C.empty_state("No run yet – start one on the Run page.", "Home.py")
        return
    df = pd.DataFrame(rows)
    for col in ("run_id", "started_at", "dataset", "status", "evidence_status", "completion_pct", "alerts_total",
                "run_by", "profile_version", "replay_of", "evidence_version"):
        if col not in df.columns:
            df[col] = None
    df["date"] = df["started_at"].astype(str).str[:10]

    with st.container(border=True):
        c1, c2, c3, c4, c5 = st.columns([2, 1.2, 1.4, 1.4, 1.4])
        q = c1.text_input("Search by run ID", placeholder="e.g. test or 20261214", key="runs_q")
        dsets = c2.multiselect("Dataset", sorted(df["dataset"].dropna().unique()), placeholder="All")
        stats = c3.multiselect("Run status", sorted(df["status"].dropna().unique()), placeholder="All",
                               format_func=lambda v: str(v).replace("_", " ").capitalize())
        evs = c4.multiselect("Evidence", sorted(df["evidence_status"].dropna().unique()), placeholder="All",
                             format_func=lambda v: str(v).capitalize(),
                             help=GLOSSARY["evidence pack"])
        dates = sorted(df["date"].dropna().unique())
        dsel = c5.multiselect("Date", dates, placeholder="All")
        min_pct = st.slider("Minimum evidence completion (%)", 0, 100, 0, help=GLOSSARY["completion"])
    f = df
    if q:
        f = f[f["run_id"].str.contains(q, case=False, na=False)]
    if dsets:
        f = f[f["dataset"].isin(dsets)]
    if stats:
        f = f[f["status"].isin(stats)]
    if evs:
        f = f[f["evidence_status"].isin(evs)]
    if dsel:
        f = f[f["date"].isin(dsel)]
    if min_pct:
        f = f[pd.to_numeric(f["completion_pct"], errors="coerce").fillna(-1) >= min_pct]

    st.markdown(f"**{len(f)} run(s)** shown out of {len(df)}. Tick a row, then open its alerts or its evidence.")
    if f.empty:
        st.info("No run matches these filters.")
        return
    view = pd.DataFrame({
        "Run ID": f["run_id"],
        "Started": f["started_at"].map(C.fmt_time),
        "Dataset": f["dataset"].map(lambda d: DATASET_LABELS.get(d, d).split(" (")[0] if d else "–"),
        "Run status": f["status"].map(lambda v: str(v).replace("_", " ").capitalize() if v else "–"),
        "Evidence": f["evidence_status"].map(lambda v: str(v).capitalize() if v else "–"),
        "Completion %": pd.to_numeric(f["completion_pct"], errors="coerce"),
        "Alerts": pd.to_numeric(f["alerts_total"], errors="coerce"),
        "Run by": f["run_by"],
        "Replay of": f["replay_of"],
    }).reset_index(drop=True)

    def colour_status(v):
        if v in ("Completed", "Complete"):
            return "color:#2E7D32;font-weight:600"
        if isinstance(v, str) and (v.startswith("Failed") or v == "Incomplete"):
            return "color:#C62828;font-weight:600"
        return ""

    event = st.dataframe(
        view.style.map(colour_status, subset=["Run status", "Evidence"]), hide_index=True, width="stretch",
        on_select="rerun", selection_mode="single-row", key="runs_table",
        column_config={"Completion %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%",
                                                                       help=GLOSSARY["completion"])},
    )
    sel = list(getattr(getattr(event, "selection", None), "rows", []) or [])
    rid = view.iloc[min(sel[0], len(view) - 1)]["Run ID"] if sel else state.get_run_id()
    if rid not in set(view["Run ID"]):
        rid = view.iloc[0]["Run ID"]
    st.write("")
    c1, c2, c3 = st.columns([2.2, 1, 1])
    c1.markdown(f"Selected: **{rid}**" + ("  ·  already the current run" if rid == state.get_run_id() else ""))
    if c2.button("Open alerts", type="primary", icon=":material/list_alt:", key="open_alerts"):
        state.set_run_id(rid)
        C.go("pages/1_Alerts.py")
    if c3.button("Open evidence", icon=":material/inventory_2:", key="open_evidence"):
        state.set_run_id(rid)
        C.go("pages/3_Evidence.py")


C.guard(body)
