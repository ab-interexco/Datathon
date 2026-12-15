"""Security QA of the email sign-in (D-065, D-069; docs/API.md §12). Owner: qa-tester.

Runs ``tests/identity_probe.py`` in a subprocess inside a scratch ``git archive HEAD`` copy made WITHOUT
data/sealed, once in public mode (AEGIS_PUBLIC_MODE=1, QA passcode + secret) and once in local mode.
The real runs/, config/ and governance/ are never written.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "tests" / "browser"))
from b6_smoke import archive_head  # noqa: E402

PY = sys.executable
NOT_SIGNED_IN = "Please sign in with your email first."
LOCKED = "Editing is locked on the online demo. Click 'Unlock editing' and type the team passcode."


def _run(mode: str) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix=f"qa_identity_{mode}_"))
    try:
        root = archive_head(tmp, "v1")  # V1 regression: passcode + D-065 identity design (V2 public mode: tests/test_v2_qa.py, browser/online_smoke.py)
        assert not (root / "data" / "sealed").exists()
        probe = tmp / "scripts" / "identity_probe.py"
        probe.parent.mkdir()
        shutil.copy2(PROJECT_ROOT / "tests" / "identity_probe.py", probe)
        env = {k: v for k, v in os.environ.items() if not k.startswith("AEGIS_")}
        env.update(PYTHONPATH=str(root), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        if mode == "public":
            env.update(AEGIS_PUBLIC_MODE="1", AEGIS_EDITOR_PASSCODE="qa-Id-" + secrets.token_hex(8),
                       AEGIS_SESSION_SECRET="qa-sec-" + secrets.token_hex(16))
        out = tmp / "out.json"
        r = subprocess.run([PY, str(probe), mode, str(out)], cwd=root, env=env, capture_output=True, text=True,
                           encoding="utf-8", timeout=900)
        assert r.returncode == 0, f"{r.stdout[-2000:]}\n{r.stderr[-4000:]}"
        return json.loads(out.read_text(encoding="utf-8"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope="module")
def pub():
    return _run("public")


@pytest.fixture(scope="module")
def loc():
    return _run("local")


def test_D065_unusual_addresses_recorded_as_signed_in_email(pub) -> None:
    accepted = {k: v for k, v in pub["signin"].items() if v[0] == 200}
    assert {"plain", "plus", "upper"} <= set(accepted)
    # D-21 fix: only plain ASCII work emails are accepted; the others get the 422 sign-in message
    refused = {k for k, v in pub["signin"].items() if v[0] == 422}
    assert {"apostrophe", "umlaut", "idn", "underscore", "ampersand", "xss", "quote"} <= refused, pub["signin"]
    assert all(v[2] == 201 for v in accepted.values()), accepted
    assert "spoofed-name" not in pub["stored_reviewers"]  # client person fields ignored (D-069)
    assert "victim.upper@interexco.fr" in pub["stored_reviewers"]  # lower case
    assert pub["close"] == 200


ORDINARY = ("anna.victim", "victim+tag", "victim.upper")  # addresses the masking pattern fully understands


def test_D065_masking_ordinary_addresses_public(pub) -> None:
    """Ordinary addresses never reach an observer in full: JSON, CSV, run files, ZIP members (no Range)."""
    assert pub["observer_responses"] > 40
    bad = [x for x in pub["leaks"] if not x.startswith("RANGE") and any(o in x for o in ORDINARY)]
    assert bad == [], "\n".join(bad[:10])


def test_D065_D20_masking_byte_ranges_public(pub) -> None:
    assert pub["ranges"] and all(v == 206 or v == 200 for v in pub["ranges"].values())
    bad = [x for x in pub["leaks"] if x.startswith("RANGE")]
    assert bad == [], "\n".join(bad[:10])


def test_D065_D21_masking_unusual_addresses_public(pub) -> None:
    bad = [x for x in pub["leaks"] if not x.startswith("RANGE")]
    assert bad == [], "\n".join(bad[:10])


def test_D065_own_address_in_full_others_masked(pub) -> None:
    assert pub["own_in_full"] is True and pub["others_masked_for_victim"] is True


def test_D065_email_injection_escaped_in_evidence(pub, loc) -> None:
    for rep in (pub, loc):
        if rep["signin"]["xss"][0] == 200:  # the address is accepted: it must never be live HTML
            assert rep["raw_img_tag_in_html"] == [], rep["raw_img_tag_in_html"]


def test_D065_identity_cookie_tampering(pub, loc) -> None:
    for rep, write_refused in ((pub, (401, NOT_SIGNED_IN)), (loc, (401, NOT_SIGNED_IN))):
        cookies = dict(rep["cookies"])
        good = cookies.pop("good (control)")
        assert good[0] is True and good[1] != 401
        if "identity cookie in editing slot" in cookies:
            assert cookies.pop("identity cookie in editing slot")[1] == 401
        for label, (signed_in, status, detail) in cookies.items():
            assert signed_in is False and (status, detail) == write_refused, (rep["mode"], label, status, detail)
        assert rep["sign_out"][0] == 200 and rep["after_sign_out"] == {"signed_in": False, "email": None}


def test_D065_identity_brake_public(pub) -> None:
    assert pub["brake_client"] == [422, 422, 422, 422, 429, 429]
    assert pub["brake_valid_while_blocked"] == 429 and pub["brake_other_client"] == 200
    assert pub["brake_unlock_separate"] == 200  # separate counter from the passcode brake
    assert pub["brake_global"][:19] == [422] * 19 and pub["brake_global_new_client"] == 429


def test_D065_lock_before_sign_in_public(pub) -> None:
    assert pub["write_no_unlock_no_signin"] == LOCKED
    assert pub["write_unlock_no_signin"] == NOT_SIGNED_IN
    assert pub["write_signin_no_unlock"] == LOCKED


def test_D065_local_mode_sign_in_required_cookie_not_secure(loc) -> None:
    assert loc["local_write_no_signin"] == [401, NOT_SIGNED_IN]
    sc = loc["local_set_cookie"].lower()
    assert "httponly" in sc and "samesite=strict" in sc and "max-age=43200" in sc and "secure" not in sc
