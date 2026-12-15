"""Four-eyes approval of settings changes (V2, decision D-076; lifts the D-069 limitation).

A change request (aegis.governance.change.change with ``activate=False``) creates the new profile
version and runs the non-regression check, but never makes it active. A second person approves or
rejects it here; the approver must differ from the requester. Approving makes the new version active
(``activate_profile`` with the change ID); nothing is ever edited: every decision is appended to
``governance/change_approvals.jsonl`` (same storage folder as the change log).

Approval status of a change-log record:
- ``waiting``: no decision yet (the version exists but is not active);
- ``approved`` / ``rejected``: decided (who, when, why);
- ``before_four_eyes``: recorded before V2 (the requester also approved; D-069), shown as is.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from aegis import io_utils
from aegis.config import load_profile, resolve_path
from aegis.governance.change import activate_profile, change_log, load_settings, storage_root

APPROVALS_FILE = "change_approvals.jsonl"
FOUR_EYES = "You requested this change, so another approver must decide on it (four-eyes rule)."
NO_CHANGE = "There is no settings change {cid}."
ALREADY = "This change was already {status}."
NOT_WAITING = "This change was recorded before the four-eyes rule and has nothing to approve."
NONREG_FAILED = ("This change cannot be approved: its non-regression check did not pass ({result}). "
                 "Request the change again or reject it.")
REASON_NEEDED = "A reason is required to reject a change."
DECISIONS = ("approved", "rejected")


class ApprovalRefused(ValueError):
    """A refused approval / rejection: ``status`` (HTTP-like code) and a plain message."""

    def __init__(self, status: int, message: str, field: Optional[str] = None):
        super().__init__(message)
        self.status, self.message, self.field = status, message, field


def read_approvals(settings: Optional[dict] = None) -> list[dict]:
    return io_utils.read_jsonl(storage_root(settings or load_settings()) / APPROVALS_FILE)


def approval_state(rec: dict, approvals: list[dict]) -> dict:
    """{status, by, at, reason} of one change-log record (latest decision wins; there is only one)."""
    mine = [a for a in approvals if a.get("change_id") == rec.get("change_id")]
    if mine:
        a = mine[-1]
        return {"status": a.get("decision"), "by": a.get("by"), "at": a.get("at"), "reason": a.get("reason")}
    if rec.get("approved_by"):
        return {"status": "before_four_eyes", "by": rec.get("approved_by"), "at": rec.get("at"), "reason": None}
    return {"status": "waiting", "by": None, "at": None, "reason": None}


def with_approvals(rows: list[dict], settings: Optional[dict] = None) -> list[dict]:
    """Change-log rows with their ``approval`` block (for the Settings page)."""
    approvals = read_approvals(settings)
    return [{**r, "approval": approval_state(r, approvals)} for r in rows]


def decide(change_id: str, decision: str, by: str, reason: str = "",
           settings_path: Optional[str | Path] = None) -> dict:
    """Approve or reject a waiting change. Refusals: unknown change (404), approver = requester (403,
    four-eyes), already decided / older change / failed non-regression (409), no reason to reject (422)."""
    if decision not in DECISIONS:
        raise ValueError(f"decision must be one of {DECISIONS}")
    s = load_settings(settings_path)
    rec = next((r for r in change_log(s) if r.get("change_id") == change_id), None)
    if rec is None:
        raise ApprovalRefused(404, NO_CHANGE.format(cid=change_id))
    state = approval_state(rec, read_approvals(s))
    if state["status"] == "before_four_eyes":
        raise ApprovalRefused(409, NOT_WAITING)
    if state["status"] != "waiting":
        raise ApprovalRefused(409, ALREADY.format(status=state["status"]))
    if (by or "").strip().lower() == str(rec.get("requested_by") or "").strip().lower():
        raise ApprovalRefused(403, FOUR_EYES)
    reason = " ".join((reason or "").split())
    if decision == "rejected" and not reason:
        raise ApprovalRefused(422, REASON_NEEDED, "reason")
    new_file = resolve_path(str(rec.get("new_file")))
    tz = ZoneInfo(load_profile(new_file).review.timezone)
    activation = None
    if decision == "approved":
        result = (rec.get("non_regression") or {}).get("result")
        if s.get("activate_only_if_non_regression_passes", True) and result != "PASS":
            raise ApprovalRefused(409, NONREG_FAILED.format(result=result or "not run"))
        activation = activate_profile(new_file, by, reason or f"Approved change {change_id}",
                                      settings_path=settings_path, change_id=change_id)
    out = {"change_id": change_id, "decision": decision, "by": by, "at": datetime.now(tz).isoformat(timespec="seconds"),
           "reason": reason or None, "requested_by": rec.get("requested_by"), "new_version": rec.get("new_version"),
           "new_file": rec.get("new_file"), "activated": activation is not None}
    io_utils.append_jsonl(storage_root(s) / APPROVALS_FILE, out)
    msg = (f"Change approved: version {rec.get('new_version')} is now active." if decision == "approved"
           else f"Change rejected: version {rec.get('new_version')} stays inactive.")
    return {**out, "message": msg}


__all__ = ["decide", "read_approvals", "approval_state", "with_approvals", "ApprovalRefused", "FOUR_EYES",
           "APPROVALS_FILE"]
