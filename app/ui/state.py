"""Data access and session state for the AEGIS interface.

- Runs are read through ``aegis.pipeline.runs`` (``list_runs``, ``load_run``; docs/INTERFACES.md section 4)
  when that module is available. If it is not available yet, a small reader with the same output
  keys is used instead. If the real ``runs/`` folder has no run, the sample run in
  ``app/fixtures/sample_run/`` is shown with a clear "Sample data" banner.
- The interface never computes detection: it only reads run-folder files and calls aegis functions.
- Session state keeps the selected run and the selected role (FR-UI-11).
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import streamlit as st

from ui import PROJECT_ROOT
from ui.theme import ROLES

APP_DIR = PROJECT_ROOT / "app"
FIXTURE_ROOT = APP_DIR / "fixtures" / "sample_run"
LOG_FILE = APP_DIR / "logs" / "ui.log"

RUN_KEYS = (
    "identity", "stage1", "stage2", "stage3", "alerts", "groups", "reviews", "current_status",
    "evidence_versions", "frozen", "evaluation", "replays",
)

_K_RUN = "aegis_selected_run"
_K_ROLE = "aegis_role"
_K_REVIEWER = "aegis_reviewer_id"


# --------------------------------------------------------------------------- logging
def get_logger() -> logging.Logger:
    """Logger writing technical details to app/logs/ui.log (users only see friendly messages)."""
    log = logging.getLogger("aegis.ui")
    if not log.handlers:
        log.setLevel(logging.INFO)
        try:
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
            fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            log.addHandler(fh)
        except OSError:
            log.addHandler(logging.StreamHandler())
        log.propagate = False
    return log


# --------------------------------------------------------------------------- settings
@st.cache_resource(show_spinner=False)
def _load_settings_cached(profile_path: Optional[str]) -> tuple[Any, Any]:
    from aegis.config import load_all

    return load_all(profile_path) if profile_path else load_all()


def active_profile_path() -> Optional[str]:
    """Path of the active profile version (governance), None if governance is not available."""
    try:
        from aegis.governance.change import active_profile_path as _active

        return str(_active())
    except Exception:  # noqa: BLE001 - governance not available: default profile of the app settings
        get_logger().info("active profile not available; using the default profile")
        return None


def settings(profile_path: Optional[str] = None) -> tuple[Any, Any]:
    """(Profile, Catalogue) from aegis.config.load_all(); by default the ACTIVE profile version."""
    return _load_settings_cached(profile_path or active_profile_path())


@st.cache_resource(show_spinner=False)
def app_settings() -> Any:
    from aegis.config import load_app_settings

    return load_app_settings()


def runs_root() -> Path:
    try:
        return Path(app_settings().runs_path)
    except Exception:  # noqa: BLE001 - settings problem: fall back to the documented default
        get_logger().exception("app settings could not be read; using runs/")
        return PROJECT_ROOT / "runs"


def profile_files() -> list[Path]:
    """All profile versions in config/ (newest name last)."""
    return sorted((PROJECT_ROOT / "config").glob("profile_*.yaml"))


# --------------------------------------------------------------------------- runs module
def _runs_module():
    try:
        from aegis.pipeline import runs as runs_mod  # type: ignore

        if hasattr(runs_mod, "list_runs") and hasattr(runs_mod, "load_run"):
            return runs_mod
    except Exception:  # noqa: BLE001 - not built yet (Phase 1) or broken: use the local reader
        get_logger().info("aegis.pipeline.runs not available; using the local run reader")
    return None


def _read_json(path: Path) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        get_logger().exception("could not read %s", path)
    return None


def _read_jsonl(path: Path) -> list:
    out: list = []
    if not path.is_file():
        return out
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
    except (OSError, ValueError):
        get_logger().exception("could not read %s", path)
    return out


def _evidence_dirs(run_dir: Path) -> list[tuple[int, Path]]:
    found = []
    for p in run_dir.glob("evidence_v*"):
        if p.is_dir():
            try:
                found.append((int(p.name.split("_v", 1)[1]), p))
            except ValueError:
                continue
    return sorted(found)


def _latest_status(reviews: list[dict]) -> dict[str, str]:
    """Current status per alert = status of the highest version (FR-REV-03)."""
    best: dict[str, tuple[int, str]] = {}
    for d in reviews:
        aid = d.get("alert_id")
        v = int(d.get("version") or 0)
        if aid and (aid not in best or v >= best[aid][0]):
            best[aid] = (v, d.get("status", "New"))
    return {k: v[1] for k, v in best.items()}


def _local_load_run(run_dir: Path) -> dict:
    """Same keys as aegis.pipeline.runs.load_run (INTERFACES section 4). Missing files -> None."""
    s4 = _read_json(run_dir / "stage4_alerts.json")
    reviews = _read_jsonl(run_dir / "reviews.jsonl")
    versions = []
    for k, d in _evidence_dirs(run_dir):
        versions.append({
            "version": k,
            "completeness": _read_json(d / "completeness.json"),
            "manifest": _read_json(d / "manifest.json"),
        })
    replays = []
    for p in sorted(run_dir.glob("replay_*.json")):
        r = _read_json(p)
        if r is not None:
            replays.append(r)
    return {
        "identity": _read_json(run_dir / "run.json"),
        "stage1": _read_json(run_dir / "stage1_load.json"),
        "stage2": _read_json(run_dir / "stage2_quality.json"),
        "stage3": _read_json(run_dir / "stage3_detect.json"),
        "alerts": (s4 or {}).get("alerts") if s4 else None,
        "groups": (s4 or {}).get("groups") if s4 else None,
        "reviews": reviews,
        "current_status": _latest_status(reviews),
        "evidence_versions": versions,
        "frozen": _read_json(run_dir / "frozen.json"),
        "evaluation": _read_json(run_dir / "evaluation.json"),
        "replays": replays,
    }


def _local_list_runs(root: Path) -> list[dict]:
    rows = []
    if not root.is_dir():
        return rows
    for d in sorted(root.iterdir()):
        if not d.is_dir():
            continue
        ident = _read_json(d / "run.json")
        if not ident:
            continue
        evs = _evidence_dirs(d)
        comp = _read_json(evs[-1][1] / "completeness.json") if evs else None
        s4 = _read_json(d / "stage4_alerts.json")
        rows.append({
            "run_id": ident.get("run_id", d.name),
            "started_at": ident.get("started_at"),
            "dataset": ident.get("dataset"),
            "status": ident.get("status"),
            "completion_pct": (comp or {}).get("pct", (comp or {}).get("completion_pct")),
            "evidence_status": (comp or {}).get("status"),
            "alerts_total": len((s4 or {}).get("alerts") or []) if s4 else None,
        })
    return rows


def _folder_signature(root: Path) -> tuple:
    """Changes whenever a file of a run is added or rewritten (cache key)."""
    sig = []
    if root.is_dir():
        for d in root.iterdir():
            if d.is_dir():
                try:
                    sig.append((d.name, d.stat().st_mtime_ns, sum(1 for _ in d.iterdir())))
                except OSError:
                    continue
    return tuple(sorted(sig))


@st.cache_data(show_spinner=False, ttl=30)
def _list_runs_cached(root_str: str, signature: tuple) -> list[dict]:
    root = Path(root_str)
    mod = _runs_module()
    rows: list[dict] = []
    if mod is not None:
        try:
            rows = [dict(r) for r in (mod.list_runs(root) or [])]
        except Exception:  # noqa: BLE001
            get_logger().exception("list_runs failed for %s; using the local reader", root)
            rows = _local_list_runs(root)
    else:
        rows = _local_list_runs(root)
    for r in rows:
        r.setdefault("run_dir", str(root / str(r.get("run_id"))))
        if not r.get("run_dir"):
            r["run_dir"] = str(root / str(r.get("run_id")))
    rows.sort(key=lambda r: str(r.get("started_at") or ""), reverse=True)
    return rows


def using_sample_data() -> bool:
    """True when no real run exists yet and the sample (fixture) run is shown."""
    root = runs_root()
    return not _list_runs_cached(str(root), _folder_signature(root))


def list_runs() -> list[dict]:
    """All runs, newest first. Falls back to the sample run when runs/ is empty."""
    root = runs_root()
    rows = _list_runs_cached(str(root), _folder_signature(root))
    if rows:
        for r in rows:
            r["sample"] = False
        return rows
    rows = _list_runs_cached(str(FIXTURE_ROOT), _folder_signature(FIXTURE_ROOT))
    for r in rows:
        r["sample"] = True
    return rows


def _dir_signature(run_dir: Path) -> tuple:
    sig = []
    try:
        for p in run_dir.rglob("*"):
            if p.is_file() and p.suffix in (".json", ".jsonl"):
                st_ = p.stat()
                sig.append((str(p.relative_to(run_dir)), st_.st_mtime_ns, st_.st_size))
    except OSError:
        pass
    return tuple(sorted(sig))


@st.cache_data(show_spinner=False, ttl=60)
def _load_run_cached(run_dir_str: str, signature: tuple) -> dict:
    run_dir = Path(run_dir_str)
    mod = _runs_module()
    data = None
    if mod is not None:
        try:
            data = mod.load_run(run_dir)
        except Exception:  # noqa: BLE001
            get_logger().exception("load_run failed for %s; using the local reader", run_dir)
    if data is None:
        data = _local_load_run(run_dir)
    data = dict(data)
    for k in RUN_KEYS:
        data.setdefault(k, None)
    data["reviews"] = data.get("reviews") or []
    data["current_status"] = data.get("current_status") or _latest_status(data["reviews"])
    data["evidence_versions"] = data.get("evidence_versions") or []
    data["replays"] = data.get("replays") or []
    data["run_dir"] = str(run_dir)
    return data


def load_run(run_dir: str | Path) -> dict:
    run_dir = Path(run_dir)
    return _load_run_cached(str(run_dir), _dir_signature(run_dir))


def refresh() -> None:
    """Forget cached run data (after a run, a decision, a replay...)."""
    _list_runs_cached.clear()
    _load_run_cached.clear()
    _read_clean_cached.clear()


@st.cache_data(show_spinner=False, ttl=120)
def _read_clean_cached(path_str: str, mtime: float) -> Optional[pd.DataFrame]:
    path = Path(path_str)
    try:
        df = pd.read_csv(path, dtype={"series_id": str, "country": str, "series": str, "period": str})
        df["value"] = pd.to_numeric(df["value"], errors="coerce")
        return df
    except Exception:  # noqa: BLE001
        get_logger().exception("could not read %s", path)
        return None


def read_clean(run_dir: str | Path) -> Optional[pd.DataFrame]:
    """The cleaned dataset of the run (stage2_clean.csv) for charts; None if absent."""
    p = Path(run_dir) / "stage2_clean.csv"
    if not p.is_file():
        return None
    return _read_clean_cached(str(p), p.stat().st_mtime)


def read_run_file(run_dir: str | Path, rel: str) -> Any:
    """Read a JSON file of the run folder (None if absent)."""
    return _read_json(Path(run_dir) / rel)


def read_run_bytes(run_dir: str | Path, rel: str) -> Optional[bytes]:
    p = Path(run_dir) / rel
    try:
        return p.read_bytes() if p.is_file() else None
    except OSError:
        get_logger().exception("could not read %s", p)
        return None


def evidence_dir(run_dir: str | Path, version: int) -> Path:
    return Path(run_dir) / f"evidence_v{version}"


# --------------------------------------------------------------------------- run helpers
def an08_of(run: dict, version: Optional[int] = None) -> Optional[dict]:
    """The run-level evidence-gap alert (AN08) saved in evidence_v<k>/an08_alert.json (latest version by default)."""
    if version is None:
        ev = latest_evidence(run)
        if not ev:
            return None
        version = int(ev.get("version") or 0)
    a = _read_json(Path(run["run_dir"]) / f"evidence_v{version}" / "an08_alert.json")
    return a if isinstance(a, dict) and a.get("alert_id") else None


def alerts_of(run: dict) -> list[dict]:
    """Alerts with review_status replaced by the current status from reviews.jsonl, plus the run-level
    AN08 evidence-gap alert of the latest evidence version when there is one."""
    cur = run.get("current_status") or {}
    out = []
    for a in run.get("alerts") or []:
        a = dict(a)
        a["review_status"] = cur.get(a.get("alert_id"), a.get("review_status") or "New")
        out.append(a)
    an08 = an08_of(run) if run.get("run_dir") else None
    if an08 and an08.get("alert_id") not in {a.get("alert_id") for a in out}:
        an08 = dict(an08)
        an08["review_status"] = cur.get(an08["alert_id"], an08.get("review_status") or "New")
        out.insert(0, an08)  # shown first (no rank): the audit trail has a gap
    return out


def latest_evidence(run: dict) -> Optional[dict]:
    versions = run.get("evidence_versions") or []
    return max(versions, key=lambda v: int(v.get("version") or 0)) if versions else None


def completion_of(ev: Optional[dict]) -> tuple[Optional[float], Optional[str]]:
    if not ev:
        return None, None
    comp = ev.get("completeness") or {}
    pct = comp.get("pct", comp.get("completion_pct"))
    return (float(pct) if pct is not None else None), comp.get("status")


def checks_of(run: dict) -> list[dict]:
    """All control results of stages 1, 2 and EX-01 (for the KPI row)."""
    checks: list[dict] = []
    for key in ("stage1", "stage2"):
        part = run.get(key) or {}
        checks += [c for c in part.get("checks") or [] if isinstance(c, dict)]
    ex01 = run.get("ex01") or {}
    if isinstance(ex01, dict) and ex01.get("result"):
        checks.append({"control_id": "EX-01", **ex01})
    return checks


def is_test_run(run: dict) -> bool:
    return ((run.get("identity") or {}).get("dataset") or "") == "test"


# --------------------------------------------------------------------------- session
def get_role() -> str:
    role = st.session_state.get(_K_ROLE)
    return role if role in ROLES else ROLES[1]


def set_role(role: str) -> None:
    if role in ROLES:
        st.session_state[_K_ROLE] = role


def get_reviewer_id() -> str:
    return st.session_state.get(_K_REVIEWER, "")


def set_reviewer_id(value: str) -> None:
    st.session_state[_K_REVIEWER] = value


def get_run_id() -> Optional[str]:
    return st.session_state.get(_K_RUN)


def set_run_id(run_id: Optional[str]) -> None:
    st.session_state[_K_RUN] = run_id


def selected_run_row() -> Optional[dict]:
    """The selected run's list entry (defaults to the newest run)."""
    rows = list_runs()
    if not rows:
        return None
    rid = get_run_id()
    for r in rows:
        if r.get("run_id") == rid:
            return r
    set_run_id(rows[0].get("run_id"))
    return rows[0]


def selected_run() -> Optional[dict]:
    row = selected_run_row()
    if not row:
        return None
    data = load_run(row["run_dir"])
    data["row"] = row
    data["sample"] = bool(row.get("sample"))
    return data


@st.cache_data(show_spinner=False, ttl=300)
def dataset_meta(dataset: str) -> Optional[dict]:
    """The dataset description file (<name>_v1.meta.json): download date, rows, periods, units. No answer key."""
    try:
        return _read_json(Path(app_settings().dataset_meta(dataset)))
    except Exception:  # noqa: BLE001
        get_logger().exception("dataset meta not readable for %s", dataset)
        return None
