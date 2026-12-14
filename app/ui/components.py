"""Reusable interface pieces: page frame, sidebar, chips, KPI cards, empty states, error guard.

Every page calls ``page_setup`` first: it applies the theme, draws the sidebar (role, current run,
"What is an alert?"), the page title with its one-sentence purpose, the selected-run bar and, on
alert pages, the banner "An alert is a possible issue to review, not a confirmed error".
"""
from __future__ import annotations

import html
import traceback
from typing import Any, Callable, Iterable, Optional

import pandas as pd
import streamlit as st

from ui import state
from ui.theme import (
    ALERT_BANNER,
    DATASET_LABELS,
    DECISION_ROLE,
    EVIDENCE_STATUS_COLOURS,
    GLOSSARY,
    ROLE_HINTS,
    ROLES,
    WHAT_IS_AN_ALERT,
    inject_css,
    run_status_colour,
    severity_colour,
    status_colour,
)

SAMPLE_BANNER = "Sample data – not a real run. These figures are invented to show the screens; start a real run on the Run page."


# --------------------------------------------------------------------------- chips and cards
def chip(text: str, colour: str, tooltip: str = "") -> str:
    t = f' title="{html.escape(tooltip)}"' if tooltip else ""
    return f'<span class="aegis-chip" style="background:{colour}"{t}>{html.escape(str(text))}</span>'


def outline_chip(text: str, tooltip: str = "") -> str:
    t = f' title="{html.escape(tooltip)}"' if tooltip else ""
    return f'<span class="aegis-chip-outline"{t}>{html.escape(str(text))}</span>'


def severity_chip(sev: Optional[str]) -> str:
    return chip(sev or "–", severity_colour(sev), GLOSSARY["severity"])


def severity_counts(alerts: list[dict]) -> str:
    """'High 3  Medium 5  Low 0' as coloured chips (count inside the chip, so it never wraps apart)."""
    n = {s: sum(1 for a in alerts if a.get("severity") == s) for s in ("High", "Medium", "Low")}
    return " ".join(chip(f"{s} {k}", severity_colour(s), GLOSSARY["severity"]) for s, k in n.items())


def status_chip(status: Optional[str]) -> str:
    return chip(status or "New", status_colour(status), "Review status of the alert")


def run_status_chip(status: Optional[str]) -> str:
    label = {"COMPLETED": "Completed", "RUNNING": "Running"}.get(status or "", (status or "Unknown").replace("_", " ").title())
    return chip(label, run_status_colour(status), "Run status")


def evidence_chip(status: Optional[str]) -> str:
    if not status:
        return outline_chip("No evidence yet")
    label = "Evidence complete" if status == "COMPLETE" else "Evidence incomplete"
    return chip(label, EVIDENCE_STATUS_COLOURS.get(status, "#757575"), GLOSSARY["evidence pack"])


def html_block(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def kpi_card(label: str, value: Any, sub: str = "", tooltip: str = "", colour: Optional[str] = None,
             small: bool = False) -> str:
    """KPI card. ``small`` uses a smaller value font (for long values such as run IDs)."""
    t = f' title="{html.escape(tooltip)}"' if tooltip else ""
    style = f' style="color:{colour}"' if colour else ""
    val = "–" if value is None or value == "" else value
    cls = "val small" if small else "val"
    return (
        f'<div class="aegis-card"{t}><div class="lbl">{html.escape(label)}</div>'
        f'<div class="{cls}"{style}>{html.escape(str(val))}</div>'
        f'<div class="sub">{sub}</div></div>'
    )


def kpi_row(cards: list[str]) -> None:
    cols = st.columns(len(cards))
    for c, card in zip(cols, cards):
        with c:
            html_block(card)


def purpose(text: str) -> None:
    html_block(f'<div class="aegis-purpose">{text}</div>')


def alert_banner() -> None:
    html_block(f'<div class="aegis-banner"><b>Remember:</b> {html.escape(ALERT_BANNER)}</div>')


def sample_banner() -> None:
    html_block(f'<div class="aegis-sample"><b>{html.escape(SAMPLE_BANNER)}</b></div>')


def link(page: str, label: str, icon: str = ":material/arrow_forward:") -> None:
    """Link to another page; never breaks the page if the link cannot be drawn."""
    try:
        st.page_link(page, label=label, icon=icon)
    except Exception:  # noqa: BLE001 - e.g. page opened on its own (tests); show plain text instead
        st.caption(f"→ {label} (see the menu on the left)")


def go(page: str) -> None:
    """Switch page; falls back to a hint if switching is not possible."""
    try:
        st.switch_page(page)
    except Exception:  # noqa: BLE001 - RerunException is a BaseException and passes through
        st.info("Open the page from the menu on the left.")


def empty_state(message: str, page: Optional[str] = None, label: str = "Go to the Run page") -> None:
    st.info(message)
    if page:
        link(page, label)


def fmt_num(v: Any, digits: int = 2) -> str:
    if v is None:
        return "–"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if f != f:  # NaN
        return "–"
    return f"{f:,.{digits}f}"


def fmt_pct(v: Any, digits: int = 1) -> str:
    return "–" if v is None else f"{fmt_num(v, digits)}%"


def fmt_time(iso: Any) -> str:
    if not iso:
        return "–"
    s = str(iso)
    return s.replace("T", " ")[:19]


# --------------------------------------------------------------------------- error guard
def friendly_error(message: str, exc: Optional[BaseException] = None) -> None:
    """Show a plain message; log the technical detail (never a raw traceback on screen)."""
    if exc is not None:
        state.get_logger().error("%s\n%s", message, "".join(traceback.format_exception(exc)))
    st.error(f"{message} The technical details were written to the interface log (app/logs/ui.log).")


def guard(body: Callable[[], None]) -> None:
    """Run a page body; any unexpected problem becomes a friendly message."""
    try:
        body()
    except Exception as exc:  # noqa: BLE001 - Streamlit control flow (stop/rerun) is BaseException
        friendly_error("Something went wrong while showing this page.", exc)


# --------------------------------------------------------------------------- sidebar
def _on_role_change(key: str) -> None:
    state.set_role(st.session_state.get(key))


def _on_run_change(key: str) -> None:
    state.set_run_id(st.session_state.get(key))


def sidebar() -> None:
    """Role and current run selectors.

    The widget keys include the current value: on a multipage app Streamlit drops the state of a widget
    that was not drawn in the previous page run, so a fixed key could show the default role while the
    session holds another one. A fresh key per value always shows the value kept in the session.
    """
    with st.sidebar:
        st.markdown("### AEGIS")
        st.caption("Anomaly detection, explanation, review and evidence on public BIS credit data.")

        role = state.get_role()
        role_key = f"_w_role::{role}"
        st.selectbox(
            "Your role",
            ROLES,
            index=ROLES.index(role),
            key=role_key,
            on_change=_on_role_change,
            args=(role_key,),
            help="Choose the role you act in. Only a Business reviewer can record decisions on alerts.",
        )
        st.caption(ROLE_HINTS.get(role, ""))

        try:
            rows = state.list_runs()
        except Exception as exc:  # noqa: BLE001
            state.get_logger().exception("listing runs failed: %s", exc)
            rows = []
        if rows:
            ids = [r["run_id"] for r in rows]
            by_id = {r["run_id"]: r for r in rows}
            cur = state.get_run_id()
            if cur not in ids:
                cur = ids[0]
                state.set_run_id(cur)
            run_key = f"_w_run::{cur}"
            st.selectbox(
                "Current run",
                ids,
                index=ids.index(cur),
                key=run_key,
                on_change=_on_run_change,
                args=(run_key,),
                format_func=lambda rid: f"{rid}  ({by_id[rid].get('dataset') or '?'})",
                help="Every page shows this run. Open another run here or on the Runs page.",
            )
            if any(r.get("sample") for r in rows):
                st.caption(":violet[Showing sample data: no real run yet.]")
        else:
            st.caption("No run yet – start one on the Run page.")

        st.divider()
        st.markdown("**What is an alert?**")
        html_block(f'<div class="aegis-note">{WHAT_IS_AN_ALERT.replace("**", "")}</div>')
        with st.expander("Words used in AEGIS"):
            for term in ("MAD", "robust z-score", "change-point", "hash", "manifest", "precision", "recall", "replay", "freeze"):
                st.markdown(f"**{term}** – {GLOSSARY[term]}")


def can_decide() -> bool:
    return state.get_role() == DECISION_ROLE


# --------------------------------------------------------------------------- page frame
def run_bar(run: dict) -> None:
    ident = run.get("identity") or {}
    row = run.get("row") or {}
    ev = state.latest_evidence(run)
    pct, ev_status = state.completion_of(ev)
    dataset = ident.get("dataset") or row.get("dataset") or "?"
    parts = [
        f"<b>Run</b> <code>{html.escape(str(ident.get('run_id') or row.get('run_id')))}</code>",
        html.escape(DATASET_LABELS.get(dataset, dataset)),
        f"started {html.escape(fmt_time(ident.get('started_at') or row.get('started_at')))}",
        run_status_chip(ident.get("status") or row.get("status")),
        evidence_chip(ev_status) + (f" {fmt_pct(pct)}" if pct is not None else ""),
    ]
    if ev:
        parts.append(f"evidence v{ev.get('version')}")
    if run.get("frozen"):
        parts.append(outline_chip("Alerts frozen", GLOSSARY["freeze"]))
    html_block('<div class="aegis-runbar">' + " &nbsp;·&nbsp; ".join(parts) + "</div>")


def page_setup(title: str, purpose_text: str, *, alert_page: bool = False, needs_run: bool = True,
               icon: str = ":material/shield:") -> Optional[dict]:
    """Common frame of every page. Returns the selected run (dict) or None."""
    st.set_page_config(page_title=f"AEGIS – {title}", page_icon=icon, layout="wide",
                       initial_sidebar_state="expanded")
    inject_css()
    sidebar()
    st.title(title)
    purpose(purpose_text)
    run = None
    try:
        run = state.selected_run()
    except Exception as exc:  # noqa: BLE001
        friendly_error("The selected run could not be read.", exc)
    if run is not None:
        if run.get("sample"):
            sample_banner()
        run_bar(run)
    if alert_page:
        alert_banner()
    if needs_run and run is None:
        empty_state("No run yet – start one on the Run page.", "Home.py")
        st.stop()
    return run


def nav_buttons(items: Iterable[tuple[str, str]]) -> None:
    """Row of links to the next steps of the demo journey."""
    items = list(items)
    cols = st.columns(len(items))
    for c, (page, label) in zip(cols, items):
        with c:
            link(page, label)


def next_step(text: str, page: str, label: str) -> None:
    """'Next step' strip at the bottom of a page of the demo journey Run -> Alerts -> Review -> Evidence -> Evaluation."""
    html_block(f'<div class="aegis-next"><b>Next step:</b> {html.escape(text)}</div>')
    link(page, label)


def df_or_empty(df: pd.DataFrame, message: str, **kwargs: Any) -> None:
    if df is None or df.empty:
        st.caption(message)
    else:
        st.dataframe(df, hide_index=True, width="stretch", **kwargs)


def style_chips(df: pd.DataFrame, severity_col: Optional[str] = "Severity", status_col: Optional[str] = "Status"):
    """Colour the severity and status cells of a table like the chips."""
    def sev(v: Any) -> str:
        return f"background-color:{severity_colour(v)};color:white;font-weight:600" if v else ""

    def stat(v: Any) -> str:
        return f"background-color:{status_colour(v)};color:white" if v else ""

    sty = df.style
    if severity_col and severity_col in df.columns:
        sty = sty.map(sev, subset=[severity_col])
    if status_col and status_col in df.columns:
        sty = sty.map(stat, subset=[status_col])
    return sty


def step_tracker(steps: list[tuple[str, str, str]]) -> str:
    """steps = [(name, state, note)] with state in done|fail|run|later|todo."""
    icons = {"done": "✓", "fail": "✗", "run": "…", "later": "○", "todo": "○"}
    cells = []
    for name, st_, note in steps:
        cells.append(
            f'<div class="aegis-step {st_}"><div class="ico">{icons.get(st_, "○")}</div>'
            f"<div><b>{html.escape(name)}</b></div><div class='aegis-muted'>{html.escape(note)}</div></div>"
        )
    return '<div class="aegis-steps">' + "".join(cells) + "</div>"
