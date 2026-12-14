"""Ranking and grouping of alerts (FR-DET-08, decision D-006).

Alerts on the same series_id + period form one alert group (``G-<CTY>-<SERIES>-<PERIOD>``); each
method's alert keeps its own evidence. Groups are ranked by:
  1. severity weight of the group's highest severity (``profile.ranking.severity_weight``), high first;
  2. max normalised score = max(score / threshold) over the group's alerts (data-quality alerts M0
     have no score: their normalised score is taken as 1.0), high first;
  3. number of different methods agreeing, more first;
  4. group_id (alphabetical) so that ties are always broken the same way (FR-DET-10).
All alerts of a group share the group's rank; ranks are 1..n_groups without gaps.
"""
from __future__ import annotations

from typing import Optional

from aegis.models import make_alert_id, make_group_id

# Normalised score used for alerts without a numeric score (M0 data-quality rules): they fire exactly
# at their rule's limit, which is what score == threshold (ratio 1.0) means for the other methods.
NO_SCORE_NORM = 1.0


def normalised_score(alert: dict) -> float:
    s, t = alert.get("score"), alert.get("threshold")
    if s is None or t is None:
        return NO_SCORE_NORM
    try:
        s, t = float(s), float(t)
    except (TypeError, ValueError):
        return NO_SCORE_NORM
    if t == 0:
        return NO_SCORE_NORM
    return abs(s) / abs(t)


def _sev_weight(profile, severity: str) -> float:
    return float(profile.ranking.severity_weight.get(severity, 0))


def _top_severity(profile, sevs: list[str]) -> str:
    return max(sevs, key=lambda s: (_sev_weight(profile, s), s))


def rank_and_group(raw_alerts: list[dict], profile) -> tuple[list[dict], list[dict]]:
    """Add ``alert_id``, ``group_id`` and ``rank`` to every alert and build the ranked groups.

    Input: M0 alerts from stage 2 and M1..M5 alerts from stage 3 (raw dicts, INTERFACES section 2).
    Returns (alerts sorted by rank then normalised score, groups sorted by rank) as plain dicts; the
    group dicts follow ``models.AlertGroup``. The input list is not modified. If two alerts would get the
    same alert_id, the first one is kept (this cannot happen with the current methods)."""
    alerts: list[dict] = []
    seen: set[str] = set()
    for a in raw_alerts or []:
        a = dict(a)
        a.setdefault("alert_id", make_alert_id(a["anomaly_code"], a["country"], a["series"],
                                               a["period"], a["method"]))
        a.setdefault("group_id", make_group_id(a["country"], a["series"], a["period"]))
        if a["alert_id"] in seen:
            continue
        seen.add(a["alert_id"])
        alerts.append(a)

    by_group: dict[str, list[dict]] = {}
    for a in alerts:
        by_group.setdefault(a["group_id"], []).append(a)

    groups = []
    for gid, members in by_group.items():
        sev = _top_severity(profile, [m["severity"] for m in members])
        max_norm: Optional[float] = max(normalised_score(m) for m in members)
        methods = sorted({m["method"] for m in members})
        first = members[0]
        groups.append({
            "group_id": gid, "series_id": first["series_id"], "country": first["country"],
            "series": first["series"], "period": first["period"], "rank": 0, "severity": sev,
            "max_norm_score": float(max_norm), "methods": methods,
            "alert_ids": [],  # filled below in display order
        })

    groups.sort(key=lambda g: (-_sev_weight(profile, g["severity"]), -g["max_norm_score"],
                               -len(g["methods"]), g["group_id"]))
    rank_of = {}
    for r, g in enumerate(groups, start=1):
        g["rank"] = r
        rank_of[g["group_id"]] = r

    for a in alerts:
        a["rank"] = rank_of[a["group_id"]]
    alerts.sort(key=lambda a: (a["rank"], -_sev_weight(profile, a["severity"]), -normalised_score(a),
                               a["method"], a["alert_id"]))
    gmap = {g["group_id"]: g for g in groups}
    for a in alerts:
        gmap[a["group_id"]]["alert_ids"].append(a["alert_id"])
    return alerts, groups


__all__ = ["rank_and_group", "normalised_score", "NO_SCORE_NORM"]
