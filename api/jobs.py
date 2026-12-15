"""Background jobs for long actions of the web API (docs/05_UI_REDESIGN.md §3 "Long actions").

B2: start a check = ``aegis.pipeline.runner.run(RunRequest(...))`` in a background thread, exactly as
the CLI and the classic interface call it (NFR-02). The API answers at once with a job id; the
interface polls ``GET /api/jobs/{job_id}`` and shows the 6 steps live from the run folder's
execution log (FR-EVD-12), so the person sees progress (FR-UI-01).

No business logic here: the job only starts the existing runner and reads files it writes.
One job at a time (a second start is refused with 409). Jobs live in memory: after a server
restart their ids are unknown (the runs themselves stay in the runs folder).

How the run ID is learnt before the run ends (no change to aegis): the runner accepts an injectable
clock ``now_fn``. The API passes the normal clock (same time, so same behaviour) and records the first
time it is asked - that is the run start used in the run ID ``RUN-YYYYMMDD-HHMMSS-<dataset>-<hex>``
(aegis.context.make_run_id). The new folder with that prefix, absent before the job, is the run.
"""
from __future__ import annotations

import re
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

from api import views

RUNNING = "RUNNING"
FAILED_START = "FAILED_START"  # the runner refused before creating a run folder (rare: checked upfront)
REFUSED = "REFUSED"  # replay refused by aegis (ReplayRefused), message verbatim


class JobBusy(Exception):
    """Another job is still running."""


class Job:
    def __init__(self, kind: str, dataset: str, run_by: str, runs_root: Path, tz: str) -> None:
        self.job_id = f"JOB-{uuid.uuid4().hex[:12]}"
        self.kind = kind
        self.dataset = dataset
        self.run_by = run_by
        self.runs_root = runs_root
        self.tz = tz
        self.status = RUNNING
        self.run_id: Optional[str] = None
        self.result: Optional[dict] = None
        self.message = "The check has started."
        self.created_at = datetime.now().astimezone().isoformat(timespec="seconds")
        self.ended_at: Optional[str] = None
        self.first_clock: Optional[datetime] = None
        self.existing: set[str] = set()
        self.replay_of: Optional[str] = None  # replay jobs: the original run ID
        self.lock = threading.Lock()

    # injectable clock for the runner: identical time, first call remembered (see module doc)
    def clock(self) -> datetime:
        now = datetime.now().astimezone()
        with self.lock:
            if self.first_clock is None:
                self.first_clock = now
        return now

    def find_run_id(self) -> Optional[str]:
        """Run ID of this job's run folder, once it exists (cheap: one directory listing)."""
        if self.run_id:
            return self.run_id
        if self.replay_of:
            return self._find_replay_run()
        if self.first_clock is None:
            return self.run_id
        started = self.first_clock.astimezone(ZoneInfo(self.tz))
        safe = re.sub(r"[^A-Za-z0-9_]", "_", self.dataset) or "dataset"
        prefix = f"RUN-{started:%Y%m%d-%H%M%S}-{safe}-"
        try:
            hits = sorted(p.name for p in self.runs_root.iterdir()
                          if p.is_dir() and p.name.startswith(prefix) and p.name not in self.existing)
        except OSError:
            return None
        if len(hits) == 1:
            self.run_id = hits[0]
        elif len(hits) > 1:  # another program started a run in the same second: check run_by
            for name in hits:
                ident = views.read_json(self.runs_root / name / "run.json")
                if isinstance(ident, dict) and ident.get("run_by") == self.run_by:
                    self.run_id = name
                    break
        return self.run_id

    def _find_replay_run(self) -> Optional[str]:
        """Replay: aegis.evidence.replay creates the new run itself (no clock can be passed), so the
        new run folder is the one absent before the job whose run.json says replay_of = original."""
        try:
            new = sorted(p.name for p in self.runs_root.iterdir()
                         if p.is_dir() and p.name.startswith("RUN-") and p.name not in self.existing)
        except OSError:
            return None
        for name in new:
            ident = views.read_json(self.runs_root / name / "run.json")
            if isinstance(ident, dict) and ident.get("replay_of") == self.replay_of:
                self.run_id = name
                break
        return self.run_id

    def view(self) -> dict:
        """Body of GET /api/jobs/{job_id}. Never raises."""
        run_id = self.find_run_id()
        stages = None
        if run_id:
            try:
                stages = views.job_stages(self.runs_root / run_id, running=self.status == RUNNING)
            except Exception:  # noqa: BLE001 - polling must never fail
                stages = None
        if stages is None and self.kind != "change":
            stages = views.empty_stages(starting=self.status == RUNNING)
        extra = {"replay_of": self.replay_of} if self.kind == "replay" else {}  # B2 run-job keys unchanged
        return views.json_safe(extra | {
            "job_id": self.job_id,
            "kind": self.kind,
            "status": self.status,
            "dataset": self.dataset,
            "run_by": self.run_by,
            "run_id": run_id,
            "created_at": self.created_at,
            "ended_at": self.ended_at,
            "stages": stages,
            "result": self.result,
            "message": self.message,
        })


class JobRegistry:
    """In-memory jobs; at most one running at a time."""

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def get(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(job_id)

    def all(self) -> list[Job]:
        with self._lock:
            return list(self._jobs.values())

    def running(self) -> Optional[Job]:
        with self._lock:
            return next((j for j in self._jobs.values() if j.status == RUNNING), None)

    def _register(self, job: Job) -> None:
        try:
            job.existing = {p.name for p in job.runs_root.iterdir() if p.is_dir()}
        except OSError:
            job.existing = set()
        with self._lock:
            if any(j.status == RUNNING for j in self._jobs.values()):
                raise JobBusy()
            self._jobs[job.job_id] = job

    def start_run(self, request: Any, *, runs_root: Path, tz: str) -> Job:
        """Start ``aegis.pipeline.runner.run(request)`` in a background thread. Raises JobBusy."""
        job = Job("run", request.dataset, request.run_by, runs_root, tz)
        self._register(job)
        threading.Thread(target=self._run, args=(job, request), name=job.job_id, daemon=True).start()
        return job

    def start_replay(self, run_dir: Path, run_by: str, dataset: str, tz: str) -> Job:
        """Start ``aegis.evidence.replay.replay(run_dir, run_by)`` (EV-04) in a background thread.
        The replay run is created next to the original (aegis behaviour). Raises JobBusy."""
        job = Job("replay", dataset, run_by, Path(run_dir).parent, tz)
        job.replay_of = Path(run_dir).name
        job.message = "The check is being run again to compare the results."
        self._register(job)
        threading.Thread(target=self._replay, args=(job, Path(run_dir)), name=job.job_id,
                         daemon=True).start()
        return job

    def start_change(self, kwargs: dict, *, runs_root: Path) -> Job:
        """Start aegis.governance.change.request_change(**kwargs) in a background thread: it creates
        the new profile version and runs the non-regression check (two runs). Raises JobBusy."""
        job = Job("change", "", kwargs.get("requested_by") or "", runs_root, "UTC")
        job.message = "The settings change is being checked (two test runs)."
        self._register(job)
        threading.Thread(target=self._change, args=(job, dict(kwargs)), name=job.job_id,
                         daemon=True).start()
        return job

    @staticmethod
    def _change(job: Job, kwargs: dict) -> None:
        import importlib

        from api.more_view import CHANGE_FIELD_HINTS, field_for

        mod = importlib.import_module("aegis.governance.change")
        try:
            rec = mod.request_change(**kwargs)
            job.result = views.json_safe(rec)
            job.message = rec.get("message") or "The settings change is recorded."
            job.status = "COMPLETED"
        except mod.ChangeRefused as exc:
            job.result = {"fields": [{"field": field_for(str(exc), CHANGE_FIELD_HINTS), "message": str(exc)}]}
            job.message = str(exc)
            job.status = REFUSED
        except Exception as exc:  # noqa: BLE001
            views.log.exception("Job %s: settings change failed", job.job_id)
            job.message = f"The settings change could not be completed: {exc}"
            job.status = "FAILED"
        finally:
            job.ended_at = datetime.now().astimezone().isoformat(timespec="seconds")
            _persist_soon()

    @staticmethod
    def _replay(job: Job, run_dir: Path) -> None:
        from aegis.evidence.replay import ReplayRefused, replay

        try:
            rec = replay(run_dir, run_by=job.run_by)
            job.run_id = rec.get("replay_run_id") or job.run_id
            job.result = views.json_safe({
                "original_run_id": rec.get("original_run_id"),
                "replay_run_id": rec.get("replay_run_id"),
                "identical": rec.get("identical"),
                "ids_identical": rec.get("ids_identical"),
                "ok": rec.get("ok"),
                "replay_status": rec.get("replay_status"),
                "alerts_compared": rec.get("alerts_original"),
                "alerts_original": rec.get("alerts_original"),
                "alerts_replay": rec.get("alerts_replay"),
                "max_score_diff": rec.get("max_score_diff"),
                "tolerance": rec.get("tolerance"),
                "only_in_original": rec.get("only_in_original"),
                "only_in_replay": rec.get("only_in_replay"),
                "scores_over_tolerance": rec.get("scores_over_tolerance"),
                "same_input": rec.get("same_input"),
                "replayed_at": rec.get("replayed_at"),
                "file": rec.get("file"),
                "message": rec.get("message"),
            })
            job.message = rec.get("message") or "The replay is finished."
            job.status = "COMPLETED"
        except ReplayRefused as exc:
            job.message = str(exc)
            job.status = REFUSED
        except Exception as exc:  # noqa: BLE001
            views.log.exception("Job %s: replay failed", job.job_id)
            job.find_run_id()
            job.message = f"The replay could not be completed: {exc}"
            job.status = "FAILED"
        finally:
            job.ended_at = datetime.now().astimezone().isoformat(timespec="seconds")
            _persist_soon()

    @staticmethod
    def _run(job: Job, request: Any) -> None:
        from aegis.pipeline.runner import run

        try:
            res = run(request, now_fn=job.clock)
            data = res.model_dump(mode="json")
            data.pop("run_dir", None)  # local folder path: not sent to the browser
            job.run_id = data.get("run_id") or job.run_id
            job.result = data
            job.message = data.get("message") or ("The check is finished." if data.get("status") ==
                                                   "COMPLETED" else "The check stopped early.")
            job.status = data.get("status") or "COMPLETED"
        except Exception as exc:  # noqa: BLE001 - runner refused before a run folder existed
            views.log.exception("Job %s could not start the run", job.job_id)
            job.find_run_id()
            job.message = f"The check could not start: {exc}"
            job.status = FAILED_START
        finally:
            job.ended_at = datetime.now().astimezone().isoformat(timespec="seconds")
            _persist_soon()


def _persist_soon() -> None:
    """D-083: a job wrote files (run, replay, settings change): wake the storage sync (no-op when off)."""
    try:
        from api import persist

        persist.flush()
    except Exception:  # noqa: BLE001 - persistence never breaks a job
        views.log.exception("Persistence could not be woken")


registry = JobRegistry()

__all__ = ["Job", "JobBusy", "JobRegistry", "registry", "RUNNING", "FAILED_START", "REFUSED"]
