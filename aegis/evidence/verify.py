"""EV-03 integrity re-check: recompute every hash of an evidence version against its manifest.

SRS: FR-EVD-10 (``aegis verify <run_id>`` lists changed or missing files), FR-EVD-02 (manifest
hashes), NFR-06 (append-only logs may grow; their recorded bytes must stay unchanged).
Read-only: verify never writes anything in the run folder.

Result keys (used by the CLI and the Evidence page):
    run_id, run_dir, version, versions_available, manifest_path, verified_at,
    intact (bool), checked, ok, changed [paths], missing [paths], appended [paths],
    expected_missing [paths], new_files [paths], files [{path, result, detail}], message
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

from aegis import io_utils
from aegis.evidence import manifest as mf
from aegis.evidence.runstate import EVIDENCE_PREFIX, evidence_versions


def _resolve_run_dir(run_id_or_dir: str | Path) -> Path:
    p = Path(run_id_or_dir)
    if p.is_dir():
        return p.resolve()
    from aegis.context import run_dir_for

    return run_dir_for(str(run_id_or_dir))


def verify(run_id_or_dir: str | Path, version: Optional[int] = None) -> dict:
    """Recompute SHA-256 of every file listed in ``evidence_v<version>/manifest.json`` (latest
    version when None) and compare with the recorded value (EV-03). ``intact`` is True only when no
    listed file is changed or missing. Files added to the run after the evidence was built
    (e.g. a later evidence version, a replay) are listed in ``new_files`` and do not break integrity."""
    run_dir = _resolve_run_dir(run_id_or_dir)
    versions = evidence_versions(run_dir)
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    base = {
        "run_id": run_dir.name,
        "run_dir": str(run_dir),
        "versions_available": versions,
        "verified_at": now,
        "intact": False,
        "checked": 0,
        "ok": 0,
        "changed": [],
        "missing": [],
        "appended": [],
        "expected_missing": [],
        "new_files": [],
        "files": [],
    }
    if version is None:
        with_manifest = [v for v in versions
                         if (run_dir / f"{EVIDENCE_PREFIX}{v}" / "manifest.json").is_file()]
        version = with_manifest[-1] if with_manifest else None
    if version is None:
        return {**base, "version": None, "manifest_path": None,
                "message": "No evidence manifest found for this run: integrity cannot be checked."}
    man_path = run_dir / f"{EVIDENCE_PREFIX}{version}" / "manifest.json"
    if not man_path.is_file():
        return {**base, "version": version, "manifest_path": str(man_path),
                "message": f"Evidence version {version} has no manifest.json: integrity cannot be checked."}
    try:
        manifest = io_utils.read_json(man_path)
    except (OSError, ValueError) as exc:
        return {**base, "version": version, "manifest_path": str(man_path),
                "message": f"manifest.json of evidence version {version} cannot be read: {exc}"}
    if isinstance(manifest, dict) and manifest.get("run_id"):
        base["run_id"] = manifest["run_id"]
    append_only = manifest.get("append_only_files") or []
    entries = [e for e in manifest.get("files", []) if isinstance(e, dict)]
    results = [mf.compare_entry(run_dir, e, append_only) for e in entries]

    listed = {e.get("path") for e in entries}
    own_manifest = f"{EVIDENCE_PREFIX}{version}/manifest.json"
    new_files = [rel for rel in mf.list_run_files(run_dir)
                 if rel not in listed and rel != own_manifest]

    by = {r: [x["path"] for x in results if x["result"] == r]
          for r in ("OK", "CHANGED", "MISSING", "APPENDED", "EXPECTED_MISSING", "ADDED_LATER")}
    intact = not by["CHANGED"] and not by["MISSING"]
    checked = sum(1 for e in entries if e.get("status") == mf.STATUS_OK)
    if intact:
        msg = (f"Integrity confirmed: {len(by['OK'])} of {checked} files unchanged since evidence "
               f"version {version} was built")
        msg += f"; {len(by['APPENDED'])} append-only log(s) grew without change." if by["APPENDED"] else "."
    else:
        msg = (f"Integrity problem in evidence version {version}: {len(by['CHANGED'])} file(s) changed, "
               f"{len(by['MISSING'])} file(s) missing. Never edit evidence: create a new version.")
    return {
        **base,
        "version": version,
        "manifest_path": str(man_path),
        "intact": intact,
        "checked": checked,
        "ok": len(by["OK"]),
        "changed": by["CHANGED"],
        "missing": by["MISSING"],
        "appended": by["APPENDED"],
        "expected_missing": by["EXPECTED_MISSING"] + by["ADDED_LATER"],
        "new_files": new_files,
        "files": results,
        "message": msg,
    }


__all__ = ["verify"]
