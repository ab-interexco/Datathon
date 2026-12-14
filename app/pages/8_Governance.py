"""AEGIS – Governance (FR-UI-10, FR-GOV-01..03): active profile version, profile versions, threshold change
request with non-regression test, change log, roll back, control catalogue. Uses aegis.governance.change."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import ui  # noqa: F401
from ui import actions, components as C, state
from ui.theme import GLOSSARY, GREEN, RED

APPROVER = "Control owner"

try:
    from aegis.governance import change as G
except Exception:  # noqa: BLE001 - not available: page shows the catalogue and a notice
    G = None


def numeric_settings(raw: dict, prefix: str = "") -> list[str]:
    """Paths of the numeric settings of the profile (e.g. detection.robust_z.threshold)."""
    out = []
    for k, v in (raw or {}).items():
        path = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out += numeric_settings(v, path)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            out.append(path)
    return out


def get_path(raw: dict, path: str):
    cur = raw
    for part in path.split("."):
        cur = cur.get(part) if isinstance(cur, dict) else None
    return cur


def nr_text(nr) -> tuple[str, bool]:
    if isinstance(nr, dict):
        res = str(nr.get("result") or "–")
        return res, res.upper() in ("PASS", "PASSED", "OK")
    return str(nr), str(nr).upper() in ("PASS", "PASSED", "OK", "TRUE")


def show_change_result(rec: dict) -> None:
    nr = rec.get("non_regression") or {}
    res, ok = nr_text(nr)
    (st.success if ok else st.error)(
        f"Change {rec.get('change_id', '')} recorded: {rec.get('param')} {rec.get('old_value')} → {rec.get('new_value')}; "
        f"new profile version {rec.get('new_version')} ({rec.get('new_file', '')}). Non-regression test: {res}. "
        + ("The new version is now active." if rec.get("activated") else "The new version is NOT active (the previous one stays in use)."))
    if isinstance(nr, dict):
        if nr.get("message"):
            st.caption(nr["message"])
        if nr.get("problems"):
            st.markdown("**Problems found**\n" + "\n".join(f"- {p}" for p in nr["problems"]))
        added, removed = nr.get("alerts_added"), nr.get("alerts_removed")
        if added is not None or removed is not None:
            st.caption(f"On the reference data: {len(added) if isinstance(added, list) else added or 0} alert(s) added, "
                       f"{len(removed) if isinstance(removed, list) else removed or 0} removed compared with the previous version.")


def body() -> None:
    C.page_setup("Governance", "See which settings version is active, request a threshold change (tested before it is "
                               "used), roll back, and check the change history and the control catalogue.", needs_run=False)
    try:
        profile, catalogue = state.settings()
    except Exception as exc:  # noqa: BLE001
        C.friendly_error("The profile or the control catalogue could not be read.", exc)
        return
    active = {}
    if G is not None:
        try:
            active = G.active_profile()
        except Exception as exc:  # noqa: BLE001
            state.get_logger().exception("active_profile failed: %s", exc)
    meta = profile.profile
    C.kpi_row([
        C.kpi_card("Active profile", f"{meta.id} v{profile.version}", active.get("path") or f"effective {meta.effective_date}",
                   GLOSSARY["profile"]),
        C.kpi_card("Active since", C.fmt_time(active.get("set_at")) if active.get("set_at") else "first version",
                   f"set by {active.get('set_by')}" if active.get("set_by") else "default of the application settings"),
        C.kpi_card("Control catalogue", f"v{catalogue.version}", f"{len(catalogue.controls)} controls", GLOSSARY["control catalogue"]),
        C.kpi_card("Owner", meta.owner_role, "approves threshold changes"),
    ])
    if G is None:
        st.info(actions.NOT_READY)

    st.write("")
    st.subheader("Profile versions")
    if G is not None:
        try:
            vers = pd.DataFrame(G.profile_versions())
            if not vers.empty:
                vers["active"] = vers["active"].map({True: "ACTIVE", False: ""})
                cols = [c for c in ["file", "version", "effective_date", "previous_version", "valid", "active", "sha256"] if c in vers]
                st.dataframe(vers[cols].rename(columns={"file": "File", "version": "Version", "effective_date": "Effective date",
                                                        "previous_version": "Previous version", "valid": "Valid",
                                                        "active": "Active", "sha256": "SHA-256"}),
                             hide_index=True, width="stretch")
        except Exception as exc:  # noqa: BLE001
            C.friendly_error("The list of profile versions could not be read.", exc)
    st.caption("Old versions are kept and never edited; every change creates a new version file.")

    is_owner = state.get_role() == APPROVER
    st.subheader("Request a threshold change")
    if not is_owner:
        st.caption(f"Only the **{APPROVER}** can submit or activate a change (choose the role in the sidebar).")
    raw = profile.raw or profile.model_dump()
    params = [p for p in numeric_settings(raw) if p.split(".")[0] in ("detection", "load", "quality", "evidence", "review", "ranking")]
    param = st.selectbox("Setting to change", params, key="gov_param",
                         format_func=lambda p: p.replace("_", " ").replace(".", " › ") + f"   ({p})",
                         help="Every threshold and window lives in the profile. The technical name is shown in brackets.")
    with st.form("change_form", border=True):
        c1, c2 = st.columns([2, 1])
        c2.markdown(f"Current value: **{get_path(raw, param) if param else '–'}**")
        value = c2.text_input("New value *", placeholder="e.g. 4.0")
        requested_by = c1.text_input("Requested by *", value=state.get_reviewer_id())
        approved_by = c1.text_input("Approved by (control owner)", value=state.get_reviewer_id())
        reason = st.text_area("Reason for the change *", help="Why it is needed, e.g. many false positives labelled "
                                                               "threshold_too_low on this method.")
        activate = st.checkbox("Make the new version active if the non-regression test passes", value=True)
        submitted = st.form_submit_button("Submit the change", type="primary", disabled=not is_owner or G is None)
    if submitted:
        missing = [n for n, v in (("New value", value), ("Requested by", requested_by), ("Reason", reason)) if not str(v).strip()]
        if missing:
            st.error("Please fill in: " + ", ".join(missing) + ".")
        else:
            with st.spinner("Creating the new profile version and running the non-regression test (a few seconds)..."):
                out = actions.request_change(param, value.strip(), requested_by.strip(), reason.strip(),
                                             approved_by=approved_by.strip() or None, activate=activate)
            if out.ok:
                st.cache_resource.clear()
                state.refresh()
                show_change_result(actions.as_dict(out.result))
            else:
                st.error(out.message)

    st.subheader("Change log")
    log = []
    if G is not None:
        try:
            log = G.change_log()
        except Exception as exc:  # noqa: BLE001
            C.friendly_error("The change log could not be read.", exc)
    if log:
        rows = []
        for r in log:
            res, _ok = nr_text(r.get("non_regression"))
            rows.append({"Change": r.get("change_id"), "When": C.fmt_time(r.get("at")), "Requested by": r.get("requested_by"),
                         "Approved by": r.get("approved_by"), "Setting": r.get("param"),
                         "Old → new": f"{r.get('old_value')} → {r.get('new_value')}",
                         "Version": f"{r.get('old_version')} → {r.get('new_version')}", "Why": r.get("reason"),
                         "Non-regression": res, "Activated": "yes" if r.get("activated") else "no"})
        df = pd.DataFrame(rows)
        st.dataframe(df.style.map(lambda v: f"color:{GREEN if str(v).upper() in ('PASS', 'PASSED') else RED};font-weight:600",
                                  subset=["Non-regression"]), hide_index=True, width="stretch")
        res, ok = nr_text(log[-1].get("non_regression"))
        (st.success if ok else st.warning)(f"Non-regression result of the last change: {res}.")
    else:
        st.caption("No change yet: the profile is at its first version.")

    if G is not None:
        with st.expander("Roll back: make another profile version active"):
            try:
                files = [v for v in G.profile_versions() if v.get("valid")]
            except Exception:  # noqa: BLE001
                files = []
            if files:
                pick = st.selectbox("Version", [v["path"] for v in files],
                                    format_func=lambda p: next((f"{v['file']} (v{v['version']}){' – active' if v['active'] else ''}"
                                                                for v in files if v["path"] == p), p))
                why = st.text_input("Reason for the roll back *", key="gov_rb_reason")
                if st.button("Activate this version", disabled=not is_owner, key="gov_rb"):
                    if not why.strip():
                        st.error("A reason is required.")
                    else:
                        out = actions.activate_profile(pick, state.get_reviewer_id() or state.get_role(), why.strip())
                        if out.ok:
                            st.cache_resource.clear()
                            st.success(f"Version {actions.as_dict(out.result).get('version')} is now active.")
                        else:
                            st.error(out.message)

    st.subheader("Control catalogue")
    cat = pd.DataFrame([c.model_dump() for c in catalogue.controls])
    cols = ["id", "name", "objective", "stage", "threshold", "severity_on_fail", "owner", "on_failure", "version"]
    q = st.text_input("Search a control", placeholder="e.g. DT-03 or evidence", key="cat_q")
    view = cat[[c for c in cols if c in cat.columns]]
    if q:
        view = view[view.apply(lambda r: r.astype(str).str.contains(q, case=False).any(), axis=1)]
    st.dataframe(view.rename(columns={"id": "ID", "name": "Name", "objective": "Objective", "stage": "Stage",
                                      "threshold": "Threshold", "severity_on_fail": "Severity", "owner": "Owner",
                                      "on_failure": "On failure", "version": "Version"}),
                 hide_index=True, width="stretch")


C.guard(body)
