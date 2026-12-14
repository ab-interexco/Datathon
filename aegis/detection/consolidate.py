"""Consolidation of follow-on alerts into the episode that caused them (part of stage 3).

Some data problems last several quarters and make the quarterly-change methods react twice: once
when the problem starts and once when it ends. Two such "episodes" are recognised by the methods
themselves, without any extra setting:

1. A temporary level shift found by M3 that moved back (``reference_values.moved_back``): at the
   move-back quarter, M2 and M4 see a large change in the opposite direction of the shift, and DT-03
   sees implied GDP move back if the series is CREDIT or RATIO.
2. A stale run found by DT-02: the first quarter after the run catches up the movement that was
   missing, so M2, M4 (same series) and DT-03 (same country, CREDIT or RATIO) may react.

Those follow-on alerts are not reported as separate alerts; they are listed in the episode alert
(``reference_values.also_flagged``) with their method, reason, score and threshold, and a triggering
factor says so. Alerts at the start of the episode are kept (they agree with M3 / DT-02).
"""
from __future__ import annotations

from aegis.config import index_to_period, period_to_index

FOLLOW_ON_METHODS = ("M2", "M4")


def _direction(alert: dict) -> float:
    rv = alert.get("reference_values") or {}
    if alert["method"] == "M2":
        v = (rv.get("change") or 0.0) - (rv.get("median") or 0.0)
    elif alert["method"] == "M4":
        v = (rv.get("deviation") or 0.0) - (rv.get("typical_deviation") or 0.0)
    else:
        v = 0.0
    return (v > 0) - (v < 0)


def _summary(alert: dict) -> dict:
    return {"method": alert["method"], "method_version": alert["method_version"],
            "anomaly_code": alert["anomaly_code"], "reason_code": alert["reason_code"],
            "series_id": alert["series_id"], "period": alert["period"],
            "score": alert["score"], "threshold": alert["threshold"]}


def _next_period(period: str) -> str:
    return index_to_period(period_to_index(period) + 1)


def consolidate(alerts: list[dict], credit_series: str, ratio_series: str) -> list[dict]:
    """Return the alerts with follow-on alerts folded into their episode alert (input not modified)."""
    alerts = [dict(a) for a in alerts]
    removed: set[int] = set()
    linked_series = (credit_series, ratio_series)

    def absorb(host: dict, idx: int, note: str):
        rv = dict(host.get("reference_values") or {})
        rv.setdefault("also_flagged", []).append(_summary(alerts[idx]))
        host["reference_values"] = rv
        if note not in host["triggering_factors"]:
            host["triggering_factors"] = host["triggering_factors"] + [note]
        removed.add(idx)

    for h, host in enumerate(alerts):
        if h in removed:
            continue
        rv = host.get("reference_values") or {}
        if host["method"] == "M3" and isinstance(rv.get("moved_back"), dict):
            x = rv["moved_back"]["period"]
            shift_dir = int(rv.get("direction") or (1 if (rv.get("shift") or 0.0) > 0 else -1))
            note = (f"Other checks that reacted when the level moved back in {x} are listed here, "
                    "as part of the same episode")
            for i, a in enumerate(alerts):
                if i == h or i in removed or a["period"] != x:
                    continue
                if a["series_id"] == host["series_id"] and a["method"] in FOLLOW_ON_METHODS \
                        and _direction(a) == -shift_dir:
                    absorb(host, i, note)
                elif (a["reason_code"] == "CROSS_SERIES_INCONSISTENCY" and a["country"] == host["country"]
                      and host["series"] in linked_series):
                    absorb(host, i, note)
        elif host["reason_code"] == "STALE_SERIES" and rv.get("last_period"):
            x = _next_period(rv["last_period"])
            note = (f"Other checks that reacted in {x}, the first quarter after the repeated values, "
                    "are listed here, as part of the same episode")
            for i, a in enumerate(alerts):
                if i == h or i in removed or a["period"] != x:
                    continue
                if a["series_id"] == host["series_id"] and a["method"] in FOLLOW_ON_METHODS:
                    absorb(host, i, note)
                elif (a["reason_code"] == "CROSS_SERIES_INCONSISTENCY" and a["country"] == host["country"]
                      and host["series"] in linked_series):
                    absorb(host, i, note)
    return [a for i, a in enumerate(alerts) if i not in removed]


__all__ = ["consolidate"]
