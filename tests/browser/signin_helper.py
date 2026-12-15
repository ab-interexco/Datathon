"""Sign-in helper for the browser smokes (D-065: every page needs a signed-in email).

Usage, right after ``ctx = browser.new_context(...)``::

    from signin_helper import sign_in
    sign_in(ctx, base, "qa.smoke@example.com")

The cookie is set on the browser context, so every page of that context is signed in. After this,
forms show "Recorded as <email>" instead of the name fields (#run-by, #f-reviewer_id, #closed-by,
#replay-by, #<id>-by, #rt-who, #chg-by, #chg-approved, #rb-by), and the server records the email.

Direct API calls of the smokes (urllib) use ``api_cookie(base)`` (owner: qa-tester).
"""
from __future__ import annotations

import json
import urllib.request
from urllib.parse import urlsplit

API_EMAIL = "qa.api@example.com"
_cookies: dict[tuple[str, str], str] = {}


def sign_in(ctx, base: str, email: str) -> str:
    """Sign the browser context in with ``email`` (POST /api/identity); returns the stored email."""
    res = ctx.request.post(base.rstrip("/") + "/api/identity", data={"email": email})
    if not res.ok:
        raise RuntimeError(f"Sign-in failed ({res.status}): {res.text()[:200]}")
    return res.json().get("email") or email


def api_cookie(url: str, email: str = API_EMAIL) -> str:
    """'Cookie' header value of a sign-in for the server of ``url`` (cached per server and email)."""
    parts = urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    key = (base, email)
    if key not in _cookies:
        req = urllib.request.Request(base + "/api/identity", data=json.dumps({"email": email}).encode("utf-8"),
                                     method="POST", headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=30) as r:
            cookies = [v.split(";", 1)[0] for k, v in r.headers.items() if k.lower() == "set-cookie"]
        _cookies[key] = "; ".join(c for c in cookies if c.startswith("aegis_identity="))
    return _cookies[key]
