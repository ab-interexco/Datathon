"""Static checks of the React interface (docs/05_UI_REDESIGN.md §3-5; owner: qa-tester). No Node needed.

- web/dist (committed build) is complete: index.html references existing assets, the logos are there,
  and the bundle carries the B1 screen labels (build not stale);
- web/src/lib/words.ts holds every simple label of 05 §5 next to its official term;
- the Société Générale logo is the official PNG file at /logos/sg-logo.png, never redrawn.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from conftest import PROJECT_ROOT

WEB = PROJECT_ROOT / "web"
DIST = WEB / "dist"
SRC = WEB / "src"
WORDS = SRC / "lib" / "words.ts"
PUBLIC_LOGO = WEB / "public" / "logos" / "sg-logo.png"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

# 05_UI_REDESIGN §5: simple label -> official term kept in data.
LABEL_TO_OFFICIAL = {
    "Start a check": "Run",
    "Original data": "Reference dataset",
    "Validation data (known issues)": "Test dataset",
    "Things to check": "Alerts",
    "Check first": "High",
    "Check soon": "Medium",
    "For info": "Low",
    "Real problem": "Confirmed anomaly",
    "Normal movement": "Expected movement",
    "False alarm": "False positive",
    "Decide later": "Deferred",
    "Proof folder": "Evidence pack",
    "Fingerprint": "SHA-256 hash",
    "Check nothing was changed": "Verify integrity (EV-03)",
    "Run it again and compare": "Replay (EV-04)",
    "Detection validation": "Evaluation",
    "Lock the results": "Freeze",
    "Known issues found": "Recall",
    "Alerts that matched a known issue": "Precision",
    "Settings & changes": "Governance",
    "Trends over time": "Monitoring",
    "All past checks": "Runs",
    # reason codes
    "Credit and ratio don't match": "CROSS_SERIES_INCONSISTENCY",
    "Sudden jump": "POINT_SPIKE",
    "Sudden drop": "POINT_DROP",
    "Jumped and stayed": "PERSISTENT_SHIFT",
    "Unlike other countries": "PEER_DIVERGENCE",
    "Same value repeated": "STALE_SERIES",
    "A quarter is missing": "MISSING_PERIOD",
    "A value is empty": "MISSING_VALUE",
    "Same row twice": "DUPLICATE",
    "Impossible value": "OUT_OF_LIMITS",
    "Something missing in the proof": "EVIDENCE_GAP",
    # series
    "Credit": "CREDIT",
    "Credit ÷ GDP": "RATIO",
    "Credit gap": "GAP",
}
FEEDBACK_LABELS = ["Limit too strict", "Real economic event", "Data was revised", "Method limit", "Other"]
MENU_LABELS = ["Start a check", "Things to check", "You decide", "Proof folder", "Detection validation",
               "All past checks", "Reviewer timing test", "Trends over time", "Settings & changes"]

needs_dist = pytest.mark.skipif(not (DIST / "index.html").is_file(), reason="web/dist not built")


def _words() -> str:
    return WORDS.read_text(encoding="utf-8")


def _pairs(text: str) -> set[tuple[str, str]]:
    """(label, official) pairs written as {label: "...", official: "..."} (any spacing / new lines)."""
    rx = re.compile(r'label:\s*"((?:[^"\\]|\\.)*)"\s*,\s*official:\s*"((?:[^"\\]|\\.)*)"', re.S)
    return {(a.replace('\\"', '"'), b.replace('\\"', '"')) for a, b in rx.findall(text)}


def _bundle() -> str:
    return "\n".join(p.read_text(encoding="utf-8", errors="replace")
                     for p in sorted((DIST / "assets").glob("*.js")))


# --------------------------------------------------------------------------- dist
@needs_dist
def test_FR_UI_dist_index_references_existing_assets() -> None:
    html = (DIST / "index.html").read_text(encoding="utf-8")
    refs = re.findall(r'(?:src|href)="(/[^"]+)"', html)
    assert any(r.endswith(".js") for r in refs) and any(r.endswith(".css") for r in refs), refs
    for ref in refs:
        assert (DIST / ref.lstrip("/")).is_file(), f"index.html references missing file {ref}"
    assert '<div id="root"></div>' in html
    assert 'lang="en"' in html


@needs_dist
def test_FR_UI_dist_css_fonts_are_local() -> None:
    """Fonts are bundled (offline app): every url() in the CSS points to an existing local file."""
    for css in (DIST / "assets").glob("*.css"):
        text = css.read_text(encoding="utf-8")
        assert "fonts.googleapis" not in text and "http://" not in text and "https://" not in text
        for url in re.findall(r"url\(([^)]+)\)", text):
            url = url.strip("'\"")
            if url.startswith("data:"):
                continue
            assert (DIST / url.lstrip("/")).is_file() or (css.parent / url).is_file(), url


@needs_dist
def test_FR_UI_dist_bundle_has_no_external_calls() -> None:
    """NFR-07: the built app calls only its own API (no CDN, analytics or external web service)."""
    bundle = _bundle() + (DIST / "index.html").read_text(encoding="utf-8")
    urls = set(re.findall(r"https?://[A-Za-z0-9.\-]+", bundle))
    # XML namespaces and React's error-decoder link (text only, never fetched) are not calls.
    allowed = {"http://www.w3.org", "https://react.dev", "https://reactjs.org", "https://reactrouter.com"}
    bad = sorted(u for u in urls if u not in allowed)
    assert bad == [], f"external addresses in the built app: {bad}"
    # fetch() targets must be relative ("/api/...")
    assert not re.search(r"fetch\(\s*[\"'`]https?://", bundle)


@needs_dist
def test_FR_UI_dist_bundle_is_current() -> None:
    """The committed build contains the B1 menu labels and the logo address (the menu reminder box was
    removed by user request D-054)."""
    bundle = _bundle()
    for text in MENU_LABELS + ["YOUR 3 MOVES", "MORE", "/logos/sg-logo.png", "/api/runs"]:
        assert text in bundle, f"web/dist does not contain {text!r} (rebuild web/ and commit web/dist)"


# --------------------------------------------------------------------------- words.ts
def test_FR_UI_words_file_has_every_simple_label_of_05_section_5() -> None:
    text = _words()
    pairs = _pairs(text)
    missing = [lab for lab in LABEL_TO_OFFICIAL if f'"{lab}"' not in text]
    assert missing == [], f"labels missing from words.ts: {missing}"
    wrong = [(lab, off) for lab, off in LABEL_TO_OFFICIAL.items() if (lab, off) not in pairs]
    assert wrong == [], f"label not paired with its official term in words.ts: {wrong}"
    for lab in FEEDBACK_LABELS:
        assert f'"{lab}"' in text, lab


def test_D_054_reminder_box_removed_from_the_side_menu() -> None:
    """User request D-054: the side-menu reminder box is gone (the principle stays in the wording)."""
    menu = (PROJECT_ROOT / "web" / "src" / "components" / "SideMenu.tsx").read_text(encoding="utf-8")
    assert "never a proven mistake" not in menu and "something unusual to look at" not in menu
    assert 'role="note"' not in menu


def test_FR_UI_words_use_profile_codes_and_country_names() -> None:
    """Status, feedback and country codes in words.ts are the ones stored in data (profile)."""
    prof = yaml.safe_load((PROJECT_ROOT / "config" / "profile_bis_credit_v1.0.yaml")
                          .read_text(encoding="utf-8"))
    pairs = _pairs(_words())
    officials = {off for _, off in pairs}
    for status in prof["review"]["statuses"]:
        assert status in officials, f"status {status!r} not in words.ts"
    fb = dict(zip(prof["review"]["feedback_labels"], FEEDBACK_LABELS))
    for code, lab in fb.items():
        assert (lab, code) in pairs, (lab, code)
    for code, name in prof["countries"].items():
        assert (name, code) in pairs, (name, code)


def test_FR_UI_words_mapping_lives_in_one_file() -> None:
    """05 §5: the mapping is kept in ONE file; other sources must not redefine official->simple pairs."""
    offenders = []
    for f in list(SRC.rglob("*.ts")) + list(SRC.rglob("*.tsx")):
        if f == WORDS:
            continue
        txt = f.read_text(encoding="utf-8")
        if re.search(r'["\']Confirmed anomaly["\']\s*:\s*["\']Real problem', txt) or \
                re.search(r'CROSS_SERIES_INCONSISTENCY["\']?\s*:\s*\{?\s*(label:)?\s*["\']Credit and ratio', txt):
            offenders.append(f.relative_to(PROJECT_ROOT).as_posix())
    assert offenders == [], offenders


# --------------------------------------------------------------------------- SG logo
def test_FR_UI_sg_logo_is_the_official_png_not_redrawn() -> None:
    assert PUBLIC_LOGO.is_file() and PUBLIC_LOGO.read_bytes()[:8] == PNG_MAGIC
    if (DIST / "logos" / "sg-logo.png").is_file():
        assert (DIST / "logos" / "sg-logo.png").read_bytes() == PUBLIC_LOGO.read_bytes()
    refs = []
    for f in list(SRC.rglob("*.tsx")) + list(SRC.rglob("*.ts")):
        txt = f.read_text(encoding="utf-8")
        if "/logos/sg-logo.png" in txt:
            refs.append(f)
        # no SVG drawn as the SG logo (aria-label / title / id mentioning Société Générale)
        for m in re.finditer(r"<svg\b[^>]*>", txt, re.S):
            assert not re.search(r"soci[eé]t[eé]|g[eé]n[eé]rale|\bSG\b", m.group(0), re.I), \
                f"{f.name}: an inline SVG is labelled as the Société Générale logo"
        assert not re.search(r"<title>[^<]*(soci[eé]t[eé]|g[eé]n[eé]rale)", txt, re.I), f.name
    assert refs, "no component references /logos/sg-logo.png"
    logo_src = (SRC / "components" / "Logo.tsx").read_text(encoding="utf-8")
    assert re.search(r'<img\s[^>]*src="/logos/sg-logo\.png"[^>]*alt="Société Générale"', logo_src)


@needs_dist
def test_FR_UI_dist_has_no_redrawn_sg_logo() -> None:
    bundle = _bundle()
    assert "/logos/sg-logo.png" in bundle
    for m in re.finditer(r'"aria-label":"([^"]*)"', bundle):
        assert not re.search(r"soci[eé]t[eé]|g[eé]n[eé]rale", m.group(1), re.I), m.group(0)
    for svg in DIST.rglob("*.svg"):
        assert not re.search(r"soci[eé]t[eé]|g[eé]n[eé]rale", svg.read_text(encoding="utf-8"), re.I), svg
