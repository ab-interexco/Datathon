"""Sign-in helper for the browser smokes (V2 accounts D-076/D-078; falls back to the D-065 email sign-in).

Usage, right after ``ctx = browser.new_context(...)``::

    from signin_helper import sign_in
    sign_in(ctx, base, "qa.smoke@example.com")                  # every role except admin
    sign_in(ctx, base, "qa.viewer@example.com", roles=["viewer"])

The cookie is set on the browser context, so every page of that context is signed in. After this,
forms show "Recorded as <email>" instead of the name fields, and the server records the email.
Direct API calls of the smokes (urllib) use ``api_cookie(url)`` (owner: qa-tester).

V2 accounts - how the smokes get a test account in their SCRATCH copy, never the real users/ folder:
importing this module (b1_smoke imports it at the top, before any server starts) sets
AEGIS_USERS_DIR to a fresh temporary folder and AEGIS_ACCOUNTS_SETTINGS to a scratch copy of the
accounts settings that also allows the test domains (unless they are already set, e.g. by pytest).
Servers started afterwards inherit both, so ``sign_in`` creates or updates the account directly in that
scratch users folder (api.accounts of this working tree), like an administrator adding the person, then
signs in by email (POST /api/auth/login, D-078). A server running older code (no accounts, e.g. a git
archive of v1) is signed in the D-065 way (POST /api/identity).
"""
from __future__ import annotations

import atexit
import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

PROJECT_ROOT = Path(__file__).resolve().parents[2]
API_EMAIL = "qa.api@example.com"
TEST_DOMAINS = ["example.com", "interexco.fr"]
DEFAULT_ROLES = ["viewer", "reviewer", "analyst", "approver"]
_cookies: dict[tuple[str, str], str] = {}


def _prepare_env() -> None:
    """Scratch users folder + scratch accounts settings for this process and the servers it starts."""
    if os.environ.get("AEGIS_USERS_DIR") and os.environ.get("AEGIS_ACCOUNTS_SETTINGS"):
        return
    import yaml

    root = Path(tempfile.mkdtemp(prefix="qa_smoke_accounts_"))
    atexit.register(shutil.rmtree, root, True)
    src = PROJECT_ROOT / "config" / "accounts_settings_v1.1.yaml"      # default since D-088
    if not src.is_file():
        src = PROJECT_ROOT / "config" / "accounts_settings_v1.0.yaml"
    if not src.is_file():
        return
    data = yaml.safe_load(src.read_text(encoding="utf-8"))
    s = data["accounts_settings"]
    s["allowed_domains"] = list(s["allowed_domains"]) + [d for d in TEST_DOMAINS if d not in s["allowed_domains"]]
    s["users_dir"] = (root / "users").as_posix()
    scratch = root / "accounts_settings_smoke.yaml"
    scratch.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    os.environ.setdefault("AEGIS_USERS_DIR", str(root / "users"))
    os.environ.setdefault("AEGIS_ACCOUNTS_SETTINGS", str(scratch))


_prepare_env()


def ensure_account(email: str, roles: list[str] | None = None) -> str:
    """Create or update the test account (exactly ``roles``, active) in the scratch users folder named by
    AEGIS_USERS_DIR. Returns the email in lower case."""
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    from api import accounts

    email = email.strip().lower()
    roles = list(roles if roles is not None else DEFAULT_ROLES)
    u = accounts.get_user(email)
    if u is None:
        accounts.create_user(email, roles, None)
        return email
    if not u.get("active"):
        accounts.update_user(email, None, active=True)
    if sorted(u.get("roles") or []) != sorted(roles):
        accounts.update_user(email, None, roles=roles)
    return email


def sign_in(ctx, base: str, email: str, roles: list[str] | None = None) -> str:
    """Sign the browser context in by email (POST /api/auth/login; D-065 POST /api/identity on older
    code)."""
    base = base.rstrip("/")
    email = ensure_account(email, roles)
    res = ctx.request.post(base + "/api/auth/login", data={"email": email})
    if res.status in (404, 405):  # older code without accounts
        res = ctx.request.post(base + "/api/identity", data={"email": email})
    if not res.ok:
        raise RuntimeError(f"Sign-in failed ({res.status}): {res.text()[:200]}")
    return res.json().get("email") or email


def _post(url: str, body: dict) -> tuple[int, list[str]]:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=30) as r:
            return r.status, [v.split(";", 1)[0] for k, v in r.headers.items() if k.lower() == "set-cookie"]
    except urllib.error.HTTPError as e:
        return e.code, []


def api_cookie(url: str, email: str = API_EMAIL, roles: list[str] | None = None) -> str:
    """'Cookie' header value of a sign-in for the server of ``url`` (cached per server and email)."""
    parts = urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    key = (base, email)
    if key not in _cookies:
        email = ensure_account(email, roles)
        status, cookies = _post(base + "/api/auth/login", {"email": email})
        if status in (404, 405):  # older code without accounts
            status, cookies = _post(base + "/api/identity", {"email": email})
        if status != 200:
            raise RuntimeError(f"API sign-in failed ({status}) for {email}")
        _cookies[key] = "; ".join(c for c in cookies if c.startswith(("aegis_session=", "aegis_identity=")))
    return _cookies[key]
