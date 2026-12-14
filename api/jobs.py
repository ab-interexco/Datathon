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
        if self.run_id or self.first_clock is None:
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

    def view(self) -> dict:
        """Body of GET /api/jobs/{job_id}. Never raises."""
        run_id = self.find_run_id()
        stages = None
        if run_id:
            try:
                stages = views.job_stages(self.runs_root / run_id, running=self.status == RUNNING)
            except Exception:  # noqa: BLE001 - polling must never fail
                stages = None
        if stages is None:
            stages = views.empty_stages(starting=self.status == RUNNING)
        return views.json_safe({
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

    def start_run(self, request: Any, *, runs_root: Path, tz: str) -> Job:
        """Start ``aegis.pipeline.runner.run(request)`` in a background thread. Raises JobBusy."""
        job = Job("run", request.dataset, request.run_by, runs_root, tz)
        try:
            job.existing = {p.name for p in runs_root.iterdir() if p.is_dir()}
        except OSError:
            job.existing = set()
        with self._lock:
            if any(j.status == RUNNING for j in self._jobs.values()):
                raise JobBusy()
            self._jobs[job.job_id] = job
        threading.Thread(target=self._run, args=(job, request), name=job.job_id, daemon=True).start()
        return job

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


registry = JobRegistry()

__all__ = ["Job", "JobBusy", "JobRegistry", "registry", "RUNNING", "FAILED_START"]
