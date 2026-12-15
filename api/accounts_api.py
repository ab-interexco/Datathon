"""AEGIS accounts API (V2, decisions D-076 / D-078): sign-in by email for people an administrator added,
people and roles ("Access management" in Settings). Thin layer over api/accounts.py; mounted by
api/main.py (``app.include_router``).

Endpoints (docs/API.md §15):
- POST /api/auth/login {email}  (signs this browser in when the email belongs to an ACTIVE account)
- POST /api/auth/logout; GET /api/auth/me
- GET  /api/admin/users; POST /api/admin/users {email, roles}; PATCH /api/admin/users/{email}
  {roles?, active?}; DELETE /api/admin/users/{email} (D-081)   (permission users.manage)

The permission of every address is checked before the endpoint runs (api.accounts.authorize, called by
the middleware of api/main.py); the endpoints here add the account rules (superadmin protected, only the
superadmin gives the admin role, nobody changes their own account).
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from api import accounts

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}
SETTINGS_BROKEN = "Sign-in is not available: the accounts settings could not be read. Please contact the team."
SIGNED_OUT = {"signed_in": False, "email": None}


def _err(status: int, message: str, field: Optional[str] = None, headers: Optional[dict] = None) -> JSONResponse:
    body: dict[str, Any] = {"detail": message}
    if field:
        body["fields"] = [{"field": field, "message": message}]
    return JSONResponse(status_code=status, content=body, headers={**NO_STORE, **(headers or {})})


def _account_error(exc: accounts.AccountError) -> JSONResponse:
    return _err(exc.status, exc.message, exc.field, exc.headers)


def _actor(request: Request) -> Optional[str]:
    u = accounts.current_user(request)
    return u["email"] if u else None


# --------------------------------------------------------------------------- sign-in
class LoginBody(BaseModel):
    email: Any = None


def login_response(request: Request, email: Any) -> JSONResponse:
    """Shared by POST /api/auth/login and the older POST /api/identity: 200 me body + session cookie;
    403 "This email has no access to AEGIS. Ask your administrator."; 422 empty; 429 too many tries."""
    try:
        s = accounts.load_settings()
        u = accounts.login(email, accounts.client_address(request, s))
    except accounts.AccountError as exc:
        return _account_error(exc)
    resp = JSONResponse(content=accounts.me_payload(u, s), headers=NO_STORE)
    accounts.set_session_cookie(request, resp, u, s)
    return resp


def logout_response(request: Request) -> JSONResponse:
    """Sign out: deletes the cookie and ends every session of this person (all browsers)."""
    u = accounts.current_user(request)
    if u is not None:
        accounts.logout(u["email"])
    resp = JSONResponse(content=dict(SIGNED_OUT), headers=NO_STORE)
    accounts.clear_session_cookie(request, resp)
    return resp


@router.post("/api/auth/login", tags=["accounts"])
def post_login(body: LoginBody, request: Request):
    """Sign in by email (D-078): only an account an administrator added and that is active."""
    return login_response(request, body.email)


@router.post("/api/auth/logout", tags=["accounts"])
def post_logout(request: Request):
    return logout_response(request)


@router.get("/api/auth/me", tags=["accounts"])
def get_me(request: Request):
    """The signed-in person: {signed_in, email, roles, permissions, is_superadmin, can_manage_users};
    401 when not signed in."""
    u = accounts.current_user(request)
    if u is None:
        return _err(401, accounts.NOT_SIGNED_IN)
    return JSONResponse(content=accounts.me_payload(u), headers=NO_STORE)


# --------------------------------------------------------------------------- Access management
class NewUserBody(BaseModel):
    email: Any = None
    roles: Any = None


class PatchUserBody(BaseModel):
    roles: Any = None
    active: Any = None


@router.get("/api/admin/users", tags=["accounts"])
def get_users(request: Request):
    """Everything the Access management section needs: the people, the roles to choose from (label,
    plain description, permissions), the permission texts and the rules."""
    s = accounts.load_settings()
    r = accounts.load_roles(s)
    roles = [{"name": n, "label": (v or {}).get("label") or n, "description": (v or {}).get("description") or "",
              "permissions": accounts.permissions_of([n], r)} for n, v in r["roles"].items()]
    actor = _actor(request)
    return JSONResponse(headers=NO_STORE, content={
        "users": accounts.list_users(s), "roles": roles, "permissions": dict(r["permissions"]),
        "admin_role": r["admin_role"], "default_roles": list(r.get("default_roles") or []),
        "allowed_domains": s["allowed_domains"], "superadmin_email": s["superadmin_email"],
        "can_grant_admin": accounts.is_superadmin(actor or "", s), "you": actor,
        "session_days": s["session_days"]})


@router.post("/api/admin/users", status_code=201, tags=["accounts"])
def post_user(body: NewUserBody, request: Request):
    """Add a person (allowed domain only, lower case) with roles -> 201 {user, message}. They can sign
    in with their email at once."""
    try:
        u = accounts.create_user(body.email, body.roles, _actor(request))
    except accounts.AccountError as exc:
        return _account_error(exc)
    msg = f"{u['email']} can now sign in to AEGIS by typing this email address."
    return JSONResponse(status_code=201, content={"user": u, "message": msg}, headers=NO_STORE)


@router.patch("/api/admin/users/{email}", tags=["accounts"])
def patch_user(email: str, body: PatchUserBody, request: Request):
    """Change roles and/or active -> {user, message}. Applies at once (deactivation ends every session)."""
    if body.roles is None and body.active is None:
        return _err(422, "Nothing to change: send roles and/or active.")
    try:
        u = accounts.update_user(email, _actor(request), roles=body.roles, active=body.active)
    except accounts.AccountError as exc:
        return _account_error(exc)
    msg = (f"{u['email']} is deactivated and signed out everywhere." if body.active is False else
           f"{u['email']} is active again." if body.active is True and body.roles is None else
           f"Roles of {u['email']} saved. They apply at once.")
    return JSONResponse(content={"user": u, "message": msg}, headers=NO_STORE)


@router.delete("/api/admin/users/{email}", tags=["accounts"])
def delete_user(email: str, request: Request):
    """Delete an account (D-081) -> {deleted, message}. Its sessions end at once; the change log keeps a
    "deleted" entry; runs and decisions keep the email they recorded."""
    try:
        out = accounts.delete_user(email, _actor(request))
    except accounts.AccountError as exc:
        return _account_error(exc)
    return JSONResponse(content=out, headers=NO_STORE)


__all__ = ["router", "login_response", "logout_response", "SETTINGS_BROKEN"]
