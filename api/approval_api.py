"""Four-eyes approval of settings changes in the API (V2, decision D-076). Mounted by api/main.py.

- POST /api/changes/{change_id}/approve {reason?}  -> the new version becomes active
- POST /api/changes/{change_id}/reject  {reason}   -> the new version stays inactive
Permission settings.approve (checked by the middleware); the approver is the signed-in person and must
differ from the requester (403). Over aegis.governance.approval.decide; nothing is edited, every
decision is appended to governance/change_approvals.jsonl.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from api import accounts, views

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}


class DecideBody(BaseModel):
    reason: Optional[str] = ""


def _gov_settings_path() -> Optional[str]:
    from aegis.config import load_app_settings

    return getattr(load_app_settings(), "governance_settings", None)


def _decide(change_id: str, decision: str, body: Optional[DecideBody], request: Request) -> JSONResponse:
    from aegis.config import ConfigError
    from aegis.governance.approval import ApprovalRefused, decide

    u = accounts.current_user(request)
    if u is None:
        return JSONResponse(status_code=401, content={"detail": accounts.NOT_SIGNED_IN}, headers=NO_STORE)
    reason = (body.reason if body and isinstance(body.reason, str) else "") or ""
    try:
        out = decide(change_id, decision, u["email"], reason, settings_path=_gov_settings_path())
    except ApprovalRefused as exc:
        content = {"detail": exc.message}
        if exc.field:
            content["fields"] = [{"field": exc.field, "message": exc.message}]
        return JSONResponse(status_code=exc.status, content=content, headers=NO_STORE)
    except (ConfigError, ValueError, OSError) as exc:
        return JSONResponse(status_code=409, content={"detail": f"The change could not be decided: {exc}"},
                            headers=NO_STORE)
    return JSONResponse(content=views.json_safe(out), headers=NO_STORE)


@router.post("/api/changes/{change_id}/approve", tags=["settings"])
def post_approve_change(change_id: str, request: Request, body: Optional[DecideBody] = None):
    """Approve a waiting change (four-eyes): its new profile version becomes active."""
    return _decide(change_id, "approved", body, request)


@router.post("/api/changes/{change_id}/reject", tags=["settings"])
def post_reject_change(change_id: str, request: Request, body: Optional[DecideBody] = None):
    """Reject a waiting change (reason required): its new profile version stays inactive."""
    return _decide(change_id, "rejected", body, request)


__all__ = ["router"]
