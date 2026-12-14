"""Freeze the alerts of a run before any comparison with the error register.

SRS: FR-EVAL-01 (``aegis freeze <run_id>`` hashes stage4_alerts.json into frozen.json before any
comparison; compare refuses unfrozen runs), NFR-06 (frozen.json is written once, never changed).
Freezing does not read the register.
"""
from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional

from aegis import io_utils

FROZEN_FILE = "frozen.json"
ALERTS_FILE = "stage4_alerts.json"


class FreezeRefused(Exception):
    """The run cannot be frozen (plain message)."""


def resolve_run_dir(run_id_or_dir: str | Path) -> Path:
    p = Path(run_id_or_dir)
    if p.is_dir():
        return p.resolve()
    from aegis.context import run_dir_for

    return run_dir_for(str(run_id_or_dir))


def alert_ids_hash(alerts: list[dict]) -> str:
    """SHA-256 of the sorted alert IDs (one per line): a second fingerprint of the alert list."""
    ids = sorted(str(a.get("alert_id", "")) for a in alerts if isinstance(a, dict))
    return hashlib.sha256("\n".join(ids).encode("utf-8")).hexdigest()


def read_frozen(run_dir: Path) -> Optional[dict]:
    p = Path(run_dir) / FROZEN_FILE
    return io_utils.read_json(p) if p.is_file() else None


def freeze(run_id: str | Path, frozen_by: str = "cli") -> dict:
    """Hash the run's alerts into frozen.json (FR-EVAL-01). If the run is already frozen, nothing
    is written and the existing record is returned with ``already_frozen: True``."""
    run_dir = resolve_run_dir(run_id)
    existing = read_frozen(run_dir)
    if existing is not None:
        return {**existing, "already_frozen": True, "ok": True,
                "message": f"Run already frozen at {existing.get('frozen_at')}; nothing changed."}
    alerts_path = run_dir / ALERTS_FILE
    if not alerts_path.is_file():
        raise FreezeRefused(f"Run {run_dir.name} has no {ALERTS_FILE}: only a run that finished "
                            "detection and explanation can be frozen.")
    ident = io_utils.read_json(run_dir / "run.json") if (run_dir / "run.json").is_file() else {}
    if ident.get("status") != "COMPLETED":
        raise FreezeRefused(f"Run {run_dir.name} has status {ident.get('status')}; only a COMPLETED "
                            "run can be frozen.")
    data = io_utils.read_json(alerts_path)
    alerts = data.get("alerts", []) if isinstance(data, dict) else []
    tz = None
    try:
        from zoneinfo import ZoneInfo

        from aegis.evidence.runstate import load_run_state

        st = load_run_state(run_dir)
        tz = ZoneInfo(st.profile.review.timezone) if st.profile is not None else None
    except Exception:  # noqa: BLE001 - local time if the profile cannot be read
        tz = None
    now = datetime.now(tz) if tz else datetime.now().astimezone()
    record = {
        "run_id": ident.get("run_id", run_dir.name),
        "dataset": ident.get("dataset"),
        "frozen_at": now.isoformat(timespec="seconds"),
        "frozen_by": frozen_by,
        "file": ALERTS_FILE,
        "sha256": io_utils.sha256_file(alerts_path),
        "alert_count": len(alerts),
        "alert_ids_sha256": alert_ids_hash(alerts),
        "note": "Alerts locked before any comparison with the error register (FR-EVAL-01).",
    }
    io_utils.write_json_new(run_dir / FROZEN_FILE, record)
    return {**record, "already_frozen": False, "ok": True,
            "message": f"{len(alerts)} alerts frozen; the run can now be evaluated."}


__all__ = ["freeze", "FreezeRefused", "read_frozen", "resolve_run_dir", "alert_ids_hash"]
