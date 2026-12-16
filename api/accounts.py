"""AEGIS accounts: people, roles, sign-in by email, sessions (V2, decisions D-076, D-078).

D-078 (final design, at the user's request): no passwords, no links, no emails sent.
- One superadmin (``superadmin_email`` of config/accounts_settings_v1.1.yaml) exists automatically: it is
  created the first time the accounts are read if it is missing. It can never be deactivated nor lose
  the admin role; only the superadmin gives or removes the admin role.
- Administrators add people whose address is in ``allowed_domains`` and give them roles
  (config/roles_v1.1.yaml; several roles per person, permissions are the union).
- A person signs in by typing their email (POST /api/auth/login). It works only when the address belongs
  to an ACTIVE account. SECURITY NOTE: this is identification, not proof of identity - anyone who types
  an allowed address (the superadmin's too) is signed in as that person. Accepted by the user for the
  demo (docs/LIMITATIONS.md). Failed attempts are slowed down per connection (``login_max_failures``).
  TODO (not implemented): ``admin_requires_link: true`` would make administrators sign in with a one-time
  link sent by email; the setting must stay false today (load_settings refuses true).
- An administrator can deactivate an account (kept, can be reactivated) or delete it (D-081: it leaves the
  store; the append-only change log keeps a "deleted" entry). All storage goes through api/accounts_store.py (file store
  today, swappable later): users.json = current state, users_log.jsonl = every change, append-only.

Sessions: a signed cookie carries the email, a per-person session version and an expiry
(``session_days``, renewed on use when ``session_sliding``). Roles and the active flag are read from the
store on every request, so deactivating someone or changing their roles applies at once; signing out
bumps the session version, which ends every session of that person.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional
from zoneinfo import ZoneInfo

import yaml

from aegis.config import ConfigError, resolve_path
from api import accounts_store

log = logging.getLogger("aegis.accounts")

DEFAULT_SETTINGS = "config/accounts_settings_v1.1.yaml"   # v1.1 = v1.0 + roles v1.1 wording (D-088)
ENV_SETTINGS = "AEGIS_ACCOUNTS_SETTINGS"
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CATCH_ALL_ROUTES = {"/api/{rest:path}", "/{full_path:path}"}
TRUE_WORDS = {"1", "true", "yes", "on"}
_PURPOSE = b"aegis-account|"  # domain separation from the editing / identity cookies

# ---- plain-English messages (shown as {"detail": ...})
NOT_SIGNED_IN = "Please sign in first: type your email address on the sign-in page."
NO_ACCESS = "This email has no access to AEGIS. Ask your administrator."
TYPE_EMAIL = "Please type your email address."
TOO_MANY_TRIES = "Too many sign-in attempts from this connection. Please wait {m} minutes and try again."
FORBIDDEN = "Your role does not allow you to {what}. Ask an administrator if you need it."
NOT_MAPPED = "This action is not given to any role, so it is refused."
BAD_EMAIL = "Please type a valid email address, for example first.last@{domain}."
DOMAIN_REFUSED = "Only addresses ending in {domains} can have an AEGIS account."
EXISTS = "{email} already has an account."
NO_USER = "There is no account for {email}."
NO_ROLE = "Choose at least one role."
UNKNOWN_ROLE = "Unknown role: {role}. Choose from: {roles}."
SUPER_DEACTIVATE = "The superadmin account cannot be deactivated."
SUPER_KEEPS_ADMIN = "The superadmin always keeps the administrator role."
ONLY_SUPER_ADMIN_ROLE = "Only the superadmin can give or remove the administrator role."
ONLY_SUPER_FOR_ADMINS = "Only the superadmin can deactivate an administrator."
SUPER_DELETE = "The superadmin account cannot be deleted."
ONLY_SUPER_DELETES_ADMINS = "Only the superadmin can delete an administrator."
NOT_YOURSELF_DELETE = "You cannot delete your own account. Ask another administrator."
DELETED = "{email} is deleted. They can no longer sign in. The history of their actions is kept."
NOT_YOURSELF = ("You cannot change your own roles or deactivate your own account. "
                "Ask another administrator.")

_settings_cache: dict[str, Any] = {}
_roles_cache: dict[str, Any] = {}
_cache_lock = threading.Lock()
_failures: dict[str, list[float]] = {}  # sign-in brake: client -> times of refused attempts
_all_failures: list[float] = []  # sign-in brake: refused attempts of every connection together (D-25)
_failures_lock = threading.Lock()


class AccountError(Exception):
    """A refusal with its HTTP status and plain message (optionally the form field concerned)."""

    def __init__(self, status: int, message: str, field: Optional[str] = None,
                 headers: Optional[dict] = None):
        super().__init__(message)
        self.status, self.message, self.field, self.headers = status, message, field, headers or {}


def clock() -> float:
    """Current time in epoch seconds (one place, so tests can move time forward)."""
    return time.time()


# =========================================================================== settings
_REQUIRED = ("superadmin_email", "allowed_domains", "roles_file", "store", "users_dir", "cookie_name",
             "session_days", "session_sliding", "session_renew_after_minutes", "login_max_failures",
             "login_window_minutes", "login_max_failures_all", "trusted_proxy_hops", "trust_cloudflare_header",
             "timezone", "admin_requires_link")


def _cached_yaml(path: Path, cache: dict, section: str, label: str) -> tuple[dict, bool]:
    try:
        st = path.stat()
    except OSError:
        raise ConfigError(f"The {label} file was not found: {path.name}.") from None
    key = (str(path), st.st_mtime_ns, st.st_size)
    with _cache_lock:
        if cache.get("key") == key:
            return cache["value"], True
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"The {label} file {path.name} could not be read: {exc}") from None
    s = doc.get(section) if isinstance(doc, dict) else None
    if not isinstance(s, dict):
        raise ConfigError(f"The {label} file {path.name} has no '{section}' section.")
    return {"_key": key, **s}, False


def load_settings() -> dict:
    """The accounts settings (cached by file modification time). Raises ConfigError, plain message."""
    path = resolve_path(os.environ.get(ENV_SETTINGS) or DEFAULT_SETTINGS)
    s, cached = _cached_yaml(path, _settings_cache, "accounts_settings", "accounts settings")
    if cached:
        return s
    missing = [k for k in _REQUIRED if k not in s]
    if missing:
        raise ConfigError(f"The accounts settings file {path.name} is missing: {', '.join(missing)}.")
    s["superadmin_email"] = normalise(s["superadmin_email"])
    s["allowed_domains"] = [str(d).strip().lower().lstrip("@") for d in s.get("allowed_domains") or []]
    if not s["allowed_domains"]:
        raise ConfigError(f"The accounts settings file {path.name} lists no allowed domain.")
    if domain_of(s["superadmin_email"]) not in s["allowed_domains"]:
        raise ConfigError(f"The superadmin address in {path.name} is not in an allowed domain.")
    if s["admin_requires_link"] is not False:
        # TODO (D-078): one-time links for administrators are not implemented; keep the setting false.
        raise ConfigError(f"The accounts settings file {path.name}: admin_requires_link must be false "
                          "(sign-in links are not available yet).")
    if (float(s["session_days"]) <= 0 or int(s["login_max_failures"]) < 1 or float(s["login_window_minutes"]) <= 0
            or int(s["login_max_failures_all"]) < int(s["login_max_failures"]) or int(s["trusted_proxy_hops"]) < 1):
        raise ConfigError(f"The accounts settings file {path.name}: session_days, login_max_failures, "
                          "login_window_minutes and trusted_proxy_hops must be positive, and "
                          "login_max_failures_all at least login_max_failures.")
    s["_source"] = str(path)
    with _cache_lock:
        _settings_cache.update(key=s["_key"], value=s)
    return s


def load_roles(s: Optional[dict] = None) -> dict:
    """The roles file named in the accounts settings, checked: every role permission and every
    endpoint permission must be a declared permission; the admin role must exist. An endpoint key may
    carry one query condition, e.g. 'GET /api/model-service/status?check=true'."""
    s = s or load_settings()
    path = resolve_path(str(s["roles_file"]))
    r, cached = _cached_yaml(path, _roles_cache, "roles_settings", "roles")
    if cached:
        return r
    perms = r.get("permissions") or {}
    roles = r.get("roles") or {}
    if not isinstance(perms, dict) or not isinstance(roles, dict) or not roles:
        raise ConfigError(f"The roles file {path.name} needs 'permissions' and 'roles'.")
    for name, role in roles.items():
        for p in (role or {}).get("permissions") or []:
            if p != "*" and p not in perms:
                raise ConfigError(f"The roles file {path.name}: role {name} has an unknown permission {p}.")
    plain: dict[str, str] = {}
    query: dict[str, list[tuple[str, str, str]]] = {}
    for ep, p in (r.get("endpoint_permissions") or {}).items():
        if p not in perms:
            raise ConfigError(f"The roles file {path.name}: {ep} needs an unknown permission {p}.")
        base, _, cond = str(ep).partition("?")
        if cond:
            name, _, value = cond.partition("=")
            query.setdefault(base, []).append((name, value.lower(), p))
        else:
            plain[base] = p
    if r.get("admin_role") not in roles:
        raise ConfigError(f"The roles file {path.name}: the admin role is not one of the roles.")
    r["_plain"], r["_query"] = plain, query
    r["_open"] = set(r.get("open_endpoints") or [])
    r["_signed_in"] = set(r.get("signed_in_endpoints") or [])
    r["_source"] = str(path)
    with _cache_lock:
        _roles_cache.update(key=r["_key"], value=r)
    return r


def role_names(r: Optional[dict] = None) -> list[str]:
    return list((r or load_roles())["roles"])


def permissions_of(roles: Iterable[str], r: Optional[dict] = None) -> list[str]:
    """Sorted permissions of a set of roles ('*' expands to every permission)."""
    r = r or load_roles()
    out: set[str] = set()
    for name in roles or []:
        for p in (r["roles"].get(name) or {}).get("permissions") or []:
            out |= set(r["permissions"]) if p == "*" else {p}
    return sorted(out)


def users_dir(s: Optional[dict] = None) -> Path:
    """Folder of the file store: ``users_dir``, or the environment variable named by ``users_dir_env``
    (tests, online copy, Docker volume)."""
    s = s or load_settings()
    env = str(s.get("users_dir_env") or "")
    return resolve_path(os.environ.get(env) or str(s["users_dir"])) if env else resolve_path(str(s["users_dir"]))


def store(s: Optional[dict] = None) -> accounts_store.FileStore:
    s = s or load_settings()
    return accounts_store.get_store(str(s["store"]), users_dir(s))


def session_seconds(s: dict) -> int:
    return int(float(s["session_days"]) * 86400)


# =========================================================================== emails
def normalise(email: Any) -> str:
    return str(email or "").strip().lower() if isinstance(email, str) else ""


def domain_of(email: str) -> str:
    return email.rpartition("@")[2]


def check_email(email: str, s: dict) -> Optional[str]:
    """Plain message when the address cannot have an account, else None (D-076: allowed domains
    only, exact match; the shape uses the sign-in email pattern of the identity settings)."""
    from api import identity

    try:
        ids = identity.load_settings()
        shape_ok = identity.valid_email(email, ids)
    except ConfigError:
        shape_ok = bool(re.fullmatch(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}", email))
    if not shape_ok:
        return BAD_EMAIL.format(domain=s["allowed_domains"][0])
    if domain_of(email) not in s["allowed_domains"]:
        return DOMAIN_REFUSED.format(domains=" or ".join("@" + d for d in s["allowed_domains"]))
    return None


# =========================================================================== time
def _iso(ts: float, s: dict) -> str:
    try:
        tz = ZoneInfo(str(s.get("timezone") or "UTC"))
    except Exception:  # noqa: BLE001
        tz = timezone.utc
    return datetime.fromtimestamp(ts, tz).isoformat(timespec="seconds")


# =========================================================================== state (through the store)
def _copy(state: dict) -> dict:
    return json.loads(json.dumps(state))


def _log(s: dict, action: str, email: str, by: Optional[str], **details: Any) -> None:
    """Append one line to the change log (who / what / when)."""
    rec = {"at": _iso(clock(), s), "action": action, "email": email, "by": by or "command line"}
    if details:
        rec["details"] = details
    store(s).append_log(rec)


def _state(s: dict) -> dict:
    """Current state; creates the superadmin of the settings the first time it is missing (D-078)."""
    st = store(s)
    state = st.read()
    if isinstance(state["users"].get(s["superadmin_email"]), dict):
        return state
    r = load_roles(s)
    with st.lock:
        state = _copy(st.read())
        if not isinstance(state["users"].get(s["superadmin_email"]), dict):
            now = _iso(clock(), s)
            state["users"][s["superadmin_email"]] = {
                "email": s["superadmin_email"], "roles": [r["admin_role"]], "active": True,
                "session_version": _first_session_version(),
                "created_at": now, "created_by": "system (first start)", "updated_at": now,
                "updated_by": "system (first start)", "last_sign_in_at": None}
            st.write(state)
            _log(s, "user_added", s["superadmin_email"], "system (first start)", roles=[r["admin_role"]])
    return st.read()


def read_log(s: Optional[dict] = None) -> list[dict]:
    return store(s or load_settings()).read_log()


def _user(state: dict, email: str) -> Optional[dict]:
    u = state["users"].get(email)
    return u if isinstance(u, dict) else None


def is_superadmin(email: str, s: Optional[dict] = None) -> bool:
    s = s or load_settings()
    return bool(email) and email == s["superadmin_email"]


def public_user(u: dict, s: Optional[dict] = None, r: Optional[dict] = None) -> dict:
    """What the API shows about a person."""
    s = s or load_settings()
    r = r or load_roles(s)
    return {
        "email": u["email"],
        "roles": list(u.get("roles") or []),
        "permissions": permissions_of(u.get("roles") or [], r),
        "active": bool(u.get("active")),
        "is_superadmin": is_superadmin(u["email"], s),
        "created_at": u.get("created_at"),
        "created_by": u.get("created_by"),
        "updated_at": u.get("updated_at"),
        "updated_by": u.get("updated_by"),
        "last_sign_in_at": u.get("last_sign_in_at"),
    }


def get_user(email: str, s: Optional[dict] = None) -> Optional[dict]:
    s = s or load_settings()
    return _user(_state(s), normalise(email))


def list_users(s: Optional[dict] = None) -> list[dict]:
    s = s or load_settings()
    r = load_roles(s)
    users = [public_user(u, s, r) for u in _state(s)["users"].values() if isinstance(u, dict)]
    return sorted(users, key=lambda u: (not u["is_superadmin"], u["email"]))


def _check_roles(roles: Any, r: dict) -> list[str]:
    if not isinstance(roles, list) or not roles or not all(isinstance(x, str) for x in roles):
        raise AccountError(422, NO_ROLE, "roles")
    out: list[str] = []
    for x in roles:
        name = x.strip().lower()
        if name not in r["roles"]:
            raise AccountError(422, UNKNOWN_ROLE.format(role=x, roles=", ".join(r["roles"])), "roles")
        if name not in out:
            out.append(name)
    return out


def _first_session_version() -> int:
    """Session version of a NEW account: time-based (milliseconds), so a cookie of a deleted account with
    the same email can never match the new account (D-081)."""
    return int(clock() * 1000)


def _actor_is_super(actor: Optional[str], s: dict) -> bool:
    return actor is None or is_superadmin(actor, s)  # None = the command line on the server


# =========================================================================== people
def create_user(email: Any, roles: Any, actor: Optional[str]) -> dict:
    """Add a person (D-076): allowed domain only, email in lower case, roles checked; only the superadmin
    may give the admin role. The person can sign in with their email at once (D-078)."""
    s = load_settings()
    r = load_roles(s)
    email = normalise(email)
    msg = check_email(email, s)
    if msg:
        raise AccountError(422, msg, "email")
    roles = _check_roles(roles, r)
    if r["admin_role"] in roles and not _actor_is_super(actor, s):
        raise AccountError(403, ONLY_SUPER_ADMIN_ROLE, "roles")
    st = store(s)
    _state(s)
    with st.lock:
        state = _copy(st.read())
        if _user(state, email) is not None:
            raise AccountError(409, EXISTS.format(email=email), "email")
        now = _iso(clock(), s)
        u = {"email": email, "roles": roles, "active": True, "session_version": _first_session_version(),
             "created_at": now, "created_by": actor or "command line", "updated_at": now,
             "updated_by": actor or "command line", "last_sign_in_at": None}
        state["users"][email] = u
        st.write(state)
        _log(s, "user_added", email, actor, roles=roles)
    return public_user(u, s, r)


def update_user(email: Any, actor: Optional[str], roles: Any = None, active: Any = None) -> dict:
    """Change roles and/or the active flag (D-076 rules: superadmin protected, only the superadmin
    gives/removes admin or deactivates an admin, nobody changes their own account). Applies at once."""
    s = load_settings()
    r = load_roles(s)
    email = normalise(email)
    admin = r["admin_role"]
    st = store(s)
    _state(s)
    with st.lock:
        state = _copy(st.read())
        u = _user(state, email)
        if u is None:
            raise AccountError(404, NO_USER.format(email=email))
        if actor is not None and actor == email and not is_superadmin(actor, s):
            raise AccountError(403, NOT_YOURSELF)
        changes: dict[str, Any] = {}
        if roles is not None:
            new_roles = _check_roles(roles, r)
            old_roles = list(u.get("roles") or [])
            if is_superadmin(email, s) and admin not in new_roles:
                raise AccountError(403, SUPER_KEEPS_ADMIN, "roles")
            if (admin in new_roles) != (admin in old_roles) and not _actor_is_super(actor, s):
                raise AccountError(403, ONLY_SUPER_ADMIN_ROLE, "roles")
            if sorted(new_roles) != sorted(old_roles):
                u["roles"] = new_roles
                changes["roles"] = {"old": old_roles, "new": new_roles}
        if active is not None:
            if not isinstance(active, bool):
                raise AccountError(422, "'active' must be true or false.", "active")
            if not active and is_superadmin(email, s):
                raise AccountError(403, SUPER_DEACTIVATE, "active")
            if not active and admin in (u.get("roles") or []) and not _actor_is_super(actor, s):
                raise AccountError(403, ONLY_SUPER_FOR_ADMINS, "active")
            if bool(u.get("active")) != active:
                u["active"] = active
                changes["active"] = {"old": not active, "new": active}
                if not active:  # deactivation ends every open session at once
                    u["session_version"] = int(u.get("session_version") or 0) + 1
        if changes:
            u["updated_at"], u["updated_by"] = _iso(clock(), s), actor or "command line"
            st.write(state)
            for key, ch in changes.items():
                action = ("roles_changed" if key == "roles" else
                          "reactivated" if ch["new"] else "deactivated")
                _log(s, action, email, actor, **({"old": ch["old"], "new": ch["new"]} if key == "roles" else {}))
    return public_user(u, s, r)


def delete_user(email: Any, actor: Optional[str]) -> dict:
    """Delete an account (D-081): it leaves the store, so its sessions end and signing in gives "no access"
    at once. The change log keeps a "deleted" entry (email, by, at, roles); runs and decisions keep the
    email they recorded. Rules: never the superadmin, never yourself, only the superadmin deletes an
    administrator. The same email can be added again later as a new account."""
    s = load_settings()
    r = load_roles(s)
    email = normalise(email)
    st = store(s)
    _state(s)
    with st.lock:
        state = _copy(st.read())
        u = _user(state, email)
        if u is None:
            raise AccountError(404, NO_USER.format(email=email))
        if is_superadmin(email, s):
            raise AccountError(403, SUPER_DELETE)
        if actor is not None and actor == email:
            raise AccountError(403, NOT_YOURSELF_DELETE)
        if r["admin_role"] in (u.get("roles") or []) and not _actor_is_super(actor, s):
            raise AccountError(403, ONLY_SUPER_DELETES_ADMINS)
        del state["users"][email]
        st.write(state)
        _log(s, "deleted", email, actor, roles=list(u.get("roles") or []), was_active=bool(u.get("active")))
    return {"deleted": email, "message": DELETED.format(email=email)}


def ensure_superadmin() -> dict:
    """The superadmin account (created if missing) -> {created, user}."""
    s = load_settings()
    before = _user(store(s).read(), s["superadmin_email"]) is not None
    u = _user(_state(s), s["superadmin_email"])
    return {"created": not before, "user": public_user(u, s)}


# =========================================================================== sign-in
def _env_flag(s: dict, env_key: str, setting: str) -> bool:
    env = str(s.get(env_key) or "")
    if env and os.environ.get(env, "").strip():
        return os.environ[env].strip().lower() in TRUE_WORDS
    return bool(s.get(setting))


def trust_cloudflare(s: Optional[dict] = None) -> bool:
    """Honour CF-Connecting-IP only when Cloudflare is in front (setting or AEGIS_TRUST_CLOUDFLARE)."""
    return _env_flag(s or load_settings(), "trust_cloudflare_env", "trust_cloudflare_header")


def client_address(request: Any, s: Optional[dict] = None) -> str:
    """Connection address for the sign-in brake (D-25 fix: client-sent headers are never trusted by default).

    - Cloudflare in front (``trust_cloudflare_header`` / AEGIS_TRUST_CLOUDFLARE): CF-Connecting-IP, which
      Cloudflare sets itself;
    - behind a trusted proxy (``trust_proxy_headers`` / AEGIS_TRUST_PROXY): the X-Forwarded-For entry
      appended by our own proxy, i.e. the ``trusted_proxy_hops``-th from the RIGHT (Caddy alone = 1) - never
      the left-most entries, which the client can write;
    - otherwise the socket address."""
    s = s or load_settings()
    if trust_cloudflare(s):
        cf = (request.headers.get("cf-connecting-ip") or "").strip()
        if cf:
            return cf
    if trust_proxy(s):
        hops = [h.strip() for v in request.headers.getlist("x-forwarded-for") for h in v.split(",") if h.strip()]
        n = int(s["trusted_proxy_hops"])
        if len(hops) >= n:
            return hops[-n]
    return request.client.host if getattr(request, "client", None) else "unknown"


def _brake_wait(client: str, s: dict, now: float) -> int:
    """Seconds to wait: per connection (``login_max_failures``) and for every connection together
    (``login_max_failures_all``, so rotating addresses cannot avoid the brake), within the window."""
    window = float(s["login_window_minutes"]) * 60
    with _failures_lock:
        times = [t for t in _failures.get(client, []) if now - t < window]
        _failures[client] = times
        _all_failures[:] = [t for t in _all_failures if now - t < window]
        waits = []
        if len(times) >= int(s["login_max_failures"]):
            waits.append(max(1, int(window - (now - times[0]))))
        if len(_all_failures) >= int(s["login_max_failures_all"]):
            waits.append(max(1, int(window - (now - _all_failures[0]))))
    return max(waits) if waits else 0


def _too_many(wait: int) -> AccountError:
    return AccountError(429, TOO_MANY_TRIES.format(m=max(1, -(-wait // 60))), headers={"Retry-After": str(wait)})


def login(email: Any, client: str) -> dict:
    """Sign in by email (D-078): only an ACTIVE account. Refused attempts are counted per connection;
    after ``login_max_failures`` within ``login_window_minutes`` -> 429. Returns the stored user."""
    s = load_settings()
    now = clock()
    wait = _brake_wait(client, s, now)
    if wait:
        raise _too_many(wait)
    email = normalise(email)
    if not email:
        raise AccountError(422, TYPE_EMAIL, "email")
    st = store(s)
    _state(s)
    with st.lock:
        state = _copy(st.read())
        u = _user(state, email)
        if u is None or not u.get("active"):
            with _failures_lock:
                _failures.setdefault(client, []).append(now)
                _all_failures.append(now)
            wait = _brake_wait(client, s, now)
            if wait:
                raise _too_many(wait)
            raise AccountError(403, NO_ACCESS, "email")
        u["last_sign_in_at"] = _iso(now, s)
        st.write(state)
        _log(s, "signed_in", email, email)
    return u


def logout(email: Optional[str]) -> None:
    """End every session of this person (bump the session version)."""
    if not email:
        return
    s = load_settings()
    st = store(s)
    with st.lock:
        state = _copy(st.read())
        u = _user(state, email)
        if u is None:
            return
        u["session_version"] = int(u.get("session_version") or 0) + 1
        st.write(state)
        _log(s, "signed_out", email, email)


def reset_brake() -> None:
    """Forget refused sign-in attempts (tests)."""
    with _failures_lock:
        _failures.clear()
        _all_failures.clear()


# =========================================================================== session cookie
def trust_proxy(s: Optional[dict] = None) -> bool:
    """Honour X-Forwarded-Proto / X-Forwarded-For only when the setting (or its environment override)
    says the app runs behind a trusted proxy (e.g. Caddy on the server)."""
    return _env_flag(s or load_settings(), "trust_proxy_env", "trust_proxy_headers")


def cookie_secure(request: Any, s: Optional[dict] = None) -> bool:
    """Secure cookie: public mode, a direct HTTPS request, or HTTPS behind a trusted proxy."""
    from api import public_mode

    s = s or load_settings()
    if public_mode.is_public() or getattr(getattr(request, "url", None), "scheme", "") == "https":
        return True
    return trust_proxy(s) and request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower() == "https"


def _secret() -> bytes:
    """Cookie signing secret: the AEGIS_SESSION_SECRET environment variable (name from the deploy
    settings) if set; else, with ``persist_session_key``, the random key of the accounts store (kept in
    the users folder, so a restart does not sign everybody out); else a random secret per start."""
    from api import identity, public_mode

    try:
        ps = public_mode.load_settings()
    except ConfigError:
        ps = {}
    env_name = str(ps.get("session_secret_env") or "AEGIS_SESSION_SECRET")
    try:
        s = load_settings()
    except ConfigError:
        s = {}
    if os.environ.get(env_name) or not s.get("persist_session_key"):
        return identity._secret()
    return store(s).session_key()


def _sign(email: str, sv: str, exp: str) -> str:
    msg = _PURPOSE + email.encode("utf-8") + b"|" + sv.encode("ascii") + b"|" + exp.encode("ascii")
    return base64.urlsafe_b64encode(hmac.new(_secret(), msg, hashlib.sha256).digest()).decode("ascii").rstrip("=")


def make_cookie(u: dict, s: Optional[dict] = None) -> tuple[str, int]:
    """(value, max age seconds): '<base64 email>.<session version>.<expiry>.<signature>'."""
    s = s or load_settings()
    max_age = session_seconds(s)
    exp = str(int(clock() + max_age))
    sv = str(int(u.get("session_version") or 0))
    enc = base64.urlsafe_b64encode(u["email"].encode("utf-8")).decode("ascii").rstrip("=")
    return f"{enc}.{sv}.{exp}.{_sign(u['email'], sv, exp)}", max_age


def _read_cookie(value: Optional[str], s: dict) -> tuple[Optional[dict], int]:
    if not value or not isinstance(value, str) or value.count(".") != 3 or len(value) > 2048:
        return None, 0
    enc, sv, exp, sig = value.split(".")
    if not (sv.isdigit() and exp.isdigit()) or int(exp) < clock():
        return None, 0
    try:
        email = base64.urlsafe_b64decode(enc + "=" * (-len(enc) % 4)).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None, 0
    if not hmac.compare_digest(_sign(email, sv, exp), sig):
        return None, 0
    u = _user(_state(s), email)
    if u is None or not u.get("active") or int(u.get("session_version") or 0) != int(sv):
        return None, 0
    return u, int(exp)


def read_cookie(value: Optional[str], s: Optional[dict] = None) -> Optional[dict]:
    """The active user of a valid cookie, else None (missing, tampered, expired, old session,
    deactivated)."""
    return _read_cookie(value, s or load_settings())[0]


def current_user(request: Any) -> Optional[dict]:
    """The signed-in, active user of this request (cached on the request), or None."""
    state = getattr(request, "state", None)
    if state is not None and hasattr(state, "aegis_user"):
        return state.aegis_user
    exp = 0
    try:
        s = load_settings()
        u, exp = _read_cookie(request.cookies.get(s["cookie_name"]), s)
    except ConfigError:
        log.exception("Accounts settings or users file could not be read")
        u = None
    if state is not None:
        try:
            state.aegis_user, state.aegis_cookie_exp = u, exp
        except Exception:  # noqa: BLE001
            pass
    return u


def set_session_cookie(request: Any, response: Any, u: dict, s: Optional[dict] = None) -> None:
    """Sign this browser in: HttpOnly, SameSite=Lax, Secure on HTTPS (see cookie_secure)."""
    s = s or load_settings()
    value, max_age = make_cookie(u, s)
    response.set_cookie(s["cookie_name"], value, max_age=max_age, httponly=True,
                        secure=cookie_secure(request, s), samesite="lax", path="/")


def clear_session_cookie(request: Any, response: Any, s: Optional[dict] = None) -> None:
    s = s or load_settings()
    response.delete_cookie(s["cookie_name"], path="/", httponly=True, secure=cookie_secure(request, s),
                           samesite="lax")


def renew_session(request: Any, response: Any) -> None:
    """Sliding session (``session_sliding``): when a signed-in request's cookie was issued more than
    ``session_renew_after_minutes`` ago, send a fresh cookie valid ``session_days`` again. Never on
    sign-out or when the answer already sets the cookie."""
    try:
        s = load_settings()
        if not s.get("session_sliding") or request.url.path.rstrip("/") in ("/api/auth/logout", "/api/identity/sign-out"):
            return
        state = getattr(request, "state", None)
        u = getattr(state, "aegis_user", None) if state is not None else None
        exp = int(getattr(state, "aegis_cookie_exp", 0) or 0) if state is not None else 0
        if not u or not exp:
            return
        issued = exp - session_seconds(s)
        if clock() - issued < float(s["session_renew_after_minutes"]) * 60:
            return
        prefix = s["cookie_name"].encode("latin-1") + b"="
        for k, v in getattr(response, "raw_headers", None) or []:
            if k.lower() == b"set-cookie" and v.startswith(prefix):
                return  # this answer signs in or out itself
        fresh = _user(_state(s), u["email"])
        if fresh is None or not fresh.get("active") or fresh.get("session_version") != u.get("session_version"):
            return
        set_session_cookie(request, response, fresh, s)
    except Exception:  # noqa: BLE001 - renewing is a convenience; never break an answer
        log.exception("Session could not be renewed")


def me_payload(u: dict, s: Optional[dict] = None) -> dict:
    s = s or load_settings()
    r = load_roles(s)
    roles = list(u.get("roles") or [])
    perms = permissions_of(roles, r)
    return {"signed_in": True, "email": u["email"], "roles": roles, "permissions": perms,
            "is_superadmin": is_superadmin(u["email"], s), "can_manage_users": "users.manage" in perms}


# =========================================================================== authorisation
def all_routes(app: Any) -> list:
    """Every route of the app, with routers mounted by ``include_router`` (no prefix) flattened: recent
    FastAPI versions keep them as one wrapper entry holding ``original_router``."""
    out: list = []
    for route in getattr(app, "routes", []) or []:
        inner = getattr(route, "original_router", None)
        if inner is not None and not hasattr(route, "path"):
            out.extend(all_routes(inner))
        else:
            out.append(route)
    return out


def route_template(request: Any) -> Optional[str]:
    """Template of the API route this request matches fully (e.g. '/api/runs/{run_id}/reviews'), or
    None (unknown address or other method: the catch-all answers 404/405)."""
    from starlette.routing import Match

    app = request.scope.get("app")
    for route in all_routes(app):
        path = getattr(route, "path", "")
        if not path.startswith("/api") or path in CATCH_ALL_ROUTES:
            continue
        try:
            match, _ = route.matches(request.scope)
        except Exception:  # noqa: BLE001
            continue
        if match == Match.FULL:
            return path
    return None


def _query_matches(actual: Optional[str], wanted: str) -> bool:
    if actual is None:
        return False
    if wanted in TRUE_WORDS:
        return actual.strip().lower() in TRUE_WORDS
    return actual.strip().lower() == wanted


def permission_for(request: Any, key: str, r: dict) -> Optional[str]:
    """Permission of an address ('METHOD /template'), a query condition winning when it matches."""
    for name, value, perm in r["_query"].get(key, []):
        if _query_matches(request.query_params.get(name), value):
            return perm
    return r["_plain"].get(key)


def authorize(request: Any) -> Optional[tuple[int, str]]:
    """(status, message) when this /api request must be refused, else None.

    Open endpoints pass; everything else needs a signed-in active account (401) - reads too when
    ``reads_require_sign_in``; an endpoint mapped to a permission needs it (403); a write that is not
    mapped and not in ``signed_in_endpoints`` is refused (fail closed, 403)."""
    if not request.url.path.startswith("/api/"):
        return None
    template = route_template(request)
    if template is None:
        return None
    method = request.method.upper()
    key = f"{'GET' if method == 'HEAD' else method} {template}"
    s = load_settings()
    r = load_roles(s)
    if key in r["_open"]:
        return None
    perm = permission_for(request, key, r)
    u = current_user(request)
    if u is None:
        if perm or method in WRITE_METHODS or s.get("reads_require_sign_in", True):
            return 401, NOT_SIGNED_IN
        return None
    if perm:
        if perm in permissions_of(u.get("roles") or [], r):
            return None
        return 403, FORBIDDEN.format(what=r["permissions"].get(perm, perm))
    if method in WRITE_METHODS and key not in r["_signed_in"]:
        log.warning("Refused %s: write endpoint not mapped to a permission in %s", key, r["_source"])
        return 403, NOT_MAPPED
    return None


def has_permission(u: Optional[dict], perm: str) -> bool:
    return bool(u) and perm in permissions_of(u.get("roles") or [])


__all__ = ["AccountError", "load_settings", "load_roles", "permissions_of", "users_dir", "store", "check_email",
           "create_user", "update_user", "delete_user", "ensure_superadmin", "login", "logout", "reset_brake", "client_address", "trust_cloudflare",
           "list_users", "get_user", "public_user", "make_cookie", "read_cookie", "current_user", "me_payload",
           "set_session_cookie", "clear_session_cookie", "renew_session", "cookie_secure", "trust_proxy",
           "authorize", "permission_for", "route_template", "all_routes", "has_permission", "read_log",
           "NOT_SIGNED_IN", "NO_ACCESS"]
