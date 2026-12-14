"""Readable evidence report (report.html) rendered with Jinja2.

SRS: FR-EVD-06 (readable report generated automatically next to the machine-readable JSON),
NFR-09 / FR-UI-12 (plain English; an alert is a possible issue, never a confirmed error).
Technical design section 6. PDF: no pure-Python PDF library is installed in the tested
environment, so only HTML is produced; the checklist records the PDF item as excluded with that
reason (documented in docs/EVIDENCE_FIELDS.md).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
TEMPLATE_NAME = "report.html.j2"


def _fmt_num(v: Any, digits: int = 2) -> str:
    if v is None or v == "":
        return "–"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, float):
        return f"{v:,.{digits}f}"
    return str(v)


def _environment() -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=select_autoescape(["html", "j2"], default=True),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["num"] = _fmt_num
    return env


def render_report(context: dict) -> str:
    """Render report.html from a plain dict (see pack._report_context for the keys)."""
    return _environment().get_template(TEMPLATE_NAME).render(**context)


__all__ = ["render_report", "TEMPLATE_DIR", "TEMPLATE_NAME"]
