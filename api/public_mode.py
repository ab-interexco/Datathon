"""Online demo "public mode" (decisions D-063, D-064).

Switched on only by the environment variable named in config/deploy_settings_v1.1.yaml
(AEGIS_PUBLIC_MODE=1). Without it nothing here changes the app (local use stays as it is).

In public mode:
- the host check uses ``allowed_hosts`` from the settings (e.g. *.trycloudflare.com);
- V2 (D-076): reading and writing need an AEGIS account with the right role (api/accounts.py); the team
  passcode of D-064 is no longer used (POST /api/unlock and /api/lock answer 410);
- refused sign-ins (D-078) are slowed down per client address (CF-Connecting-IP / X-Forwarded-For first);
- settings changes and roll-backs are refused (they would change the server's configuration);
- the answer key folder must not be present (startup refusal), and Compare is refused when the
  answer key file is absent (checked by path only, never opened);
- security headers are added to every answer.
Secrets come from environment variables whose NAMES are in the settings, never from files.
"""
from __future__ import annotations

import base64
import fnmatch
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Optional

import yaml

from aegis.config import ConfigError, resolve_path

DEFAULT_SETTINGS = "config/deploy_settings_v1.1.yaml"  # D-080 (v1.0 kept unchanged)
ENV_SETTINGS = "AEGIS_DEPLOY_SETTINGS"
LOCKED = "Editing is locked on the online demo. Click 'Unlock editing' and type the team passcode."
SETTINGS_OFF = "Settings can only be changed on the team PC."
NO_ANSWER_CARD = "The sealed list of known issues is not on this server. Compare on the team PC."
WRONG_PASSCODE = "This passcode is not right."
NO_PASSCODE_SET = "Editing is not available on this server: no team passcode was set."
TOO_MANY = "Too many wrong passcodes. Please wait {s} seconds and try again."
BAD_HOST = "This address is not allowed for this application."

_cache: dict[str, Any] = {}
_lock = threading.Lock()
_failures: dict[str, list[float]] = {}  # client -> [failure count, blocked until]
_RANDOM_SECRET = secrets.token_bytes(32)


def load_settings() -> dict:
    """The deploy settings (cached by file modification time)."""
    path = resolve_path(os.environ.get(ENV_SETTINGS) or DEFAULT_SETTINGS)
    try:
        mtime = path.stat().st_mtime
    except OSError:
        raise ConfigError(f"The deploy settings file was not found: {path.name}.") from None
    with _lock:
        if _cache.get("key") == (str(path), mtime):
            return _cache["value"]
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"The deploy settings file {path.name} could not be read: {exc}") from None
    s = doc.get("deploy_settings") if isinstance(doc, dict) else None
    if not isinstance(s, dict):
        raise ConfigError(f"The deploy settings file {path.name} has no 'deploy_settings' section.")
    with _lock:
        _cache.update(key=(str(path), mtime), value=s)
    return s


def is_public() -> bool:
    """True only when the public-mode environment variable is "1"."""
    try:
        env = load_settings().get("public_mode_env") or "AEGIS_PUBLIC_MODE"
    except ConfigError:
        env = "AEGIS_PUBLIC_MODE"
    return os.environ.get(env, "").strip() == "1"


# --------------------------------------------------------------------------- hosts, client
_HOST_RE = re.compile(r"^(?P<name>[a-z0-9-]+(?:\.[a-z0-9-]+)*)(?::\d{1,5})?$")


def allowed_host_patterns(s: dict) -> list[str]:
    """``allowed_hosts`` of the settings + the comma-separated names of the environment variable named by
    ``allowed_hosts_env`` (default AEGIS_ALLOWED_HOSTS; D-080: the team's own domain on a server).
    Entries from the environment may be written as URLs: the scheme, path and port are dropped."""
    out = [str(p).strip().lower() for p in s.get("allowed_hosts") or [] if str(p).strip()]
    env = str(s.get("allowed_hosts_env") or "AEGIS_ALLOWED_HOSTS")
    for item in os.environ.get(env, "").split(","):
        name = item.strip().lower()
        if "://" in name:
            name = name.split("://", 1)[1]
        name = name.split("/", 1)[0].rsplit(":", 1)[0] if name.count(":") == 1 else name.split("/", 1)[0]
        if name and name not in out:
            out.append(name)
    return out


def host_allowed(host: str, s: dict) -> bool:
    """The Host header must first be a plain host name (labels of a-z, 0-9 and '-' separated by
    dots, optional :port), then match one of the allowed host patterns (defect D-19, D-080)."""
    m = _HOST_RE.match((host or "").strip().lower())
    if m is None:
        return False
    name = m.group("name")
    return any(fnmatch.fnmatchcase(name, p) for p in allowed_host_patterns(s))


def hidden_path(path: str, s: dict) -> bool:
    """API documentation pages hidden in public mode (``hidden_paths`` in the settings)."""
    return path.rstrip("/") in (s.get("hidden_paths") or [])


def client_ip(request: Any, s: dict) -> str:
    """Client address for the brake: the first configured header present, else the socket."""
    for h in s.get("client_ip_headers") or []:
        v = request.headers.get(h)
        if v:
            return v.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# --------------------------------------------------------------------------- write rules
def is_write(method: str, path: str, s: dict) -> bool:
    if method.upper() not in ("POST", "PUT", "PATCH", "DELETE") or not path.startswith("/api/"):
        return False
    return not any(fnmatch.fnmatchcase(path, p) for p in s.get("read_only_posts") or [])


def is_settings_change(method: str, path: str, s: dict) -> bool:
    return method.upper() == "POST" and path.rstrip("/") in (s.get("settings_change_paths") or [])


# --------------------------------------------------------------------------- passcode, cookie
def _secret(s: dict) -> bytes:
    v = os.environ.get(s.get("session_secret_env") or "", "")
    return v.encode("utf-8") if v else _RANDOM_SECRET


def passcode_set(s: dict) -> bool:
    return bool(os.environ.get(s.get("editor_passcode_env") or "", ""))


def passcode_ok(given: str, s: dict) -> bool:
    """Constant-time comparison with the passcode held in the environment variable."""
    want = os.environ.get(s.get("editor_passcode_env") or "", "")
    if not want:
        return False
    a = hashlib.sha256((given or "").encode("utf-8")).digest()
    b = hashlib.sha256(want.encode("utf-8")).digest()
    return hmac.compare_digest(a, b)


def make_cookie(s: dict, now: Optional[float] = None) -> tuple[str, int]:
    """(cookie value, max age in seconds): '<expiry>.<signature>' signed with the session secret."""
    max_age = int(float(s.get("session_hours") or 8) * 3600)
    exp = str(int((now or time.time()) + max_age))
    sig = hmac.new(_secret(s), exp.encode("ascii"), hashlib.sha256).digest()
    return f"{exp}.{base64.urlsafe_b64encode(sig).decode('ascii').rstrip('=')}", max_age


def cookie_valid(value: Optional[str], s: dict, now: Optional[float] = None) -> bool:
    if not value or "." not in value:
        return False
    exp, sig = value.split(".", 1)
    if not exp.isdigit() or int(exp) < (now or time.time()):
        return False
    want = base64.urlsafe_b64encode(hmac.new(_secret(s), exp.encode("ascii"), hashlib.sha256).digest())
    return hmac.compare_digest(want.decode("ascii").rstrip("="), sig)


def can_edit(request: Any, s: dict) -> bool:
    if not s.get("writes_require_passcode", True):
        return True
    return cookie_valid(request.cookies.get(s.get("cookie_name") or "aegis_editor"), s)


# --------------------------------------------------------------------------- brute-force brake
_ALL = "__all_clients__"  # second, global counter: forged client headers cannot avoid the brake


def blocked_for(client: str, s: dict, now: Optional[float] = None, scope: str = "") -> int:
    """Seconds this client (or everybody, after too many failures overall) must still wait.
    ``scope`` keeps separate counters (e.g. "identity:" for the email sign-in)."""
    now = now or time.time()
    with _lock:
        waits = [rec[1] - now for rec in (_failures.get(scope + client), _failures.get(scope + _ALL))
                 if rec and rec[1] > now]
    return int(max(waits)) + 1 if waits else 0


def note_failure(client: str, s: dict, now: Optional[float] = None, scope: str = "") -> int:
    """Count a wrong passcode for the client and overall; returns the wait in seconds if a limit is
    now reached, else 0."""
    now = now or time.time()
    wait_s = int(s.get("brake_wait_seconds") or 60)
    limits = ((scope + client, int(s.get("brake_max_failures") or 5)),
              (scope + _ALL, int(s.get("brake_global_max_failures") or 20)))
    hit = 0
    with _lock:
        for key, limit in limits:
            rec = _failures.setdefault(key, [0, 0.0])
            rec[0] += 1
            if rec[0] >= limit:
                rec[0] = 0
                rec[1] = now + wait_s
                if key == scope + client:
                    hit = wait_s
    return hit


def note_success(client: str) -> None:
    with _lock:
        _failures.pop(client, None)


# --------------------------------------------------------------------------- answer key
def forbidden_folders_present(s: dict) -> list[str]:
    """Configured folders (the answer key) that exist in this deployed copy."""
    return [str(f) for f in s.get("forbidden_folders") or [] if resolve_path(str(f)).exists()]


def answer_card_present() -> bool:
    """Whether the answer key file named in the matching-rule settings exists (path only, never
    opened; the path comes from the configuration, not from this code)."""
    try:
        from aegis.config import load_app_settings

        doc = yaml.safe_load(load_app_settings().matching_rule_path.read_text(encoding="utf-8")) or {}
        reg = (doc.get("register") or {}).get("path")
        return bool(reg) and resolve_path(str(reg)).is_file()
    except Exception:  # noqa: BLE001
        return False


def session_payload(request: Any) -> dict:
    """Body of GET /api/session. V2 (D-076): the team passcode is replaced by accounts and roles:
    ``can_edit`` = signed in with at least one permission; ``passcode_set`` is always null; plus
    ``signed_in``, ``email``, ``roles``, ``permissions``, ``is_superadmin``, ``sign_in_note`` (D-078)."""
    from api import accounts

    u = accounts.current_user(request)
    me = accounts.me_payload(u) if u else {"signed_in": False, "email": None, "roles": [], "permissions": [],
                                           "is_superadmin": False, "can_manage_users": False}
    try:
        note = accounts.load_settings().get("sign_in_note")
    except ConfigError:
        note = None
    base = {"can_edit": bool(me["permissions"]), "passcode_set": None, "compare_available": answer_card_present(),
            "signed_in": me["signed_in"], "email": me["email"], "roles": me["roles"],
            "permissions": me["permissions"], "is_superadmin": me["is_superadmin"], "sign_in_note": note}
    if not is_public():
        return {"public_mode": False, "banner": None, "settings_changes_enabled": True, **base}
    s = load_settings()
    return {"public_mode": True, "banner": s.get("banner_text"),
            "settings_changes_enabled": bool(s.get("settings_changes_enabled_online")), **base}


__all__ = ["load_settings", "is_public", "host_allowed", "client_ip", "is_write", "is_settings_change",
           "passcode_ok", "passcode_set", "hidden_path", "make_cookie", "cookie_valid", "can_edit", "blocked_for",
           "note_failure", "note_success", "forbidden_folders_present", "answer_card_present",
           "session_payload", "LOCKED", "SETTINGS_OFF", "NO_ANSWER_CARD", "WRONG_PASSCODE", "TOO_MANY",
           "BAD_HOST", "NO_PASSCODE_SET"]
