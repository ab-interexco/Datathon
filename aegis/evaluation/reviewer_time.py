"""Reviewer-time test backend: sessions, timed decisions, results (median time, agreement).

SRS: FR-UI-08 (format A = bare list: series, period, score; format B = ranked explained alerts; the
same 10-20 alerts; timer per decision; records order of formats, reviewer, status, seconds; results:
median per format, agreement %, unresolved), FR-EVAL-05 (results document: order effect and other
limitations; claim a time saving only if measured), NFR-06 (append-only storage), NFR-01 (limits in
config/reviewer_time_test_v1.0.yaml; seed from the profile).

Storage (project root, folder from the settings file, default ``reviewer_time/``):
    sessions/<session_id>.json     written once when the session is created
    decisions/<session_id>.jsonl   one line per timed decision, append-only
Every session has ``label`` = "real" or "rehearsal" so results are never mistaken for real data.
This module never reads the error register.
"""
from __future__ import annotations

import os
import random
import re
import statistics
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

from aegis import io_utils
from aegis.config import PROJECT_ROOT, ConfigError, load_app_settings, resolve_path
from aegis.evidence.runstate import load_run_state, read_yaml_file

DEFAULT_SETTINGS = "config/reviewer_time_test_v1.0.yaml"
FORMATS = ("A", "B")


class ReviewerTimeError(ValueError):
    """Invalid request for the reviewer-time test (plain message)."""


# --------------------------------------------------------------------------- settings & paths
def load_settings(path: Optional[str | Path] = None) -> dict:
    """Reviewer-time settings (limits, labels, storage folder)."""
    if path is None:
        try:
            path = getattr(load_app_settings(), "reviewer_time_settings", None) or DEFAULT_SETTINGS
        except ConfigError:
            path = DEFAULT_SETTINGS
    p = resolve_path(path)
    data = read_yaml_file(p).get("reviewer_time_test")
    if not isinstance(data, dict):
        raise ConfigError(f"The reviewer-time settings file {p} has no 'reviewer_time_test' section.")
    for key in ("min_alerts", "max_alerts", "default_alerts", "orders", "labels", "storage_dir"):
        if key not in data:
            raise ConfigError(f"The reviewer-time settings file {p} has no '{key}'.")
    data["_source"] = str(p)
    return data


def storage_root(settings: Optional[dict] = None) -> Path:
    s = settings or load_settings()
    return resolve_path(s["storage_dir"])


def _session_path(session_id: str, settings: dict) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", session_id or ""):
        raise ReviewerTimeError(f"'{session_id}' is not a valid session ID.")
    return storage_root(settings) / "sessions" / f"{session_id}.json"


def _decisions_path(session_id: str, settings: dict) -> Path:
    return storage_root(settings) / "decisions" / f"{session_id}.jsonl"


def _run_dir(run_id: str | Path) -> Path:
    p = Path(run_id)
    if p.is_dir():
        return p.resolve()
    from aegis.context import run_dir_for

    return run_dir_for(str(run_id))


def _now(tzname: Optional[str]) -> datetime:
    return datetime.now(ZoneInfo(tzname)) if tzname else datetime.now().astimezone()


# --------------------------------------------------------------------------- selection
def select_alerts(run_dir: Path, n: int, seed: int, one_per_group: bool = True) -> list[str]:
    """Seeded selection of n alerts of a run (one per alert group by default), returned in rank order."""
    st = load_run_state(run_dir)
    alerts = [a for a in st.alerts if a.get("alert_id")]
    if one_per_group:
        seen, pool = set(), []
        for a in sorted(alerts, key=lambda x: (x.get("rank") or 10**9, str(x.get("alert_id")))):
            g = a.get("group_id") or a["alert_id"]
            if g not in seen:
                seen.add(g)
                pool.append(a)
    else:
        pool = alerts
    if len(pool) < n:
        raise ReviewerTimeError(f"The run has only {len(pool)} alert(s) to choose from; {n} requested.")
    rng = random.Random(seed)
    chosen = rng.sample(sorted(pool, key=lambda a: str(a["alert_id"])), n)
    chosen.sort(key=lambda a: (a.get("rank") or 10**9, str(a["alert_id"])))
    return [str(a["alert_id"]) for a in chosen]


# --------------------------------------------------------------------------- sessions
def create_session(
    run_id: str | Path,
    reviewer_id: str,
    format_order: str = "AB",
    *,
    alert_ids: Optional[list[str]] = None,
    n_alerts: Optional[int] = None,
    label: str = "rehearsal",
    settings_path: Optional[str | Path] = None,
    session_id: Optional[str] = None,
) -> dict:
    """Create a session: same 10-20 alerts shown in format A then B (order AB) or B then A (BA).
    Without ``alert_ids`` the alerts are chosen with the profile's random seed (reproducible)."""
    s = load_settings(settings_path)
    reviewer_id = (reviewer_id or "").strip()
    if not reviewer_id:
        raise ReviewerTimeError("A reviewer ID is required.")
    order = (format_order or "").upper().replace("->", "").replace("→", "").replace(" ", "")
    if order not in s["orders"]:
        raise ReviewerTimeError(f"Format order must be one of {', '.join(s['orders'])}.")
    if label not in s["labels"]:
        raise ReviewerTimeError(f"Label must be one of {', '.join(s['labels'])}.")
    run_dir = _run_dir(run_id)
    st = load_run_state(run_dir)
    prof = st.profile
    tzname = prof.review.timezone if prof is not None else None
    lo, hi = int(s["min_alerts"]), int(s["max_alerts"])
    known = {str(a.get("alert_id")) for a in st.alerts}
    if alert_ids:
        ids = list(dict.fromkeys(str(a) for a in alert_ids))
        unknown = [a for a in ids if a not in known]
        if unknown:
            raise ReviewerTimeError(f"Alert(s) not in run {st.run_id}: {', '.join(unknown[:5])}")
        selection = {"method": "manual", "seed": None}
    else:
        if prof is None:
            raise ReviewerTimeError("The run has no readable profile: cannot read the random seed.")
        n = int(n_alerts or s["default_alerts"])
        ids = select_alerts(run_dir, n, int(prof.random_seed), bool(s.get("one_alert_per_group", True)))
        selection = {"method": "auto (seeded, one alert per group)", "seed": int(prof.random_seed)}
    if not lo <= len(ids) <= hi:
        raise ReviewerTimeError(f"Choose between {lo} and {hi} alerts ({len(ids)} given).")
    now = _now(tzname)
    safe = re.sub(r"[^A-Za-z0-9]", "", reviewer_id)[:16] or "reviewer"
    if session_id:
        if _session_path(session_id, s).exists():
            raise ReviewerTimeError(f"A session with ID {session_id} already exists.")
    else:
        session_id = f"RT-{now:%Y%m%d-%H%M%S}-{safe}-{os.urandom(2).hex()}"
    session = {
        "session_id": session_id,
        "run_id": st.run_id,
        "dataset": st.dataset,
        "reviewer_id": reviewer_id,
        "format_order": order,
        "label": label,
        "alert_ids": ids,
        "n_alerts": len(ids),
        "selection": selection,
        "created_at": now.isoformat(timespec="seconds"),
        "timezone": tzname,
        "settings_version": str(s.get("version")),
        "formats": s.get("formats", {}),
    }
    io_utils.write_json_new(_session_path(session_id, s), session)
    return session


def load_session(session_id: str, settings_path: Optional[str | Path] = None) -> dict:
    s = load_settings(settings_path)
    p = _session_path(session_id, s)
    if not p.is_file():
        raise ReviewerTimeError(f"No reviewer-time session with ID {session_id}.")
    return io_utils.read_json(p)


def list_sessions(run_id: Optional[str] = None, settings_path: Optional[str | Path] = None) -> list[dict]:
    """All sessions (oldest first) with their progress."""
    s = load_settings(settings_path)
    folder = storage_root(s) / "sessions"
    out = []
    for p in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            sess = io_utils.read_json(p)
        except (OSError, ValueError):
            continue
        if run_id and sess.get("run_id") != run_id:
            continue
        dec = latest_decisions(sess["session_id"], settings_path)
        done = {f: sum(1 for (fmt, _a) in dec if fmt == f) for f in FORMATS}
        out.append({**{k: sess.get(k) for k in ("session_id", "run_id", "reviewer_id", "format_order",
                                                "label", "n_alerts", "created_at")},
                    "decided_A": done["A"], "decided_B": done["B"],
                    "complete": done["A"] == sess["n_alerts"] and done["B"] == sess["n_alerts"]})
    return out


def session_alerts(session_id: str, fmt: str, settings_path: Optional[str | Path] = None) -> list[dict]:
    """Alerts to show for one format: A = series, period, score only; B = full explained alerts in rank
    order (FR-UI-08)."""
    fmt = fmt.upper()
    if fmt not in FORMATS:
        raise ReviewerTimeError("Format must be A or B.")
    sess = load_session(session_id, settings_path)
    st = load_run_state(_run_dir(sess["run_id"]))
    by_id = {str(a.get("alert_id")): a for a in st.alerts}
    alerts = [by_id[a] for a in sess["alert_ids"] if a in by_id]
    if fmt == "A":
        rows = [{"alert_id": a["alert_id"], "series_id": a.get("series_id"), "period": a.get("period"),
                 "score": a.get("score")} for a in alerts]
        return sorted(rows, key=lambda r: (str(r["series_id"]), str(r["period"])))
    return sorted(alerts, key=lambda a: (a.get("rank") or 10**9, str(a.get("alert_id"))))


# --------------------------------------------------------------------------- decisions
def record_decision(
    session_id: str,
    fmt: str,
    alert_id: str,
    status: str,
    seconds: float,
    *,
    started_at: Optional[str] = None,
    ended_at: Optional[str] = None,
    settings_path: Optional[str | Path] = None,
) -> dict:
    """Append one timed decision {session_id, reviewer_id, format, alert_id, status, seconds,
    started_at, ended_at, version}. A repeated decision on the same alert and format gets version n+1;
    the latest version counts."""
    s = load_settings(settings_path)
    sess = load_session(session_id, settings_path)
    fmt = (fmt or "").upper()
    if fmt not in FORMATS:
        raise ReviewerTimeError("Format must be A or B.")
    if alert_id not in sess["alert_ids"]:
        raise ReviewerTimeError(f"Alert {alert_id} is not part of session {session_id}.")
    st = load_run_state(_run_dir(sess["run_id"]))
    allowed = [x for x in (st.profile.review.statuses if st.profile else []) if x != "New"]
    if status not in allowed:
        raise ReviewerTimeError(f"Status must be one of: {', '.join(allowed)}.")
    try:
        secs = float(seconds)
    except (TypeError, ValueError) as exc:
        raise ReviewerTimeError("Seconds must be a number.") from exc
    if not 0 <= secs <= float(s.get("max_seconds_per_decision", 3600)):
        raise ReviewerTimeError(f"Seconds must be between 0 and {s.get('max_seconds_per_decision', 3600)}.")
    now = _now(sess.get("timezone"))
    end = ended_at or now.isoformat(timespec="seconds")
    start = started_at or (now - timedelta(seconds=secs)).isoformat(timespec="seconds")
    prev = [d for d in decisions(session_id, settings_path)
            if d.get("format") == fmt and d.get("alert_id") == alert_id]
    rec = {
        "session_id": session_id,
        "run_id": sess["run_id"],
        "reviewer_id": sess["reviewer_id"],
        "label": sess["label"],
        "format_order": sess["format_order"],
        "format": fmt,
        "position": "first" if sess["format_order"][0] == fmt else "second",
        "alert_id": alert_id,
        "status": status,
        "seconds": round(secs, 3),
        "started_at": start,
        "ended_at": end,
        "version": len(prev) + 1,
    }
    io_utils.append_jsonl(_decisions_path(session_id, s), rec)
    return rec


def decisions(session_id: str, settings_path: Optional[str | Path] = None) -> list[dict]:
    s = load_settings(settings_path)
    return io_utils.read_jsonl(_decisions_path(session_id, s))


def latest_decisions(session_id: str, settings_path: Optional[str | Path] = None) -> dict[tuple, dict]:
    """{(format, alert_id): latest decision}."""
    out: dict[tuple, dict] = {}
    for d in decisions(session_id, settings_path):
        key = (d.get("format"), d.get("alert_id"))
        if key not in out or int(d.get("version", 0)) >= int(out[key].get("version", 0)):
            out[key] = d
    return out


# --------------------------------------------------------------------------- results
def _median(xs: list[float]) -> Optional[float]:
    return round(statistics.median(xs), 2) if xs else None


def _sessions_for(session: Optional[str], settings_path) -> list[dict]:
    s = load_settings(settings_path)
    if session is None:
        folder = storage_root(s) / "sessions"
        return [io_utils.read_json(p) for p in sorted(folder.glob("*.json"))] if folder.is_dir() else []
    p = Path(session)
    if p.is_file() and p.suffix == ".json":
        return [io_utils.read_json(p)]
    if p.is_dir():
        return [io_utils.read_json(x) for x in sorted(p.glob("*.json"))]
    return [load_session(str(session), settings_path)]


def summarize(session: Optional[str] = None, *, label: Optional[str] = None,
              settings_path: Optional[str | Path] = None) -> dict:
    """Results of one session (ID or file) or of all sessions (None): median seconds per format,
    agreement % between formats (same alert, same status), unresolved count, order effect (FR-EVAL-05).
    ``label`` filters on "real" / "rehearsal"."""
    sessions = [x for x in _sessions_for(session, settings_path) if not label or x.get("label") == label]
    secs = {f: [] for f in FORMATS}
    first_secs = {f: [] for f in FORMATS}
    by_order: dict[str, dict[str, list]] = {}
    pairs = same = 0
    unresolved_missing = unresolved_deferred = 0
    n_dec = 0
    per_session = []
    disagreements = []
    for sess in sessions:
        dec = latest_decisions(sess["session_id"], settings_path)
        n_dec += len(dec)
        order = sess.get("format_order", "AB")
        for (fmt, aid), d in dec.items():
            if fmt not in secs:
                continue
            secs[fmt].append(float(d["seconds"]))
            by_order.setdefault(order, {f: [] for f in FORMATS})[fmt].append(float(d["seconds"]))
            if order[0] == fmt:
                first_secs[fmt].append(float(d["seconds"]))
            if d.get("status") == "Deferred":
                unresolved_deferred += 1
        s_pairs = s_same = 0
        for aid in sess["alert_ids"]:
            a, b = dec.get(("A", aid)), dec.get(("B", aid))
            unresolved_missing += (a is None) + (b is None)
            if a and b:
                s_pairs += 1
                if a.get("status") == b.get("status"):
                    s_same += 1
                else:
                    disagreements.append({"session_id": sess["session_id"], "alert_id": aid,
                                          "status_A": a.get("status"), "status_B": b.get("status")})
        pairs += s_pairs
        same += s_same
        per_session.append({
            "session_id": sess["session_id"], "reviewer_id": sess.get("reviewer_id"),
            "label": sess.get("label"), "format_order": order, "n_alerts": sess.get("n_alerts"),
            "decisions": len(dec),
            "median_A": _median([float(d["seconds"]) for (f, _), d in dec.items() if f == "A"]),
            "median_B": _median([float(d["seconds"]) for (f, _), d in dec.items() if f == "B"]),
            "agreement_pct": round(100.0 * s_same / s_pairs, 1) if s_pairs else None,
        })
    med = {f: _median(secs[f]) for f in FORMATS}
    labels = sorted({x.get("label") for x in sessions})
    overall_label = labels[0] if len(labels) == 1 else ("mixed" if labels else "none")
    saving = None
    if med["A"] and med["B"] is not None:
        saving = round(100.0 * (med["A"] - med["B"]) / med["A"], 1)
    return {
        "label": overall_label,
        "label_note": ("Real reviewers." if overall_label == "real" else
                       "REHEARSAL data – not a measurement with real reviewers." if overall_label == "rehearsal"
                       else "Mixed real and rehearsal sessions – report them separately." if overall_label == "mixed"
                       else "No session yet."),
        "sessions": len(sessions),
        "reviewers": len({x.get("reviewer_id") for x in sessions}),
        "decisions": n_dec,
        "per_format": {f: {"n": len(secs[f]), "median_seconds": med[f],
                           "mean_seconds": round(statistics.fmean(secs[f]), 2) if secs[f] else None}
                       for f in FORMATS},
        "median_seconds_A": med["A"],
        "median_seconds_B": med["B"],
        "time_difference_pct": saving,
        "time_saving_note": ("Measured: format B median is "
                             f"{abs(saving):.1f}% {'lower' if saving >= 0 else 'higher'} than format A "
                             f"over {len(secs['A'])} + {len(secs['B'])} decisions ({overall_label})."
                             if saving is not None else "Not measured yet: no time saving can be claimed."),
        "agreement_pct": round(100.0 * same / pairs, 1) if pairs else None,
        "pairs_compared": pairs,
        "disagreements": disagreements,
        "unresolved": unresolved_missing + unresolved_deferred,
        "unresolved_no_decision": unresolved_missing,
        "unresolved_deferred": unresolved_deferred,
        "order_effect": {
            "median_when_seen_first": {f: _median(first_secs[f]) for f in FORMATS},
            "by_order": {o: {f: _median(v[f]) for f in FORMATS} for o, v in sorted(by_order.items())},
            "note": ("The format seen second may be faster because the reviewer already knows the alerts "
                     "(learning effect). Compare each format when it was seen first, and balance AB and BA "
                     "orders across reviewers."),
        },
        "per_session": per_session,
    }


def _precheck_session(session: dict, order: str, decs: list, settings_path) -> None:
    """Validate a whole session (settings, run, alerts, every decision) before anything is written."""
    s = load_settings(settings_path)
    if not str(session.get("reviewer_id") or "").strip():
        raise ReviewerTimeError("A reviewer ID is required.")
    norm = order.upper().replace("->", "").replace("→", "").replace(" ", "")
    if norm not in s["orders"]:
        raise ReviewerTimeError(f"Format order must be one of {', '.join(s['orders'])}.")
    if session.get("label", "rehearsal") not in s["labels"]:
        raise ReviewerTimeError(f"Label must be one of {', '.join(s['labels'])}.")
    ids = list(dict.fromkeys(str(a) for a in (session.get("alert_ids") or [])))
    lo, hi = int(s["min_alerts"]), int(s["max_alerts"])
    if not lo <= len(ids) <= hi:
        raise ReviewerTimeError(f"Choose between {lo} and {hi} alerts ({len(ids)} given).")
    sid = session.get("session_id")
    if sid and _session_path(str(sid), s).exists():
        raise ReviewerTimeError(f"A session with ID {sid} already exists.")
    try:
        st = load_run_state(_run_dir(session.get("run_id")))
    except FileNotFoundError as exc:
        raise ReviewerTimeError(str(exc)) from exc
    known = {str(a.get("alert_id")) for a in st.alerts}
    unknown = [a for a in ids if a not in known]
    if unknown:
        raise ReviewerTimeError(f"Alert(s) not in run {st.run_id}: {', '.join(unknown[:5])}")
    allowed = [x for x in (st.profile.review.statuses if st.profile else []) if x != "New"]
    max_s = float(s.get("max_seconds_per_decision", 3600))
    for d in decs:
        if not isinstance(d, dict):
            raise ReviewerTimeError("Each decision must be a dictionary.")
        if str(d.get("format", "")).upper() not in FORMATS:
            raise ReviewerTimeError("Each decision needs a format A or B.")
        if str(d.get("alert_id")) not in ids:
            raise ReviewerTimeError(f"Decision on alert {d.get('alert_id')} which is not in the session.")
        if d.get("status") not in allowed:
            raise ReviewerTimeError(f"Status must be one of: {', '.join(allowed)} "
                                    f"(alert {d.get('alert_id')}, format {d.get('format')}).")
        try:
            secs = float(d.get("seconds"))
        except (TypeError, ValueError) as exc:
            raise ReviewerTimeError(f"Seconds must be a number (alert {d.get('alert_id')}).") from exc
        if not 0 <= secs <= max_s:
            raise ReviewerTimeError(f"Seconds must be between 0 and {max_s:g} (alert {d.get('alert_id')}).")


def record_session(session: dict, *, settings_path: Optional[str | Path] = None) -> dict:
    """UI entry point: store a whole session at once (FR-UI-08).

    ``session`` = {session_id (optional), reviewer_id, order "A->B"|"B->A" (or "AB"/"BA"),
    label "real"|"rehearsal", run_id, alert_ids [10-20], decisions [{format, alert_id, status,
    seconds, started_at, ended_at}]}. Creates the session (written once) and appends every decision.
    Returns {session_id, session, decisions_recorded, summary} where summary = summarize(session_id).
    Raises ReviewerTimeError with a plain message (nothing is written if the session is invalid)."""
    if not isinstance(session, dict):
        raise ReviewerTimeError("The session must be a dictionary.")
    order = str(session.get("order") or session.get("format_order") or "AB")
    decs = session.get("decisions") or []
    _precheck_session(session, order, decs, settings_path)  # qa D-04: nothing written if invalid
    sess = create_session(
        session.get("run_id"), session.get("reviewer_id"), order,
        alert_ids=session.get("alert_ids"), label=session.get("label", "rehearsal"),
        settings_path=settings_path, session_id=session.get("session_id") or None,
    )
    recorded = [record_decision(sess["session_id"], d["format"], d["alert_id"], d.get("status"),
                                d.get("seconds"), started_at=d.get("started_at"),
                                ended_at=d.get("ended_at"), settings_path=settings_path)
                for d in decs]
    return {"session_id": sess["session_id"], "session": sess, "decisions_recorded": len(recorded),
            "summary": summarize(sess["session_id"], settings_path=settings_path)}


def results_markdown(summary: dict) -> str:
    """Plain-English results table for docs/REVIEWER_TIME_TEST.md (FR-EVAL-05)."""
    pf, oe = summary["per_format"], summary["order_effect"]
    fmt = lambda v: "–" if v is None else f"{v}"  # noqa: E731
    lines = [
        f"**Data: {summary['label_note']}** Sessions {summary['sessions']}, reviewers {summary['reviewers']}, "
        f"decisions {summary['decisions']}.",
        "",
        "| Measure | Format A (bare list) | Format B (explained, ranked) |",
        "|---|---|---|",
        f"| Decisions | {pf['A']['n']} | {pf['B']['n']} |",
        f"| Median seconds per decision | {fmt(pf['A']['median_seconds'])} | {fmt(pf['B']['median_seconds'])} |",
        f"| Median when seen first | {fmt(oe['median_when_seen_first']['A'])} | {fmt(oe['median_when_seen_first']['B'])} |",
        "",
        f"- Agreement between formats (same alert, same status): {fmt(summary['agreement_pct'])}% "
        f"over {summary['pairs_compared']} pairs.",
        f"- Unresolved: {summary['unresolved']} ({summary['unresolved_no_decision']} without decision, "
        f"{summary['unresolved_deferred']} Deferred).",
        f"- Time: {summary['time_saving_note']}",
        f"- Order effect: {oe['note']}",
    ]
    return "\n".join(lines) + "\n"


__all__ = ["record_session", "create_session", "load_session", "list_sessions", "session_alerts", "record_decision",
           "decisions", "latest_decisions", "summarize", "results_markdown", "select_alerts",
           "load_settings", "ReviewerTimeError"]
