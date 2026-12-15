"""Sign-in by email: the person's identity for every record they make (user request, D-065).

V2 (D-076/D-078): the identity is now the signed-in AEGIS account (api/accounts.py: only people an administrator
added, active, with roles). This module keeps the email pattern, the masking of other people's addresses
in public mode and the cookie secret; ``current()`` reads the account session.

IDENTIFICATION, NOT PROOF OF IDENTITY: the person types an email address; there is no password and no
email is sent. The address goes into the existing person fields of aegis (reviewer_id, run_by,
closed_by, requested_by, approved_by, set_by, frozen_by, uploaded_by, timing-test reviewer); any
value sent by the client for those fields is ignored (same pattern as D-050).

The cookie is signed with the same secret mechanism as the editing cookie of the online demo
(api.public_mode: AEGIS_SESSION_SECRET, else a random secret per start). HttpOnly, SameSite=Strict,
and Secure in public mode. In public mode, other people's addresses are masked in every API answer
and download (the signed-in person sees their own in full). Settings: config/identity_settings_v1.0.yaml.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import os
import re
import threading
import time
import zipfile
from typing import Any, Optional

import yaml

from aegis.config import ConfigError, resolve_path

DEFAULT_SETTINGS = "config/identity_settings_v1.0.yaml"
ENV_SETTINGS = "AEGIS_IDENTITY_SETTINGS"
BAD_EMAIL = "Please type a valid email address, for example name@company.com."
NOT_SIGNED_IN = "Please sign in first: type your email address on the sign-in page."  # V2 (D-078)
TOO_MANY = "Too many attempts. Please wait {s} seconds and try again."
_PURPOSE = b"aegis-identity|"  # domain separation from the editing cookie

_cache: dict[str, Any] = {}
_lock = threading.Lock()


def load_settings() -> dict:
    """The identity settings (cached by file modification time)."""
    path = resolve_path(os.environ.get(ENV_SETTINGS) or DEFAULT_SETTINGS)
    try:
        mtime = path.stat().st_mtime
    except OSError:
        raise ConfigError(f"The identity settings file was not found: {path.name}.") from None
    with _lock:
        if _cache.get("key") == (str(path), mtime):
            return _cache["value"]
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"The identity settings file {path.name} could not be read: {exc}") from None
    s = doc.get("identity_settings") if isinstance(doc, dict) else None
    if not isinstance(s, dict):
        raise ConfigError(f"The identity settings file {path.name} has no 'identity_settings' section.")
    missing = [k for k in ("email_pattern", "max_length", "cookie_name", "max_age_hours") if k not in s]
    if missing:
        raise ConfigError(f"The identity settings file {path.name} is missing: {', '.join(missing)}.")
    s = dict(s)
    # one pattern for both (defect D-21): an address that can be signed in with is always found and masked
    s["_email_re"] = re.compile(str(s["email_pattern"]))
    s["_find_re"] = re.compile(str(s["email_pattern"]), re.IGNORECASE)
    with _lock:
        _cache.update(key=(str(path), mtime), value=s)
    return s


# --------------------------------------------------------------------------- email
def normalise(email: Any) -> str:
    return str(email or "").strip().lower()


def valid_email(email: str, s: dict) -> bool:
    return 0 < len(email) <= int(s["max_length"]) and s["_email_re"].fullmatch(email) is not None


# --------------------------------------------------------------------------- cookie
def _secret() -> bytes:
    from api import public_mode

    try:
        ps = public_mode.load_settings()
    except ConfigError:
        ps = {}
    return public_mode._secret(ps)  # same mechanism as the editing cookie


def _sign(email: str, exp: str) -> str:
    mac = hmac.new(_secret(), _PURPOSE + email.encode("utf-8") + b"|" + exp.encode("ascii"), hashlib.sha256)
    return base64.urlsafe_b64encode(mac.digest()).decode("ascii").rstrip("=")


def make_cookie(email: str, s: dict, now: Optional[float] = None) -> tuple[str, int]:
    """(cookie value, max age seconds): '<base64 email>.<expiry>.<signature>'."""
    max_age = int(float(s["max_age_hours"]) * 3600)
    exp = str(int((now or time.time()) + max_age))
    enc = base64.urlsafe_b64encode(email.encode("utf-8")).decode("ascii").rstrip("=")
    return f"{enc}.{exp}.{_sign(email, exp)}", max_age


def read_cookie(value: Optional[str], s: dict, now: Optional[float] = None) -> Optional[str]:
    """The signed-in email, or None (missing, tampered, expired, invalid)."""
    if not value or value.count(".") != 2:
        return None
    enc, exp, sig = value.split(".")
    if not exp.isdigit() or int(exp) < (now or time.time()):
        return None
    try:
        email = base64.urlsafe_b64decode(enc + "=" * (-len(enc) % 4)).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None
    if not hmac.compare_digest(_sign(email, exp), sig):
        return None
    return email if valid_email(email, s) else None


def current(request: Any) -> Optional[str]:
    """Email of the person signed in on this request, or None.

    V2 (D-076): the person is the signed-in, active AEGIS account (api.accounts: email + password,
    session cookie). The email-only cookie of D-065 is no longer accepted."""
    from api import accounts

    u = accounts.current_user(request)
    return u["email"] if u else None


# --------------------------------------------------------------------------- masking (public mode)
def mask_email(email: str, s: dict) -> str:
    local, _, domain = email.partition("@")
    keep = int(s.get("mask_keep_chars", 1))
    return f"{local[:keep]}{s.get('mask_text', '***')}@{domain}"


def mask_text(text: str, s: dict, own: Optional[str]) -> str:
    own = (own or "").lower()

    def repl(m: re.Match) -> str:
        found = m.group(0)
        return found if own and found.lower() == own else mask_email(found, s)

    return s["_find_re"].sub(repl, text)


def mask_bytes(data: bytes, content_type: str, s: dict, own: Optional[str]) -> bytes:
    """Mask the addresses in an answer body (JSON / text / CSV / HTML / ZIP members)."""
    ct = (content_type or "").lower()
    if ct.startswith("application/zip"):
        return _mask_zip(data, s, own)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    return mask_text(text, s, own).encode("utf-8")


def _mask_zip(data: bytes, s: dict, own: Optional[str]) -> bytes:
    suffixes = tuple(str(x).lower() for x in s.get("mask_zip_member_suffixes") or [])
    try:
        src = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return data
    out = io.BytesIO()
    with src, zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            body = src.read(info)
            if info.filename.lower().endswith(suffixes):
                try:
                    body = mask_text(body.decode("utf-8"), s, own).encode("utf-8")
                except UnicodeDecodeError:
                    pass
            dst.writestr(info, body)
    return out.getvalue()


def should_mask(content_type: str, s: dict) -> bool:
    ct = (content_type or "").lower()
    return bool(s.get("mask_in_public_mode", True)) and any(
        ct.startswith(str(p).lower()) for p in s.get("mask_content_types") or [])


__all__ = ["load_settings", "normalise", "valid_email", "make_cookie", "read_cookie", "current",
           "mask_email", "mask_text", "mask_bytes", "should_mask", "BAD_EMAIL", "NOT_SIGNED_IN", "TOO_MANY"]
