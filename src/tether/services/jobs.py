"""The job runner (SDD 11.4): long work that reports progress instead of holding a request open.

Reads (index scans, exports, checks) share a pool of four workers. Writes go through one worker, so two writes never
run at once. A job goes `queued`, `running`, then `done` or `failed`; a failure is captured on the job, never raised
into the pool. Jobs live in memory and the oldest finished ones are forgotten after `KEEP` jobs.
"""

import contextlib
import itertools
import secrets
import threading
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from tether.infra.logs import get_logger
from tether.services.events import JOB_DONE, JOB_PROGRESS, Event, EventBus

log = get_logger(__name__)

READ_WORKERS = 4
KEEP = 200
JobStatus = Literal["queued", "running", "done", "failed"]


@dataclass
class Job:
    id: str
    kind: str
    write: bool = False
    status: JobStatus = "queued"
    progress: float = 0.0
    message: str = ""
    result: Any = None
    error: str | None = None
    error_code: str | None = None
    """A stable code when the failure has one (PlanRefused, WriteFailed), so clients branch on it, not on wording."""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime | None = None

    @property
    def finished(self) -> bool:
        return self.status in ("done", "failed")


class JobContext:
    """What a job function receives: a way to report how far it got."""

    def __init__(self, runner: "JobRunner", job: Job) -> None:
        self._runner, self._job = runner, job

    @property
    def job_id(self) -> str:
        return self._job.id

    def progress(self, fraction: float, message: str | None = None) -> None:
        self._runner._progress(self._job, fraction, message)


JobFunction = Callable[[JobContext], Any]


class JobRunner:
    def __init__(self, bus: EventBus | None = None, *, read_workers: int = READ_WORKERS) -> None:
        self._bus = bus
        self._lock = threading.Lock()
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._reads = ThreadPoolExecutor(max_workers=read_workers, thread_name_prefix="tether-job-read")
        self._writes = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tether-job-write")
        self._futures: dict[str, Future[None]] = {}
        self._count = itertools.count(1)
        self._closed = False

    def submit(self, kind: str, function: JobFunction, *, write: bool = False) -> Job:
        """Queue `function` and return its job at once. `write=True` runs it on the single write worker."""
        with self._lock:
            if self._closed:
                raise RuntimeError("the job runner is stopped")
            job = Job(id=f"{next(self._count)}-{secrets.token_hex(4)}", kind=kind, write=write)
            self._jobs[job.id] = job
            self._forget_old()
            pool = self._writes if write else self._reads
            self._futures[job.id] = pool.submit(self._run, job, function)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def wait(self, job_id: str, timeout: float | None = None) -> Job | None:
        """Block until the job is finished (for tests and the CLI). Returns it, or None if it is unknown."""
        with self._lock:
            future = self._futures.get(job_id)
        if future is not None:
            with contextlib.suppress(TimeoutError):
                future.result(timeout)
        return self.get(job_id)

    def shutdown(self, wait: bool = True) -> None:
        with self._lock:
            self._closed = True
        self._reads.shutdown(wait=wait, cancel_futures=True)
        self._writes.shutdown(wait=wait, cancel_futures=True)

    # --- inside the workers ----------------------------------------------------------------------

    def _run(self, job: Job, function: JobFunction) -> None:
        with self._lock:
            job.status = "running"
        self._publish(JOB_PROGRESS, job)
        try:
            result = function(JobContext(self, job))
        except Exception as exc:
            log.error("job_failed", job=job.id, kind=job.kind, error=f"{type(exc).__name__}: {exc}")
            with self._lock:
                code = getattr(exc, "code", None)
                job.error_code = code if isinstance(code, str) else None
                job.status = "failed"
                job.error = str(exc) if job.error_code else f"{type(exc).__name__}: {exc}"
                job.finished_at = datetime.now(UTC)
        else:
            with self._lock:
                job.status, job.result, job.progress = "done", result, 1.0
                job.finished_at = datetime.now(UTC)
        self._publish(JOB_DONE, job)

    def _progress(self, job: Job, fraction: float, message: str | None) -> None:
        with self._lock:
            job.progress = min(1.0, max(0.0, fraction))
            if message is not None:
                job.message = message
        self._publish(JOB_PROGRESS, job)

    def _forget_old(self) -> None:
        """Called with the lock held: drop the oldest finished jobs beyond `KEEP`."""
        if len(self._jobs) <= KEEP:
            return
        for job_id in [j.id for j in self._jobs.values() if j.finished][: len(self._jobs) - KEEP]:
            del self._jobs[job_id]
            self._futures.pop(job_id, None)

    def _publish(self, kind: str, job: Job) -> None:
        if self._bus is not None:
            self._bus.publish(
                Event(
                    kind,
                    {
                        "id": job.id,
                        "kind": job.kind,
                        "status": job.status,
                        "progress": job.progress,
                        "message": job.message,
                    },
                )
            )
