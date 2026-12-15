"""Sign-in helper for the browser smokes (D-065: every page needs a signed-in email).

Usage, right after ``ctx = browser.new_context(...)``::

    from signin_helper import sign_in
    sign_in(ctx, base, "qa.smoke@example.com")

The cookie is set on the browser context, so every page of that context is signed in. After this,
forms show "Recorded as <email>" instead of the name fields (#run-by, #f-reviewer_id, #closed-by,
#replay-by, #<id>-by, #rt-who, #chg-by, #chg-approved, #rb-by), and the server records the email.
"""
from __future__ import annotations


def sign_in(ctx, base: str, email: str) -> str:
    """Sign the browser context in with ``email`` (POST /api/identity); returns the stored email."""
    res = ctx.request.post(base.rstrip("/") + "/api/identity", data={"email": email})
    if not res.ok:
        raise RuntimeError(f"Sign-in failed ({res.status}): {res.text()[:200]}")
    return res.json().get("email") or email
