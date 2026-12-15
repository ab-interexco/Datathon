"""Look and feel of the AEGIS interface (technical design section 9, FR-UI-12).

Colours, labels and plain-English definitions of technical terms live here so every page uses the
same words and the same colours. No thresholds or detection settings here (those are in config/).
"""
from __future__ import annotations

import html

import streamlit as st

PRIMARY = "#1F4E79"
SECONDARY_BG = "#F4F6F9"
TEXT = "#1B2430"
MUTED = "#5F6B7A"
GREEN = "#2E7D32"
RED = "#C62828"
AMBER = "#F9A825"

SEVERITY_COLOURS = {"High": "#C62828", "Medium": "#EF6C00", "Low": "#757575"}

# Review statuses (FR-REV-01): New grey, Confirmed red, Expected green, False positive blue, Deferred amber.
STATUS_COLOURS = {
    "New": "#757575",
    "Confirmed anomaly": "#C62828",
    "Expected movement": "#2E7D32",
    "False positive": "#1565C0",
    "Deferred": "#F9A825",
}

RUN_STATUS_COLOURS = {"COMPLETED": GREEN, "RUNNING": "#1565C0"}  # any FAILED_* -> red

EVIDENCE_STATUS_COLOURS = {"COMPLETE": GREEN, "INCOMPLETE": RED}

CHECK_COLOURS = {"PASS": GREEN, "WARN": "#EF6C00", "FAIL": RED}

# Method colours for charts (stacked bars, markers)
METHOD_COLOURS = {
    "M0": "#8D6E63",
    "M1": "#6A1B9A",
    "M2": "#1F4E79",
    "M3": "#00838F",
    "M4": "#EF6C00",
    "M5": "#558B2F",
    "EV": "#C62828",
}

ROLES = (
    "Production analyst",
    "Business reviewer",
    "Control owner",
    "Internal reviewer / auditor",
    "Model / data specialist",
)
DECISION_ROLE = "Business reviewer"  # FR-UI-11: only this role records decisions

ROLE_HINTS = {
    "Production analyst": "Starts runs and looks at alerts.",
    "Business reviewer": "Decides each alert and gives the reason.",
    "Control owner": "Owns thresholds and approves changes.",
    "Internal reviewer / auditor": "Opens evidence, checks hashes, replays runs.",
    "Model / data specialist": "Checks detection quality and the evaluation.",
}

DATASET_LABELS = {
    "reference": "Reference data (untouched BIS selection)",
    "test": "Test data (copy with deliberate changes)",
}

SERIES_LABELS = {
    "CREDIT": "Credit (domestic currency, bn)",
    "RATIO": "Credit-to-GDP ratio (%)",
    "GAP": "Credit-to-GDP gap (pp)",
    "EVIDENCE": "Evidence pack",
    "IMPLIED_GDP": "Implied GDP (credit / ratio)",
}

REASON_LABELS = {
    "MISSING_PERIOD": "Missing quarter",
    "MISSING_VALUE": "Missing value",
    "DUPLICATE": "Duplicate record",
    "OUT_OF_LIMITS": "Value outside plausible limits",
    "POINT_SPIKE": "Unusual rise",
    "POINT_DROP": "Unusual fall",
    "PERSISTENT_SHIFT": "Lasting change of level",
    "STALE_SERIES": "Value not refreshed",
    "PEER_DIVERGENCE": "Moves unlike peer countries",
    "UNUSUAL_COMBINATION": "Unusual mix of movements",
    "CROSS_SERIES_INCONSISTENCY": "Credit and ratio disagree",
    "EVIDENCE_GAP": "Evidence missing",
}

ALERT_BANNER = "An alert is a possible issue to review, not a confirmed error."

WHAT_IS_AN_ALERT = (
    "An **alert** is a possible issue found by a check or a method. It is never a confirmed "
    "error: a person reviews it and records a decision (confirmed, expected movement, false "
    "positive or deferred)."
)

# Plain-English definitions (NFR-09, FR-UI-12). Used as tooltips.
GLOSSARY = {
    "MAD": "Median absolute deviation: a measure of how spread out values are that is not distorted by a few extreme values.",
    "robust z-score": "How unusual a change is: its distance from the typical (median) change, divided by the typical spread (1.4826 x MAD). Higher means more unusual.",
    "score": "How unusual the observation is according to the method. An alert is raised when the score is above the threshold.",
    "threshold": "The alert limit set in the profile. Scores above it raise an alert.",
    "change-point": "A quarter where the level of a series changes and stays changed (found with the PELT method).",
    "PELT": "Pruned Exact Linear Time: a standard method that finds the quarters where a series changes level.",
    "peer divergence": "The country moved very differently from the other countries in the same quarter.",
    "implied GDP": "Credit divided by the credit-to-GDP ratio x 100. If it jumps, the two series may not agree.",
    "hash": "A SHA-256 fingerprint of a file. If one byte of the file changes, the fingerprint changes.",
    "SHA-256": "A standard fingerprint of a file. If one byte of the file changes, the fingerprint changes.",
    "manifest": "The index of all evidence files of a run, with each file's fingerprint (hash).",
    "evidence pack": "All files that show what the run did: input copy, settings, results, decisions, report, file index.",
    "completion": "Share of required evidence items present: complete items divided by applicable items.",
    "blocker": "An evidence item so important that, if missing, the pack is incomplete whatever the percentage.",
    "replay": "Running the saved run again from its saved input and settings, then checking the alerts are identical.",
    "freeze": "Saving a fingerprint of the alert list before it is compared with the answer key, so it cannot be changed afterwards.",
    "precision": "Share of alerts that point to a deliberate change in the test data (alerts matching an error / all alerts).",
    "recall": "Share of deliberate changes in the test data that were found (errors found / all errors).",
    "severity": "How urgently the alert should be reviewed: High, Medium or Low.",
    "rank": "Review order: 1 = look at first. Alerts on the same series and quarter share one rank.",
    "group": "All alerts on the same series and quarter, reviewed together.",
    "expected range": "The range of values the method considered normal for that quarter.",
    "profile": "The settings file for this use case: countries, series, thresholds, windows, retention.",
    "control catalogue": "The list of all checks, with owner, rule, threshold, severity and what happens on failure.",
    "agreement": "Share of alerts that received the same decision in both formats.",
    "median": "The middle value: half of the values are below, half above.",
}

METHOD_HELP = {
    "M0": "Data-quality rules: missing, duplicate or out-of-limits values.",
    "M1": "Simple rules: value not refreshed (stale) or credit and ratio disagreeing.",
    "M2": "Robust z-score: the quarterly change is far from the usual change. " + GLOSSARY["robust z-score"],
    "M3": "Change-point: the series moved to a new level and stayed there.",
    "M4": "Peer divergence: the country moved unlike the other countries in the same quarter.",
    "M5": "Machine learning (isolation forest): the country's movements this quarter form an unusual mix compared with its usual quarters. Switched on in profile v1.1 only.",
    "EV": "Evidence checks: something required is missing from the evidence pack.",
}


def tip(term: str) -> str:
    """Tooltip text for a technical term (empty string if unknown)."""
    return GLOSSARY.get(term, "")


def abbr(term: str, label: str | None = None) -> str:
    """HTML snippet: the term with a dotted underline and a hover definition."""
    text = html.escape(label or term)
    definition = html.escape(GLOSSARY.get(term, ""))
    if not definition:
        return text
    return f'<span class="aegis-term" title="{definition}">{text}</span>'


CSS = f"""
<style>
  .block-container {{ padding-top: 2.2rem; padding-bottom: 3rem; }}
  [data-testid="stHorizontalBlock"] + [data-testid="stHeading"], .aegis-gap {{ margin-top: 0.8rem; }}
  .aegis-purpose {{ color: {MUTED}; font-size: 1.02rem; margin-top: -0.6rem; margin-bottom: 0.8rem; }}
  .aegis-term {{ border-bottom: 1px dotted {MUTED}; cursor: help; }}
  .aegis-banner {{ background: #FFF8E1; border-left: 4px solid {AMBER}; padding: 0.55rem 0.9rem;
                   border-radius: 4px; margin: 0.2rem 0 0.9rem 0; color: {TEXT}; font-size: 0.95rem; }}
  .aegis-sample {{ background: #EDE7F6; border-left: 4px solid #5E35B1; padding: 0.45rem 0.9rem;
                   border-radius: 4px; margin-bottom: 0.6rem; color: #311B92; font-size: 0.92rem; }}
  .aegis-runbar {{ background: {SECONDARY_BG}; border: 1px solid #E1E6ED; border-radius: 6px;
                   padding: 0.45rem 0.9rem; margin-bottom: 0.8rem; font-size: 0.92rem; color: {TEXT}; }}
  .aegis-card {{ background: {SECONDARY_BG}; border: 1px solid #E1E6ED; border-radius: 8px;
                 padding: 0.8rem 1rem; height: 100%; }}
  .aegis-card .lbl {{ color: {MUTED}; font-size: 0.82rem; text-transform: uppercase; letter-spacing: .03em; }}
  .aegis-card .val {{ color: {TEXT}; font-size: 1.55rem; font-weight: 600; line-height: 1.3; }}
  .aegis-card .val.small {{ font-size: 1.0rem; line-height: 1.5; word-break: break-all; }}
  .aegis-card .sub {{ color: {MUTED}; font-size: 0.82rem; line-height: 1.9; }}
  .aegis-next {{ background: #EEF3F9; border: 1px solid #C9D6E6; border-radius: 6px; padding: 0.55rem 0.9rem;
                 margin: 1.2rem 0 0.3rem 0; color: {TEXT}; font-size: 0.95rem; }}
  .aegis-howto {{ background: {SECONDARY_BG}; border: 1px solid #E1E6ED; border-radius: 6px; padding: 0.5rem 0.8rem;
                  font-size: 0.86rem; color: {TEXT}; margin-bottom: 0.6rem; }}
  .aegis-howto td {{ padding: 0.1rem 0.6rem 0.1rem 0; border: none; vertical-align: top; }}
  .aegis-howto table {{ border: none; margin: 0.2rem 0 0 0; }}
  .aegis-fielderr {{ color: {RED}; font-size: 0.82rem; margin-top: -0.6rem; margin-bottom: 0.4rem; }}
  .aegis-chip {{ display: inline-block; padding: 0.08rem 0.55rem; border-radius: 999px; color: #fff;
                 font-size: 0.8rem; font-weight: 600; white-space: nowrap; margin-right: 0.25rem; }}
  .aegis-chip-outline {{ display: inline-block; padding: 0.05rem 0.5rem; border-radius: 999px;
                 border: 1px solid #B0BAC7; color: {TEXT}; font-size: 0.8rem; margin-right: 0.25rem; }}
  .aegis-steps {{ display: flex; gap: 0.5rem; flex-wrap: wrap; margin: 0.4rem 0 0.8rem 0; }}
  .aegis-step {{ flex: 1 1 120px; border-radius: 6px; padding: 0.5rem 0.6rem; text-align: center;
                 border: 1px solid #E1E6ED; background: #fff; font-size: 0.9rem; }}
  .aegis-step .ico {{ font-size: 1.15rem; font-weight: 700; }}
  .aegis-step.done {{ border-color: {GREEN}; background: #E8F5E9; }}
  .aegis-step.fail {{ border-color: {RED}; background: #FFEBEE; }}
  .aegis-step.run {{ border-color: #1565C0; background: #E3F2FD; }}
  .aegis-step.later {{ background: {SECONDARY_BG}; color: {MUTED}; }}
  .aegis-summary {{ background: #fff; border: 1px solid #E1E6ED; border-left: 4px solid {PRIMARY};
                    border-radius: 4px; padding: 0.7rem 0.9rem; font-size: 1.0rem; }}
  .aegis-locked {{ background: {SECONDARY_BG}; border: 1px dashed #90A4AE; border-radius: 8px;
                   padding: 1.2rem; text-align: center; color: {TEXT}; }}
  .aegis-muted {{ color: {MUTED}; font-size: 0.88rem; }}
  [data-testid="stSidebar"] .aegis-note {{ font-size: 0.85rem; color: {MUTED}; }}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def severity_colour(sev: str | None) -> str:
    return SEVERITY_COLOURS.get(sev or "", "#757575")


def status_colour(status: str | None) -> str:
    return STATUS_COLOURS.get(status or "", "#757575")


def run_status_colour(status: str | None) -> str:
    s = status or ""
    if s.startswith("FAILED"):
        return RED
    return RUN_STATUS_COLOURS.get(s, "#757575")


def series_label(series: str | None) -> str:
    return SERIES_LABELS.get(series or "", series or "")


def reason_label(code: str | None) -> str:
    return REASON_LABELS.get(code or "", code or "")
