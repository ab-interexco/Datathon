"""AEGIS – Review (FR-UI-04, FR-REV-01..05): record a human decision on an alert, see its history,
close the review and regenerate the evidence pack."""
from __future__ import annotations

import html
from datetime import date

import pandas as pd
import streamlit as st

import ui  # noqa: F401
from ui import actions, alert_view as AV, components as C, state
from ui.theme import DECISION_ROLE, reason_label

try:  # the review rules come from the pipeline (FR-REV-02 / control RV-01)
    from aegis.pipeline import review as R
except Exception:  # noqa: BLE001 - not importable: the form still shows, saving is disabled
    R = None

# Fields required per status. aegis.pipeline.review.validate_decision is the judge; this map only
# decides which fields to show (taken from the pipeline when available).
COMMON = tuple(getattr(R, "COMMON_REQUIRED", ("reviewer_id", "reason")))
REQUIRED = dict(getattr(R, "STATUS_REQUIRED", {
    "Confirmed anomaly": ("proposed_action",),
    "Expected movement": ("why_valid",),
    "False positive": ("feedback_label",),
    "Deferred": ("information_needed", "follow_up_owner", "target_review_date"),
}))
LABELS = {
    "reviewer_id": "Reviewer ID",
    "reason": "Reason for your decision",
    "proposed_action": "Proposed action",
    "why_valid": "Why the movement is valid",
    "feedback_label": "Why is it a false positive?",
    "information_needed": "Information needed to decide",
    "follow_up_owner": "Follow-up owner",
    "target_review_date": "Target review date",
}
HELP = {
    "reason": "In a sentence: what you checked and what you concluded.",
    "proposed_action": "What should happen next, e.g. ask the data team to correct the value at the source.",
    "why_valid": "The real-world reason for the movement, e.g. COVID-19, a known revision, a policy change.",
    "feedback_label": "This label helps tune the thresholds later (feedback export).",
    "information_needed": "What you need before you can decide.",
    "follow_up_owner": "Who will get that information.",
    "target_review_date": "When the alert should be decided. After this date it is shown as overdue.",
}
FEEDBACK_TEXT = {
    "threshold_too_low": "Threshold too low (the check is too sensitive)",
    "genuine_economic_event": "Genuine economic event",
    "data_revision": "Data revision at the source",
    "method_limitation": "Limitation of the method",
    "other": "Other",
}


def _k(aid: str, field: str) -> str:
    return f"rv_{aid}_{field}"


def build_decision(alert: dict, run: dict, status: str, profile) -> dict:
    aid = alert["alert_id"]
    versions = [int(r.get("version") or 0) for r in run.get("reviews") or [] if r.get("alert_id") == aid]
    d = {
        "alert_id": aid,
        "run_id": (run.get("identity") or {}).get("run_id") or run["row"]["run_id"],
        "version": (max(versions) if versions else 0) + 1,
        "status": status,
    }
    for f in COMMON + REQUIRED.get(status, ()):
        v = st.session_state.get(_k(aid, f))
        if isinstance(v, date):
            v = v.isoformat()
        if isinstance(v, str):
            v = v.strip()
        d[f] = v or None
    return d


def missing_fields(decision: dict) -> list[str]:
    return [f for f in COMMON + REQUIRED.get(decision["status"], ()) if not decision.get(f)]


def run_profile(run: dict):
    """The profile saved with the run (config_snapshot); the default profile if not available."""
    if R is not None and not run.get("sample"):
        try:
            return R.run_profile(run["run_dir"])
        except Exception:  # noqa: BLE001
            state.get_logger().exception("run_profile failed for %s", run.get("run_dir"))
    return state.settings()[0]


def attempt_save(alert: dict, run: dict, profile) -> None:
    """Button callback: validate with aegis.pipeline.review.validate_decision, then record (append-only)."""
    aid = alert["alert_id"]
    res: dict = {"missing": [], "errors": [], "saved": None, "note": ""}
    try:
        status = st.session_state.get(_k(aid, "status"))
        decision = build_decision(alert, run, status, profile)
        res["missing"] = missing_fields(decision)
        if R is None:
            res["errors"] = [f"{LABELS[f]} is required." for f in res["missing"]]
            if not res["errors"]:
                res["note"] = "The decision is complete. " + actions.NOT_READY
        else:
            res["errors"] = [str(m) for m in R.validate_decision(decision, profile)]
            if not res["errors"] and res["missing"]:
                res["errors"] = [f"{LABELS[f]} is required." for f in res["missing"]]
            if not res["errors"]:
                if run.get("sample"):
                    res["note"] = ("This is sample data: the decision is complete but is not saved. "
                                   "Open a real run to record decisions.")
                else:
                    try:
                        rec = R.record_decision(run["run_dir"], decision, profile)
                        res["saved"] = getattr(rec, "version", decision["version"])
                        res["saved_at"] = getattr(rec, "decided_at", "")
                        state.set_reviewer_id(decision.get("reviewer_id") or "")
                        state.refresh()
                    except R.ReviewValidationError as exc:
                        res["errors"] = [str(e) for e in exc.errors]
    except Exception as exc:  # noqa: BLE001
        state.get_logger().exception("review save failed: %s", exc)
        res["errors"] = ["The decision could not be saved. The technical details were written to app/logs/ui.log."]
    st.session_state[f"rv_result_{aid}"] = res


def field_error(aid: str, field: str) -> None:
    res = st.session_state.get(f"rv_result_{aid}") or {}
    if field in (res.get("missing") or []):
        C.html_block('<div class="aegis-fielderr">Required – please fill in.</div>')


def required_guide(statuses: list[str]) -> None:
    """What each decision needs, visible before saving (FR-REV-02)."""
    common = " + ".join(LABELS[f] for f in COMMON)
    rows = "".join(
        f"<tr><td>{C.status_chip(s)}</td><td>{html.escape(common)}"
        + "".join(f" + <b>{html.escape(LABELS[f])}</b>" for f in REQUIRED.get(s, ())) + "</td></tr>"
        for s in statuses)
    C.html_block(f'<div class="aegis-howto"><b>What each decision needs</b><table>{rows}</table></div>')


def decision_form(alert: dict, run: dict, profile, enabled: bool) -> None:
    aid = alert["alert_id"]
    statuses = [s for s in profile.review.statuses if s != "New"]
    labels = list(profile.review.feedback_labels)
    required_guide(statuses)
    if _k(aid, "reviewer_id") not in st.session_state:
        st.session_state[_k(aid, "reviewer_id")] = state.get_reviewer_id()
    st.radio("Decision", statuses, key=_k(aid, "status"), horizontal=True, disabled=not enabled,
             on_change=lambda: st.session_state.pop(f"rv_result_{aid}", None),
             help="New is set automatically. Choose one of the four decisions; the fields below change with your choice.")
    status = st.session_state.get(_k(aid, "status")) or statuses[0]
    c1, c2 = st.columns([1, 2])
    with c1:
        st.text_input(LABELS["reviewer_id"] + " *", key=_k(aid, "reviewer_id"), disabled=not enabled,
                      placeholder="e.g. reviewer.1")
        field_error(aid, "reviewer_id")
    with c2:
        st.caption("Date and time of the decision")
        st.markdown(f"Recorded automatically when you save ({profile.review.timezone} time).")
    st.text_area(LABELS["reason"] + " *", key=_k(aid, "reason"), disabled=not enabled, help=HELP["reason"], height=80)
    field_error(aid, "reason")
    if status == "Confirmed anomaly":
        st.text_area(LABELS["proposed_action"] + " *", key=_k(aid, "proposed_action"), disabled=not enabled,
                     help=HELP["proposed_action"], height=70)
        field_error(aid, "proposed_action")
    elif status == "Expected movement":
        st.text_area(LABELS["why_valid"] + " *", key=_k(aid, "why_valid"), disabled=not enabled, help=HELP["why_valid"], height=70)
        field_error(aid, "why_valid")
    elif status == "False positive":
        st.selectbox(LABELS["feedback_label"] + " *", labels, index=None, key=_k(aid, "feedback_label"), disabled=not enabled,
                     format_func=lambda x: FEEDBACK_TEXT.get(x, x), placeholder="Choose a label", help=HELP["feedback_label"])
        field_error(aid, "feedback_label")
    elif status == "Deferred":
        d1, d2, d3 = st.columns(3)
        with d1:
            st.text_input(LABELS["information_needed"] + " *", key=_k(aid, "information_needed"), disabled=not enabled,
                          help=HELP["information_needed"])
            field_error(aid, "information_needed")
        with d2:
            st.text_input(LABELS["follow_up_owner"] + " *", key=_k(aid, "follow_up_owner"), disabled=not enabled,
                          help=HELP["follow_up_owner"])
            field_error(aid, "follow_up_owner")
        with d3:
            st.date_input(LABELS["target_review_date"] + " *", value=None, key=_k(aid, "target_review_date"),
                          disabled=not enabled, min_value=date.today(), help=HELP["target_review_date"], format="YYYY-MM-DD")
            field_error(aid, "target_review_date")
    st.caption("Fields marked * are required for this decision. An incomplete decision is refused and the alert stays unresolved.")
    st.button("Save decision", type="primary", icon=":material/save:", disabled=not enabled, key=f"rv_save_{aid}",
              on_click=attempt_save, args=(alert, run, profile))
    res = st.session_state.get(f"rv_result_{aid}")
    if res:
        if res.get("errors"):
            st.error("The decision was not saved:\n\n" + "\n".join(f"- {e}" for e in res["errors"]))
        elif res.get("saved"):
            st.success(f"Decision saved (version {res['saved']}, {C.fmt_time(res.get('saved_at'))}). "
                       "Earlier versions are kept.")
            st.button("Next alert to decide", icon=":material/skip_next:", key=f"rv_next_{aid}", on_click=_next_alert,
                      args=(aid,))
        elif res.get("note"):
            st.info(res["note"])


def _next_alert(aid: str) -> None:
    """Button callback: move the picker to the next unresolved alert (computed on the next page run)."""
    st.session_state["rv_goto_next"] = aid


def history(alert: dict, run: dict) -> None:
    rows = [r for r in run.get("reviews") or [] if r.get("alert_id") == alert["alert_id"]]
    st.markdown("**Decision history of this alert**")
    if not rows:
        st.caption("No decision yet: the alert is New.")
        return
    df = pd.DataFrame(rows).sort_values("version", ascending=False)
    cols = [c for c in ["version", "status", "reviewer_id", "decided_at", "reason", "proposed_action", "why_valid",
                        "feedback_label", "information_needed", "follow_up_owner", "target_review_date"] if c in df.columns]
    df = df[cols].dropna(axis=1, how="all").rename(columns={"version": "Version", "status": "Status", "reviewer_id": "Reviewer",
                                                            "decided_at": "Decided at", "reason": "Reason"})
    st.dataframe(C.style_chips(df, severity_col=None, status_col="Status"), hide_index=True, width="stretch")
    st.caption("The latest version is the current status. Decisions are never overwritten.")


def overdue(run: dict, profile) -> None:
    """RV-02 reminder: Deferred alerts past their target date (escalated after the profile's number of days)."""
    if R is None or run.get("sample"):
        return
    try:
        items = R.review_reminders(run["run_dir"], profile)
    except Exception:  # noqa: BLE001
        state.get_logger().exception("review_reminders failed")
        return
    for it in items:
        msg = (f"Deferred alert **{it.get('alert_id')}** was due on {it.get('target_review_date')} "
               f"({it.get('days_overdue')} day(s) overdue, follow-up owner: {it.get('follow_up_owner') or '–'}).")
        if it.get("escalate"):
            st.error(msg + " Escalate to the control owner.")
        else:
            st.warning(msg + " Please decide it.")


def close_review(run: dict, profile, enabled: bool) -> None:
    st.markdown("**Close the review**")
    st.caption("Creates a new evidence version that includes the decisions. Earlier versions are kept (v1 is never changed).")
    c1, c2 = st.columns([1, 1])
    with c1:
        clicked = st.button("Close review & regenerate evidence", icon=":material/inventory_2:", type="primary",
                            disabled=not enabled or bool(run.get("sample")) or R is None, key="close_review")
    with c2:
        if R is not None and not run.get("sample"):
            try:
                csv_text = R.feedback_csv_text(run["run_dir"])
                st.download_button("Download feedback (CSV)", csv_text.encode("utf-8"), file_name=f"{run['row']['run_id']}_feedback.csv",
                                   mime="text/csv", icon=":material/download:",
                                   help="Alert, method, status and feedback label of the latest decisions, to tune thresholds.")
            except Exception:  # noqa: BLE001
                state.get_logger().exception("feedback_csv_text failed")
    if clicked:
        try:
            with st.spinner("Building the new evidence version..."):
                r = actions.as_dict(R.close_review(run["run_dir"], profile))
            state.refresh()
            st.success(f"Evidence version v{r.get('version')} created: completion {C.fmt_pct(r.get('completion_pct'))}, "
                       f"status {r.get('status')}. The decisions are now part of the evidence pack.")
        except RuntimeError as exc:
            state.get_logger().exception("close_review: %s", exc)
            st.info(f"The evidence cannot be regenerated yet: {exc}")
        except Exception as exc:  # noqa: BLE001
            C.friendly_error("The evidence pack could not be regenerated.", exc)
    if run.get("sample"):
        st.caption("Not available on sample data.")
    C.next_step("check the evidence pack: completion, integrity of the files and replay.", "pages/3_Evidence.py",
                "Go to the Evidence page")


def body() -> None:
    run = C.page_setup("Review", "Record your decision on an alert – confirmed, expected movement, false positive or "
                                 "deferred – with the reason, so the decision is part of the evidence.", alert_page=True)
    try:
        profile = run_profile(run)
    except Exception as exc:  # noqa: BLE001
        C.friendly_error("The profile settings could not be read, so the review form cannot be shown.", exc)
        return
    alerts = state.alerts_of(run)
    if not alerts:
        C.empty_state("This run has no alert to review.", "pages/1_Alerts.py", "Back to alerts")
        return
    enabled = C.can_decide()
    if not enabled:
        st.warning(f"Only a **{DECISION_ROLE}** can record decisions. You can read everything; change your role in the "
                   "sidebar to decide.")
    if run.get("sample"):
        st.info("Sample data: you can try the form, but decisions are not saved.")
    overdue(run, profile)

    unresolved = {"New", "Deferred"}
    ordered = sorted(alerts, key=lambda a: ((a.get("review_status") or "New") not in unresolved, a.get("rank") or 10**6, a["alert_id"]))
    ids = [a["alert_id"] for a in ordered]
    by_id = {a["alert_id"]: a for a in ordered}
    wanted = st.session_state.pop("review_alert_id", None)
    after = st.session_state.pop("rv_goto_next", None)
    if after and wanted is None:  # "Next alert to decide": first unresolved alert other than the one just decided
        wanted = next((i for i in ids if i != after and (by_id[i].get("review_status") or "New") in unresolved), None)
    if wanted in ids:
        st.session_state["rv_pick"] = wanted
    if st.session_state.get("rv_pick") not in ids:
        st.session_state["rv_pick"] = ids[0]
    n_open = sum(1 for a in alerts if (a.get("review_status") or "New") in unresolved)
    st.markdown(f"**{n_open} of {len(alerts)} alert(s) still to decide** (New or Deferred).")
    st.selectbox(
        "Alert to review (still to decide first, then by rank)", ids, key="rv_pick",
        format_func=lambda i: (f"Rank {by_id[i].get('rank')} · {by_id[i].get('severity')} · {by_id[i].get('series_id')} "
                               f"{by_id[i].get('period')} · {reason_label(by_id[i].get('reason_code'))} "
                               f"({by_id[i].get('method')}) · {by_id[i].get('review_status') or 'New'}"),
        help="Alerts that are New or Deferred come first. The alert ID is shown under the alert.",
    )
    alert = by_id[st.session_state["rv_pick"]]

    left, right = st.columns([1.1, 1])
    with left:
        st.subheader("The alert")
        C.html_block(AV.chips_line(alert))
        st.caption(f"Alert ID `{alert['alert_id']}`")
        AV.summary_box(alert)
        if alert.get("triggering_factors"):
            st.markdown("\n".join(f"- {f}" for f in alert["triggering_factors"]))
        with st.expander("Show the full detail and chart"):
            AV.alert_detail(alert, run, key=f"rv-{alert['alert_id']}")
    with right:
        st.subheader("Your decision")
        with st.container(border=True):
            decision_form(alert, run, profile, enabled)
    st.divider()
    history(alert, run)
    st.divider()
    close_review(run, profile, enabled)


C.guard(body)
