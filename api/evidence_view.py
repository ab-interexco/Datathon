"""Proof folder (evidence pack) for the web API (FR-UI-06, FR-EVD-01..12, EV-01..EV-04).

Read-only views of what aegis.evidence wrote (``evidence_v<k>/completeness.json``,
``manifest.json``, ``report.html``) plus safe file serving and a zip download built in memory.
No evidence rule is computed here: completion, status, missing items, blockers and control results
are copied from completeness.json; the 10 "what's inside" components are the checklist sections
(brief Appendix B) with the counts the checklist module stored.
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any, Optional

import yaml

from aegis.pipeline import runs as aegis_runs
from aegis.pipeline.explain_fr import control_name_fr

from api.views import json_safe, read_json

PLAIN_RESULT = {"PASS": "Passed", "FAIL": "Failed", "WARN": "Warning", "NOT_RUN": "Not run yet"}


def versions_of(run_dir: Path) -> list[int]:
    return [k for k, _ in aegis_runs.evidence_dirs(Path(run_dir))]


def _section_order(run_dir: Path) -> list[str]:
    """Order of the 10 components as in the checklist saved with the run (config_snapshot)."""
    for p in sorted((Path(run_dir) / "config_snapshot").glob("evidence_checklist_*.yaml")):
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            return [s.get("id") for s in data.get("sections") or [] if isinstance(s, dict) and s.get("id")]
        except (OSError, yaml.YAMLError):
            continue
    return []


def _components(comp: dict, order: list[str]) -> list[dict]:
    sections = comp.get("sections") if isinstance(comp.get("sections"), dict) else {}
    keys = [k for k in order if k in sections] + [k for k in sections if k not in order]
    out = []
    for k in keys:
        s = sections[k] if isinstance(sections[k], dict) else {}
        denom = s.get("denominator") or 0
        missing = s.get("missing") or 0
        out.append({
            "id": k,
            "label": s.get("appendix_b") or k,
            "present": missing == 0,          # nothing required is missing in this component
            "applicable": denom > 0,          # False e.g. Review while every alert is still New
            "numerator": s.get("numerator"),
            "denominator": s.get("denominator"),
            "excluded": s.get("excluded"),
            "missing": missing,
            "pct": s.get("pct"),
        })
    return out


def evidence_payload(run_dir: Path, version: Optional[int] = None) -> Optional[dict]:
    """Body of GET /api/runs/{run_id}/evidence[?version=k]; None if that version does not exist."""
    run_dir = Path(run_dir)
    evs = dict(aegis_runs.evidence_dirs(run_dir))
    if not evs:
        return None
    k = max(evs) if version is None else version
    if k not in evs:
        return None
    d = evs[k]
    comp = read_json(d / "completeness.json")
    comp = comp if isinstance(comp, dict) else {}
    man = read_json(d / "manifest.json")
    man = man if isinstance(man, dict) else {}
    controls = comp.get("controls") if isinstance(comp.get("controls"), dict) else {}
    files = []
    for f in man.get("files") or []:
        if isinstance(f, dict):
            files.append({"path": f.get("path"), "sha256": f.get("sha256"), "bytes": f.get("size_bytes"),
                          "component": f.get("component"), "format": f.get("format"),
                          "status": f.get("status"), "created_at": f.get("created_at")})
    own = sorted(p.name for p in d.iterdir() if p.is_file()) if d.is_dir() else []
    return json_safe({
        "run_id": comp.get("run_id") or man.get("run_id") or run_dir.name,
        "version": k,
        "versions": sorted(evs),
        "latest_version": max(evs),
        "status": comp.get("status"),
        "status_reason": comp.get("status_reason"),
        "completion_pct": comp.get("pct", comp.get("completion_pct")),
        "threshold": comp.get("threshold_pct"),
        "numerator": comp.get("numerator"),
        "denominator": comp.get("denominator"),
        "excluded_count": comp.get("excluded_count"),
        "missing_count": comp.get("missing_count"),
        "missing": [{"item": m.get("label"), "reason": m.get("detail"), "item_id": m.get("item_id"),
                     "section": m.get("section"), "record": m.get("record"), "required": m.get("required")}
                    for m in comp.get("missing") or [] if isinstance(m, dict)],
        "blockers": comp.get("blockers") or [],
        "controls": {cid: {"result": c.get("result"), "plain": PLAIN_RESULT.get(c.get("result"), c.get("result")),
                           "detail": c.get("detail"), "name_fr": control_name_fr(cid)}
                     for cid, c in controls.items() if isinstance(c, dict)},
        "items": _components(comp, _section_order(run_dir)),
        "an08_alert_id": comp.get("an08_alert_id"),
        "created_at": comp.get("created_at") or man.get("created_at"),
        "trigger": comp.get("trigger") or man.get("trigger"),
        "run_status": comp.get("run_status"),
        "checklist_version": comp.get("checklist_version"),
        "manifest": {"file_count": man.get("file_count"), "hash_algorithm": man.get("hash_algorithm"),
                     "append_only_files": man.get("append_only_files"), "note": man.get("note"),
                     "files": files},
        "folder_files": [f"evidence_v{k}/{n}" for n in own],
        "report_path": f"evidence_v{k}/report.html" if (d / "report.html").is_file() else None,
        "download_path": f"evidence/{k}/download",
    })


# --------------------------------------------------------------------------- verify (EV-03)
def verify_payload(run_dir: Path, version: Optional[int]) -> dict:
    """aegis.evidence.verify.verify (read-only: it writes nothing) with local paths removed."""
    from aegis.evidence.verify import verify

    res = verify(run_dir, version)
    rd = Path(run_dir)

    def rel(p: Any) -> Any:
        try:
            return Path(p).resolve().relative_to(rd.resolve()).as_posix() if p else p
        except ValueError:
            return None

    return json_safe({
        "run_id": res.get("run_id"),
        "version": res.get("version"),
        "versions_available": res.get("versions_available"),
        "verified_at": res.get("verified_at"),
        "intact": res.get("intact"),
        "checked": res.get("checked"),
        "ok": res.get("ok"),
        "changed": res.get("changed") or [],
        "missing": res.get("missing") or [],
        "appended": res.get("appended") or [],
        "expected_missing": res.get("expected_missing") or [],
        "extra": res.get("new_files") or [],
        "files": res.get("files") or [],
        "manifest_path": rel(res.get("manifest_path")),
        "message": res.get("message"),
    })


# --------------------------------------------------------------------------- files
def safe_file(run_dir: Path, rel_path: str) -> Optional[Path]:
    """The file ``rel_path`` inside the run folder, or None (outside, missing, or a folder)."""
    root = Path(run_dir).resolve()
    if not rel_path or "\x00" in rel_path:
        return None
    try:
        p = (root / rel_path).resolve()
    except (OSError, ValueError):
        return None
    if not p.is_relative_to(root) or p == root or not p.is_file():
        return None
    return p


def evidence_zip(run_dir: Path, version: int, include_manifest_files: bool = False) -> Optional[bytes]:
    """Zip (in memory, nothing written to disk) of the folder evidence_v<version>; with
    ``include_manifest_files`` also every run file listed in its manifest (the complete pack)."""
    run_dir = Path(run_dir)
    evs = dict(aegis_runs.evidence_dirs(run_dir))
    if version not in evs:
        return None
    d = evs[version]
    prefix = f"{run_dir.name}_evidence_v{version}"
    names: list[str] = sorted(p.relative_to(run_dir).as_posix() for p in d.rglob("*") if p.is_file())
    if include_manifest_files:
        man = read_json(d / "manifest.json")
        for f in (man.get("files") if isinstance(man, dict) else None) or []:
            rel = f.get("path") if isinstance(f, dict) else None
            if rel and rel not in names and safe_file(run_dir, rel) is not None:
                names.append(rel)
        names.sort()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in names:
            zf.write(run_dir / rel, arcname=f"{prefix}/{rel}")
    return buf.getvalue()


__all__ = ["evidence_payload", "verify_payload", "safe_file", "evidence_zip", "versions_of"]
