"""Alert table and alert detail, shared by the Alerts, Review and Reviewer-time pages (FR-UI-02, FR-UI-03).

Only displays what the pipeline saved: summary, reason, score versus threshold, triggering factors,
supporting observations, and charts of the saved values.
"""
from __future__ import annotations

import html
from typing import Optional

import pandas as pd
import streamlit as st

from ui import charts, components as C, state
from ui.theme import GLOSSARY, METHOD_HELP, reason_label, series_label

try:  # labels from the data contracts (aegis/models.py)
    from aegis.models import ANOMALY_CODES, METHOD_CODES
except Exception:  # noqa: BLE001
    ANOMALY_CODES, METHOD_CODES = {}, {}


def method_label(code: Optional[str]) -> str:
    return f"{code} – {METHOD_CODES.get(code or '', '')}".strip(" –")


def anomaly_label(code: Optional[str]) -> str:
    return f"{code} – {ANOMALY_CODES.get(code or '', '')}".strip(" –")


def score_text(a: dict) -> str:
    if a.get("score") is None or a.get("threshold") is None:
        return "rule check"
    return f"{C.fmt_num(a['score'])} / {C.fmt_num(a['threshold'])}"


def group_rows(alerts: list[dict]) -> pd.DataFrame:
    """One row per alert group (same series and quarter), ranked (decision D-006)."""
    groups: dict[str, dict] = {}
    for a in alerts:
        g = groups.setdefault(a.get("group_id") or a.get("alert_id"), {
            "Rank": a.get("rank"), "Severity": a.get("severity"), "Series": a.get("series_id"),
            "Period": a.get("period"), "_reasons": [], "_methods": [], "_scores": [], "_status": [],
            "_ids": [], "_sevw": 0, "group_id": a.get("group_id"),
        })
        w = {"High": 3, "Medium": 2, "Low": 1}.get(a.get("severity") or "", 0)
        if w > g["_sevw"]:
            g["_sevw"], g["Severity"] = w, a.get("severity")
        if a.get("rank") is not None and (g["Rank"] is None or a["rank"] < g["Rank"]):
            g["Rank"] = a["rank"]
        g["_reasons"].append(reason_label(a.get("reason_code")))
        g["_methods"].append(a.get("method"))
        g["_scores"].append(f"{a.get('method')}: {score_text(a)}")
        g["_status"].append(a.get("review_status") or "New")
        g["_ids"].append(a.get("alert_id"))
    rows = []
    for g in groups.values():
        statuses = sorted(set(g["_status"]))
        rows.append({
            "Rank": g["Rank"], "Severity": g["Severity"], "Series": g["Series"], "Period": g["Period"],
            "Reason": ", ".join(dict.fromkeys(g["_reasons"])),
            "Score / threshold": "; ".join(g["_scores"]),
            "Methods": ", ".join(sorted(set(m for m in g["_methods"] if m))),
            "Status": statuses[0] if len(statuses) == 1 else "Mixed",
            "Alerts": len(g["_ids"]), "group_id": g["group_id"],
        })
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(["Rank", "Series"], na_position="first").reset_index(drop=True)
    return df


def chips_line(a: dict) -> str:
    return " ".join([
        C.severity_chip(a.get("severity")),
        C.status_chip(a.get("review_status")),
        C.outline_chip(anomaly_label(a.get("anomaly_code")), "Anomaly type (brief Appendix A)"),
        C.outline_chip(method_label(a.get("method")), METHOD_HELP.get(a.get("method") or "", "")),
        C.outline_chip(f"Rank {a.get('rank')}", GLOSSARY["rank"]) if a.get("rank") is not None else "",
        C.chip("Explanation incomplete", "#C62828", "Control EX-01 found a missing part in this explanation")
        if a.get("explanation_status") == "INCOMPLETE" else "",
    ])


def summary_box(a: dict) -> None:
    C.html_block(f'<div class="aegis-summary">{html.escape(a.get("summary") or "No summary saved for this alert.")}</div>')
    if a.get("explanation_status") == "INCOMPLETE":
        st.warning("The explanation of this alert is marked incomplete (control EX-01).")


def observations_frame(a: dict) -> pd.DataFrame:
    obs = a.get("supporting_observations") or []
    df = pd.DataFrame(obs, columns=["series_id", "period", "value"])
    if df.empty:
        return df
    df["This alert"] = (df["series_id"] == a.get("series_id")) & (df["period"] == a.get("period"))
    df["This alert"] = df["This alert"].map({True: "◀ alert quarter", False: ""})
    return df.rename(columns={"series_id": "Series", "period": "Quarter", "value": "Value"})


def facts(a: dict) -> None:
    c1, c2, c3 = st.columns(3)
    with c1:
        if a.get("score") is not None and a.get("threshold") is not None:
            st.metric(f"Score (alert limit {C.fmt_num(a['threshold'])})", f"{C.fmt_num(a['score'])}",
                      help=GLOSSARY["score"] + " " + GLOSSARY["threshold"])
        else:
            st.metric("Score vs threshold", "Rule check", help="Data-quality and evidence rules have no score: the rule is met or not.")
    with c2:
        st.metric("Observed value", C.fmt_num(a.get("observed_value"), 3) if a.get("observed_value") is not None else "none",
                  help="The value saved for this series and quarter (none = missing).")
    with c3:
        er = a.get("expected_range")
        st.metric("Expected range", f"{C.fmt_num(er[0])} to {C.fmt_num(er[1])}" if er else "–", help=GLOSSARY["expected range"])
    st.caption(
        f"Reason code **{a.get('reason_code')}** ({reason_label(a.get('reason_code'))}) · control {a.get('control_id')} · "
        f"method version {a.get('method_version')} · alert ID `{a.get('alert_id')}`"
    )


def alert_detail(a: dict, run: dict, *, key: str, show_chart: bool = True) -> None:
    """Full detail of one alert (FR-UI-03)."""
    C.html_block(chips_line(a))
    st.write("")
    summary_box(a)
    st.write("")
    facts(a)
    left, right = st.columns([1, 1.25])
    with left:
        st.markdown("**What triggered the alert**")
        factors = a.get("triggering_factors") or []
        if factors:
            st.markdown("\n".join(f"- {f}" for f in factors))
        else:
            st.caption("No triggering factor saved.")
        rv = a.get("reference_values") or {}
        also = rv.get("also_flagged") or []
        if also:
            items = []
            for x in also:
                if isinstance(x, dict):
                    sc = (f" (score {C.fmt_num(x.get('score'))} vs limit {C.fmt_num(x.get('threshold'))})"
                          if x.get("score") is not None and x.get("threshold") is not None else "")
                    items.append(f"{method_label(x.get('method'))}: {reason_label(x.get('reason'))}{sc}")
                else:
                    items.append(str(x))
            st.markdown("**Also flagged by:**\n" + "\n".join(f"- {i}" for i in items))
        if rv.get("moved_back_next_quarter"):
            st.info("The value moved back the next quarter: this looks like a one-off value rather than a lasting change.")
        if a.get("reason_code") == "PERSISTENT_SHIFT":
            measure = rv.get("shift_measure")
            if measure == "standardised" and rv.get("standardised_shift") is not None:
                st.caption(f"Size of the shift: {C.fmt_num(rv.get('shift'))} ({C.fmt_num(rv['standardised_shift'], 1)} times the "
                           "usual quarter-to-quarter movement), measured this way because the series can be near zero.")
            elif rv.get("relative_shift") is not None:
                st.caption(f"Size of the shift: {float(rv['relative_shift']):.0%} of the previous level.")
        if a.get("reason_code") == "UNUSUAL_COMBINATION" and isinstance(rv.get("features"), dict):
            # M5: the movements the model looked at, each next to its usual range (values from the engine)
            rows = []
            for k in ("change_credit", "change_ratio", "change_gap", "peer_dev"):
                f = rv["features"].get(k)
                if not isinstance(f, dict):
                    continue
                unit = f.get("unit_label") or ""
                kind = "difference from other countries" if f.get("kind") == "peer_deviation" else "change"
                rows.append({
                    "Movement": f"{series_label(f.get('series'))}: {kind}" + (" (stands out most)" if k == rv.get("standout_feature") else ""),
                    "This quarter": f"{C.fmt_num(f.get('value'))} {unit}".strip(),
                    "Usual range": f"{C.fmt_num(f.get('usual_low'))} to {C.fmt_num(f.get('usual_high'))} {unit}".strip(),
                    "Outside?": "yes" if f.get("outside_usual_range") else "no",
                })
            if rows:
                st.markdown("**What moved this quarter**")
                st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        if a.get("comparison_group") and a.get("reason_code") != "UNUSUAL_COMBINATION":
            st.markdown(f"**Compared with:** {', '.join(a['comparison_group'])}")
        if a.get("reason_code") == "EVIDENCE_GAP":
            missing = (a.get("reference_values") or {}).get("missing_items") or []
            if missing:
                st.markdown("**Missing evidence items**")
                st.markdown("\n".join(f"- {m}" for m in missing))
    with right:
        st.markdown("**Supporting observations**")
        C.df_or_empty(observations_frame(a), "No supporting observations saved.",
                      column_config={"Value": st.column_config.NumberColumn(format="%.3f")})
    if not show_chart or a.get("series_id") == "RUN.EVIDENCE":
        return
    clean = state.read_clean(run["run_dir"])
    code = a.get("reason_code")
    if code == "PEER_DIVERGENCE":
        t1, t2 = st.tabs(["Peer countries in the same quarter", "The series over time"])
        with t1:
            st.plotly_chart(charts.peers_chart(a), width="stretch", config=charts.chart_config(), key=f"{key}-peers")
            st.caption(GLOSSARY["peer divergence"])
        with t2:
            st.plotly_chart(charts.series_chart(clean, a), width="stretch", config=charts.chart_config(), key=f"{key}-series")
    elif code == "CROSS_SERIES_INCONSISTENCY":
        st.plotly_chart(charts.two_series_chart(clean, a), width="stretch", config=charts.chart_config(), key=f"{key}-two")
        st.caption(GLOSSARY["implied GDP"])
    else:
        st.plotly_chart(charts.series_chart(clean, a), width="stretch", config=charts.chart_config(), key=f"{key}-series")
        extra = (" Dashed and dotted lines: average level before, expected level after, and actual level after the change."
                 if code == "PERSISTENT_SHIFT" else "")
        st.caption(f"{series_label(a.get('series'))}. The large dot is the alert quarter; the green bar, when shown, is the "
                   "expected range." + extra)
