"""AEGIS – Evidence (FR-UI-06, FR-EVD-02..10): completion, blockers, missing items, manifest, integrity check,
replay and downloads."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import ui  # noqa: F401
from ui import actions, charts, components as C, state
from ui.theme import GLOSSARY, GREEN, RED


def blockers_view(comp: dict) -> None:
    """EV-02 blockers: every check with its result; missing blockers in red."""
    st.markdown("**Blockers** " + C.outline_chip("?", GLOSSARY["blocker"]), unsafe_allow_html=True)
    checks = comp.get("blocker_checks")
    missing = comp.get("blockers") or []
    if checks:
        for b in checks:
            ok = bool(b.get("ok"))
            colour = GREEN if ok else RED
            detail = f" – {b.get('detail')}" if b.get("detail") and not ok else ""
            C.html_block(f'<div style="color:{colour}">{"✓" if ok else "✗ MISSING:"} {b.get("label") or b.get("id")}{detail}</div>')
    for b in missing:
        if checks and isinstance(b, dict) and any(c.get("id") == b.get("id") for c in checks):
            continue  # already shown in red above
        label = b.get("label") or b.get("id") if isinstance(b, dict) else str(b)
        C.html_block(f'<div style="color:{RED}"><b>✗ MISSING BLOCKER:</b> {label}</div>')
    if not checks and not missing:
        st.caption("No blocker information saved.")


def missing_view(comp: dict) -> None:
    missing = comp.get("missing") or []
    st.markdown(f"**Missing items** ({comp.get('missing_count', len(missing))})")
    if not missing:
        st.markdown(":green[Nothing missing.]")
        return
    rows = []
    for m in missing:
        if isinstance(m, dict):
            rows.append({"Item": m.get("label") or m.get("item_id"), "Where": f"{m.get('section', '')} / {m.get('record', '')}",
                         "Required": "yes" if m.get("required", True) else "no", "Detail": m.get("detail") or ""})
        else:
            rows.append({"Item": str(m), "Where": "", "Required": "yes", "Detail": ""})
    df = pd.DataFrame(rows)
    st.dataframe(df.style.map(lambda v: f"color:{RED};font-weight:600" if v == "yes" else "", subset=["Required"]),
                 hide_index=True, width="stretch", height=min(320, 38 + 35 * len(df)))


def sections_table(comp: dict) -> pd.DataFrame:
    rows = []
    for key, sec in (comp.get("sections") or {}).items():
        if isinstance(sec, dict):
            rows.append({"Component (brief App. B)": sec.get("appendix_b") or key.replace("_", " ").capitalize(),
                         "Complete": sec.get("numerator"), "Applicable": sec.get("denominator"),
                         "Completion %": sec.get("pct"), "Not applicable": sec.get("excluded"), "Missing": sec.get("missing")})
    return pd.DataFrame(rows)


def controls_row(comp: dict) -> None:
    """Evidence controls EV-01..EV-04 as four chips (PASS green, FAIL red, NOT_RUN grey)."""
    ctl = comp.get("controls") or {}
    if not ctl:
        return
    colours = {"PASS": GREEN, "FAIL": RED}
    names = {"EV-01": "completeness", "EV-02": "blockers", "EV-03": "integrity", "EV-04": "replay"}
    chips = []
    for cid in ("EV-01", "EV-02", "EV-03", "EV-04"):
        v = ctl.get(cid)
        res = (v.get("result") if isinstance(v, dict) else v) or "NOT_RUN"
        detail = v.get("detail", "") if isinstance(v, dict) else ""
        label = "not run yet" if res == "NOT_RUN" else res
        chips.append(C.chip(f"{cid} {names[cid]}: {label}", colours.get(str(res), "#757575"), str(detail or "")))
    C.html_block("<b>Evidence controls</b> &nbsp;" + " ".join(chips))
    st.caption("As recorded when this evidence version was built. Integrity checks and replays done afterwards are "
               "shown under **Check the evidence** below.")


def manifest_table(manifest: dict | list | None) -> pd.DataFrame:
    files = manifest.get("files") if isinstance(manifest, dict) else manifest
    df = pd.DataFrame(files or [])
    if df.empty:
        return df
    keep = [c for c in ["path", "component", "format", "size_bytes", "sha256", "created_at", "status"] if c in df.columns]
    return df[keep].rename(columns={"path": "File", "component": "Component", "format": "Format", "size_bytes": "Size (bytes)",
                                    "sha256": "SHA-256 fingerprint", "created_at": "Created at", "status": "Status"})


def zip_folder(folder: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(folder.parent).as_posix())
    return buf.getvalue()


def show_verify(res: dict) -> None:
    """Result of aegis.evidence.verify.verify (EV-03)."""
    intact = res.get("intact", res.get("ok") is True)
    changed = res.get("changed") or []
    missing = res.get("missing") or []
    checked = res.get("checked")
    version = res.get("version")
    if res.get("message") and not checked:
        st.warning(res["message"])
        return
    if intact:
        st.success(f"Integrity confirmed: all {checked} files listed in the manifest of evidence v{version} match their "
                   "fingerprints. Nothing was changed after the run.")
    else:
        st.error("Some files differ from the manifest. Evidence must never be edited: investigate and create a new version.")

    def names(items):
        return [i.get("path", str(i)) if isinstance(i, dict) else str(i) for i in items]

    if changed:
        st.markdown("**Changed files**\n" + "\n".join(f"- {c}" for c in names(changed)))
    if missing:
        st.markdown("**Missing files**\n" + "\n".join(f"- {m}" for m in names(missing)))
    new_files = res.get("new_files") or []
    if new_files:
        st.caption(f"{len(new_files)} file(s) were added after this evidence version (for example a later version or a "
                   "replay). They do not break integrity: " + ", ".join(names(new_files)[:8]) + (" ..." if len(new_files) > 8 else ""))


def show_replay(r: dict) -> None:
    """Replay comparison (EV-04): same alert IDs and score differences within the tolerance."""
    same = r.get("ids_identical")
    diff = r.get("max_score_diff")
    tol = r.get("tolerance")
    passed = r.get("identical")
    if passed is None:
        passed = bool(same) and diff is not None and tol is not None and float(diff) <= float(tol)
    diff_txt = f"{float(diff):.1e}" if diff is not None else "–"
    C.html_block(
        C.chip("Replay identical" if passed else "Replay differs", GREEN if passed else RED,
               "Same alert IDs and every score difference within the tolerance") + "&nbsp; "
        + C.outline_chip(f"Same alert IDs: {'yes' if same else 'no'}", "The replay must produce exactly the same alert IDs.")
        + C.outline_chip(f"Largest score difference: {diff_txt}",
                         f"Must be at most the tolerance set in the profile ({tol})."))
    st.caption(f"Replay run {r.get('replay_run_id', '–')} · {r.get('alerts_original', '–')} alerts originally, "
               f"{r.get('alerts_replay', '–')} in the replay · tolerance {tol}.")
    for key, label in (("only_in_original", "Only in the original run"), ("only_in_replay", "Only in the replay"),
                       ("scores_over_tolerance", "Scores beyond the tolerance")):
        if r.get(key):
            st.markdown(f"**{label}:** " + ", ".join(map(str, r[key])))


def body() -> None:
    run = C.page_setup("Evidence", "Check that the run's evidence pack is complete and unchanged, replay the run, and "
                                   "download the report and files for an audit.")
    versions = sorted(run.get("evidence_versions") or [], key=lambda v: int(v.get("version") or 0))
    try:
        profile, _ = state.settings()
        threshold = float(profile.evidence.completion_threshold_pct)
        tolerance = profile.evidence.replay_score_tolerance
    except Exception as exc:  # noqa: BLE001
        state.get_logger().exception("profile not readable: %s", exc)
        threshold, tolerance = 95.0, None
    if not versions:
        C.empty_state("No evidence pack yet for this run. It is created at the end of every run, even a failed one.")
        return
    labels = {int(v["version"]): v for v in versions}
    vsel = st.radio("Evidence version", list(labels), index=len(labels) - 1, horizontal=True,
                    format_func=lambda k: f"v{k}" + (" (latest)" if k == max(labels) else ""),
                    help="v1 is created by the run; a new version is added each time the review is closed. "
                         "Versions are never overwritten.")
    ev = labels[vsel]
    comp = ev.get("completeness") or {}
    pct = comp.get("pct", comp.get("completion_pct"))
    status = comp.get("status")

    c1, c2, c3, c4 = st.columns([1.05, 1.1, 1.3, 1.1])
    with c1:
        st.markdown("**Completion** " + C.outline_chip("?", GLOSSARY["completion"]), unsafe_allow_html=True)
        st.plotly_chart(charts.completion_gauge(pct, float(comp.get("threshold_pct") or threshold)), width="stretch",
                        config={"displayModeBar": False}, key="gauge")
        st.caption(f"Minimum required: {float(comp.get('threshold_pct') or threshold):g}% (black line).")
    with c2:
        st.markdown("**Status**")
        C.html_block(C.evidence_chip(status))
        st.write("")
        st.markdown(f"{comp.get('numerator', '–')} of {comp.get('denominator', '–')} applicable items present"
                    + (f"; {comp['excluded_count']} not applicable" if comp.get("excluded_count") is not None else "") + ".")
        st.caption(comp.get("status_reason") or "COMPLETE only if nothing required is missing and no blocker is missing, "
                                                "whatever the percentage.")
    with c3:
        blockers_view(comp)
    with c4:
        st.markdown("**Replay (EV-04)** " + C.outline_chip("?", GLOSSARY["replay"]), unsafe_allow_html=True)
        reps = run.get("replays") or []
        if reps:
            r = reps[-1]
            ok = r.get("identical")
            if ok is None:
                ok = bool(r.get("ids_identical")) and float(r.get("max_score_diff") or 0) <= float(r.get("tolerance") or 0)
            C.html_block(C.chip("Replay identical" if ok else "Replay differs", GREEN if ok else RED))
            st.caption(f"Same alert IDs: {'yes' if r.get('ids_identical') else 'no'} · largest score difference "
                       f"{float(r.get('max_score_diff') or 0):.1e} (tolerance {r.get('tolerance')}) · replay run "
                       f"{r.get('replay_run_id', '–')}.")
        else:
            st.caption("Not replayed yet. Use **Replay the run** below.")

    controls_row(comp)
    an08 = state.an08_of(run, vsel)
    if an08:
        st.error(f"**Evidence gap alert {an08.get('alert_id')}** – {an08.get('summary') or 'required evidence is missing.'}")
    missing_view(comp)
    sec = sections_table(comp)
    if not sec.empty:
        with st.expander("Completion by evidence component (brief Appendix B)"):
            st.dataframe(sec, hide_index=True, width="stretch",
                         column_config={"Completion %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%")})
    excl = comp.get("exclusions") or []
    with st.expander(f"Items not applicable ({len(excl)}), each with its reason"):
        if excl:
            st.dataframe(pd.DataFrame([e if isinstance(e, dict) else {"item": e} for e in excl]), hide_index=True, width="stretch")
        else:
            st.caption("None.")


    st.divider()
    st.subheader("Check the evidence")
    a1, a2 = st.columns(2)
    with a1:
        st.markdown("**Verify integrity** " + C.outline_chip("?", GLOSSARY["hash"]), unsafe_allow_html=True)
        st.caption("Recomputes the fingerprint (SHA-256 hash) of every file and compares it with the file index "
                   "(manifest). Control EV-03. Takes a few seconds.")
        if st.button("Verify integrity", icon=":material/verified:", key="verify", disabled=run.get("sample")):
            with st.spinner("Recomputing fingerprints..."):
                out = actions.verify(run["run_dir"], version=vsel)
            if out.ok:
                show_verify(actions.as_dict(out.result))
            elif not out.available:
                st.info(out.message)
            else:
                st.error(out.message)
    with a2:
        st.markdown("**Replay the run** " + C.outline_chip("?", GLOSSARY["replay"]), unsafe_allow_html=True)
        st.caption("Runs the saved input with the saved settings again and compares alert IDs and scores "
                   f"(control EV-04, tolerance {tolerance if tolerance is not None else 'from the profile'}).")
        if st.button("Replay the run", icon=":material/replay:", key="replay", disabled=run.get("sample")):
            with st.spinner("Replaying the run (about a minute)..."):
                out = actions.replay(run["run_dir"])
            if out.ok:
                state.refresh()
                res = actions.as_dict(out.result)
                show_replay(res)
                if res.get("message"):
                    st.caption(res["message"])
            elif not out.available:
                st.info(out.message)
            else:
                st.error(out.message)
        elif run.get("replays"):
            st.markdown("**Last replay**")
            show_replay(run["replays"][-1])
    if run.get("sample"):
        st.caption("Verify and Replay are not available on sample data.")

    st.divider()
    st.subheader("Downloads")
    run_dir = Path(run["run_dir"])
    evdir = state.evidence_dir(run_dir, vsel)
    d1, d3, d4, d6, d5 = st.columns(5)
    rid = run["row"]["run_id"]
    for col, rel, label, mime in (
        (d1, f"evidence_v{vsel}/report.html", "Report (HTML)", "text/html"),
        (d6, f"evidence_v{vsel}/manifest.json", "Manifest (JSON)", "application/json"),
        (d3, f"evidence_v{vsel}/completeness.json", "Completeness (JSON)", "application/json"),
        (d4, "stage4_alerts.json", "Alerts (JSON)", "application/json"),
    ):
        data = state.read_run_bytes(run_dir, rel)
        with col:
            if data is not None:
                st.download_button(label, data, file_name=f"{rid}_{Path(rel).name}", mime=mime, icon=":material/download:",
                                   key=f"dl-{rel}")
            else:
                st.caption(f"{label}: not available")
    report = state.read_run_bytes(run_dir, f"evidence_v{vsel}/report.html")
    if report:
        with st.expander(f"Read the report of evidence v{vsel} here"):
            components.html(report.decode("utf-8", errors="replace"), height=650, scrolling=True)
    with d5:
        if evdir.is_dir():
            st.download_button(f"Whole pack v{vsel} (ZIP)", zip_folder(evdir), file_name=f"{rid}_evidence_v{vsel}.zip",
                               mime="application/zip", icon=":material/folder_zip:", key="dl-zip")

    st.divider()
    st.subheader("File index (manifest)")
    st.caption(GLOSSARY["manifest"] + " " + GLOSSARY["hash"])
    mdf = manifest_table(ev.get("manifest"))
    q = st.text_input("Search a file", placeholder="e.g. stage4 or reviews", key="ev_search")
    if q and not mdf.empty:
        mdf = mdf[mdf["File"].str.contains(q, case=False, na=False)]
    C.df_or_empty(mdf, "The manifest is missing: this is a blocker, the pack cannot be complete.")

    if state.is_test_run(run):
        C.next_step("freeze the alerts of this test run, then compare them with the answer key.", "pages/5_Evaluation.py",
                    "Go to the Evaluation page")
    else:
        C.next_step("follow alerts and thresholds across runs.", "pages/7_Monitoring.py", "Go to the Monitoring page")


C.guard(body)
