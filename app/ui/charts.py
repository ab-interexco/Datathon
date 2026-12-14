"""Plotly charts of the AEGIS interface (FR-UI-03, FR-UI-06, FR-UI-08, FR-UI-09).

Charts only display numbers already saved by the pipeline (clean dataset, alert fields,
reference values). They never compute detection.
"""
from __future__ import annotations

from typing import Any, Optional

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from ui.theme import METHOD_COLOURS, PRIMARY, SEVERITY_COLOURS, series_label

FONT = dict(family="Segoe UI, Helvetica, Arial, sans-serif", size=13, color="#1B2430")
GRID = "#E6EAF0"


def _layout(fig: go.Figure, title: str = "", height: int = 380) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, x=0, font=dict(size=15)),
        font=FONT,
        height=height,
        margin=dict(l=10, r=10, t=50 if title else 20, b=10),
        plot_bgcolor="white",
        paper_bgcolor="white",
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1),
        hovermode="x unified",
    )
    fig.update_xaxes(showgrid=False, linecolor="#B0BAC7", type="category")
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def _series_frame(clean: Optional[pd.DataFrame], series_id: str, alert: dict) -> pd.DataFrame:
    """Values of one series from the clean dataset; falls back to the alert's supporting observations."""
    if clean is not None and not clean.empty and "series_id" in clean.columns:
        df = clean.loc[clean["series_id"] == series_id, ["period", "value"]].copy()
        if not df.empty:
            return df.drop_duplicates("period").sort_values("period")
    obs = [o for o in alert.get("supporting_observations") or [] if o.get("series_id") == series_id]
    return pd.DataFrame(obs, columns=["period", "value"]).sort_values("period") if obs else pd.DataFrame(columns=["period", "value"])


def _zoom(fig: go.Figure, periods: list[str], centre: str, half: int = 14) -> None:
    if centre in periods:
        i = periods.index(centre)
        lo, hi = max(0, i - half), min(len(periods) - 1, i + max(4, half // 3))
        fig.update_xaxes(range=[lo - 0.5, hi + 0.5])


def series_chart(clean: Optional[pd.DataFrame], alert: dict) -> go.Figure:
    """The series with the alert quarter highlighted and the expected range band (FR-UI-03)."""
    sid = alert.get("series_id", "")
    period = alert.get("period", "")
    sev = alert.get("severity")
    rv = alert.get("reference_values") or {}
    df = _series_frame(clean, sid, alert)
    fig = go.Figure()
    periods = df["period"].astype(str).tolist()
    fig.add_trace(go.Scatter(x=periods, y=df["value"], mode="lines+markers", name=series_label(alert.get("series")),
                             line=dict(color=PRIMARY, width=2), marker=dict(size=4)))

    # expected range band at the alert quarter
    er = alert.get("expected_range")
    if er and len(er) == 2 and period:
        lo, hi = float(er[0]), float(er[1])
        fig.add_trace(go.Scatter(x=[period, period], y=[lo, hi], mode="lines", name="Expected range",
                                 line=dict(color="rgba(46,125,50,0.35)", width=18),
                                 hovertemplate="Expected range %{y:,.2f}<extra></extra>"))

    # level before / after for a lasting shift (M3)
    if alert.get("reason_code") == "PERSISTENT_SHIFT":
        before = rv.get("before_periods") or []
        after = rv.get("after_periods") or []
        if before and rv.get("before_mean") is not None:
            fig.add_trace(go.Scatter(x=before, y=[rv["before_mean"]] * len(before), mode="lines", name="Average before",
                                     line=dict(color="#757575", dash="dash", width=2)))
        if after and rv.get("expected_after_mean") is not None:
            fig.add_trace(go.Scatter(x=after, y=[rv["expected_after_mean"]] * len(after), mode="lines",
                                     name="Expected level after (usual trend)", line=dict(color="#2E7D32", dash="dot", width=2)))
        if after and rv.get("after_mean") is not None:
            fig.add_trace(go.Scatter(x=after, y=[rv["after_mean"]] * len(after), mode="lines", name="Actual average after",
                                     line=dict(color="#C62828", dash="dash", width=2)))

    # repeated values (stale series)
    if alert.get("reason_code") == "STALE_SERIES":
        rep = rv.get("repeated_periods") or []
        sub = df[df["period"].isin(rep)]
        fig.add_trace(go.Scatter(x=sub["period"], y=sub["value"], mode="markers", name="Repeated value",
                                 marker=dict(size=11, color=SEVERITY_COLOURS.get(sev, "#C62828"), symbol="square")))

    # the alert point
    point = df[df["period"] == period]
    yv = alert.get("observed_value")
    if not point.empty and pd.notna(point["value"].iloc[0]):
        yv = float(point["value"].iloc[0])
    colour = SEVERITY_COLOURS.get(sev, "#C62828")
    if period and period != "N/A" and period not in periods:
        # e.g. a missing quarter: place it on the axis in time order
        periods = sorted(set(periods + [period]))
        fig.update_xaxes(categoryorder="array", categoryarray=periods)
    if period and yv is not None:
        fig.add_trace(go.Scatter(x=[period], y=[yv], mode="markers", name="Alert quarter",
                                 marker=dict(size=15, color=colour, line=dict(color="white", width=2))))
    elif period and period != "N/A":
        fig.add_vline(x=period, line=dict(color=colour, dash="dot", width=2))
        fig.add_annotation(x=period, yref="paper", y=1, text="No value for this quarter", showarrow=False,
                           font=dict(color=colour))
    _zoom(fig, periods, period)
    unit = (rv.get("unit_label") or "")
    return _layout(fig, f"{sid} – {series_label(alert.get('series'))}{(' (' + unit + ')') if unit else ''}")


def peers_chart(alert: dict) -> go.Figure:
    """AN06: change of the country versus each peer in the same quarter, with the peer median."""
    rv = alert.get("reference_values") or {}
    peers = dict(rv.get("peer_values") or {})
    country = alert.get("country", "")
    own = rv.get("change")
    if own is not None:
        peers[country] = own
    names = sorted(peers, key=lambda c: peers[c])
    colours = [SEVERITY_COLOURS.get(alert.get("severity"), "#C62828") if c == country else "#90A4AE" for c in names]
    fig = go.Figure(go.Bar(x=names, y=[peers[c] for c in names], marker_color=colours,
                           hovertemplate="%{x}: %{y:+.2f}<extra></extra>", name="Change in the quarter"))
    if rv.get("peer_median") is not None:
        fig.add_hline(y=float(rv["peer_median"]), line=dict(color=PRIMARY, dash="dash"),
                      annotation_text=f"Peer median {float(rv['peer_median']):+.2f}", annotation_position="top left")
    fig = _layout(fig, f"Change in {alert.get('period')} – {country} versus peer countries", height=330)
    fig.update_layout(hovermode="closest", showlegend=False)
    return fig


def two_series_chart(clean: Optional[pd.DataFrame], alert: dict) -> go.Figure:
    """AN07: credit and credit-to-GDP ratio of the same country, plus implied GDP (FR-UI-03)."""
    country = alert.get("country", "")
    period = alert.get("period", "")
    credit = _series_frame(clean, f"{country}.CREDIT", alert)
    ratio = _series_frame(clean, f"{country}.RATIO", alert)
    implied = pd.DataFrame([o for o in alert.get("supporting_observations") or []
                            if str(o.get("series_id", "")).endswith(".IMPLIED_GDP")], columns=["period", "value"])
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.65, 0.35], vertical_spacing=0.08,
                        specs=[[{"secondary_y": True}], [{"secondary_y": False}]])
    fig.add_trace(go.Scatter(x=credit["period"], y=credit["value"], name="Credit (bn)", line=dict(color=PRIMARY, width=2)),
                  row=1, col=1, secondary_y=False)
    fig.add_trace(go.Scatter(x=ratio["period"], y=ratio["value"], name="Credit-to-GDP ratio (%)",
                             line=dict(color="#EF6C00", width=2)), row=1, col=1, secondary_y=True)
    if not implied.empty:
        fig.add_trace(go.Bar(x=implied["period"], y=implied["value"], name="Implied GDP (credit / ratio x 100)",
                             marker_color="#90A4AE"), row=2, col=1)
    for r in (1, 2):
        fig.add_vline(x=period, line=dict(color=SEVERITY_COLOURS.get(alert.get("severity"), "#C62828"), dash="dot"), row=r, col=1)
    fig.update_xaxes(type="category", showgrid=False, linecolor="#B0BAC7")
    allp = sorted(set(credit["period"].astype(str)) | set(ratio["period"].astype(str)))
    if allp:
        fig.update_xaxes(categoryorder="array", categoryarray=allp)
        if period in allp:
            i = allp.index(period)
            fig.update_xaxes(range=[max(0, i - 12) - 0.5, min(len(allp) - 1, i + 4) + 0.5])
    fig.update_yaxes(gridcolor=GRID)
    fig.update_layout(title=dict(text=f"{country}: credit and credit-to-GDP ratio around {period}", x=0, font=dict(size=15)),
                      font=FONT, height=460, margin=dict(l=10, r=10, t=50, b=10), plot_bgcolor="white",
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1), hovermode="x unified")
    return fig


def alerts_by_period_chart(alerts: list[dict]) -> go.Figure:
    """Stacked bars: number of alerts per quarter and method (FR-UI-09)."""
    rows = [{"period": a.get("period"), "method": a.get("method")} for a in alerts
            if a.get("period") and a.get("period") != "N/A"]
    fig = go.Figure()
    if rows:
        df = pd.DataFrame(rows).value_counts().reset_index(name="n")
        periods = sorted(df["period"].unique())
        for m in sorted(df["method"].unique()):
            sub = df[df["method"] == m].set_index("period").reindex(periods)["n"].fillna(0)
            fig.add_trace(go.Bar(x=periods, y=sub.values, name=m, marker_color=METHOD_COLOURS.get(m, "#90A4AE")))
    fig = _layout(fig, "Alerts per quarter, by method", height=360)
    fig.update_layout(barmode="stack", hovermode="closest")
    fig.update_yaxes(title="Alerts", rangemode="tozero", tickformat="d", nticks=8)
    return fig


def alerts_per_run_chart(rows: list[dict]) -> go.Figure:
    """Stacked bars: alerts per run and method."""
    fig = go.Figure()
    if rows:
        df = pd.DataFrame(rows)
        runs = list(dict.fromkeys(df["run"]))
        for m in sorted(df["method"].unique()):
            sub = df[df["method"] == m].groupby("run")["n"].sum().reindex(runs).fillna(0)
            fig.add_trace(go.Bar(x=runs, y=sub.values, name=m, marker_color=METHOD_COLOURS.get(m, "#90A4AE")))
    fig = _layout(fig, "Alerts per run, by method", height=340)
    fig.update_layout(barmode="stack", hovermode="closest")
    return fig


def completion_gauge(pct: Optional[float], threshold: float) -> go.Figure:
    """Evidence completion gauge: green at or above the threshold, red below (FR-UI-06)."""
    value = float(pct or 0)
    colour = "#2E7D32" if value >= threshold else "#C62828"
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        number=dict(suffix="%", valueformat=".1f", font=dict(size=28, color=colour)),
        gauge=dict(
            axis=dict(range=[0, 100], tickwidth=1, tickvals=[0, 25, 50, 75, 100], tickfont=dict(size=11)),
            bar=dict(color=colour, thickness=0.35),
            steps=[dict(range=[0, threshold], color="#FDECEA"), dict(range=[threshold, 100], color="#E8F5E9")],
            threshold=dict(line=dict(color="#1B2430", width=3), thickness=0.8, value=threshold),
        ),
    ))
    fig.update_layout(height=210, margin=dict(l=30, r=34, t=24, b=6), font=FONT, paper_bgcolor="white")
    return fig


def reviewer_time_chart(records: list[dict]) -> go.Figure:
    """Seconds per decision for format A and format B (FR-UI-08)."""
    fig = go.Figure()
    for fmt, colour in (("A", "#90A4AE"), ("B", PRIMARY)):
        secs = [r["seconds"] for r in records if r.get("format") == fmt and r.get("seconds") is not None]
        if secs:
            fig.add_trace(go.Box(y=secs, name=f"Format {fmt}", marker_color=colour, boxpoints="all", jitter=0.3))
    fig = _layout(fig, "Seconds per decision", height=320)
    fig.update_layout(hovermode="closest", showlegend=False)
    fig.update_xaxes(type="-")
    fig.update_yaxes(title="Seconds")
    return fig


def chart_config() -> dict[str, Any]:
    return {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]}
