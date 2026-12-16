import threading
import time
from collections.abc import Iterator

import pytest

from tether.services.events import JOB_DONE, JOB_PROGRESS, EventBus
from tether.services.jobs import KEEP, JobContext, JobRunner


@pytest.fixture
def runner() -> Iterator[JobRunner]:
    pool = JobRunner(EventBus())
    yield pool
    pool.shutdown()


def test_a_job_goes_from_queued_to_running_to_done_with_its_result(runner: JobRunner) -> None:
    gate, started = threading.Event(), threading.Event()

    def work(ctx: JobContext) -> str:
        started.set()
        gate.wait(5)
        ctx.progress(0.5, "halfway")
        return "answer"

    job = runner.submit("scan", work)
    assert started.wait(5)
    assert runner.get(job.id).status == "running"  # type: ignore[union-attr]
    gate.set()
    finished = runner.wait(job.id, 5)
    assert finished is not None
    assert (finished.status, finished.result, finished.progress, finished.error) == ("done", "answer", 1.0, None)
    assert finished.message == "halfway"
    assert finished.finished_at is not None


def test_a_failure_is_captured_on_the_job_and_the_runner_keeps_working(runner: JobRunner) -> None:
    def boom(ctx: JobContext) -> None:
        raise ValueError("no good")

    failed = runner.wait(runner.submit("export", boom).id, 5)
    assert failed is not None
    assert (failed.status, failed.error) == ("failed", "ValueError: no good")
    ok = runner.wait(runner.submit("export", lambda ctx: 1).id, 5)
    assert ok is not None
    assert ok.status == "done"


def test_progress_is_kept_between_zero_and_one(runner: JobRunner) -> None:
    seen: list[float] = []

    def work(ctx: JobContext) -> None:
        ctx.progress(7)
        seen.append(runner.get(ctx.job_id).progress)  # type: ignore[union-attr]
        ctx.progress(-3)
        seen.append(runner.get(ctx.job_id).progress)  # type: ignore[union-attr]

    runner.wait(runner.submit("x", work).id, 5)
    assert seen == [1.0, 0.0]


def test_reads_run_in_parallel_up_to_the_pool_size(runner: JobRunner) -> None:
    barrier = threading.Barrier(4, timeout=5)  # four jobs must be inside at the same time
    jobs = [runner.submit("read", lambda ctx: barrier.wait()) for _ in range(4)]
    assert all(runner.wait(j.id, 10).status == "done" for j in jobs)  # type: ignore[union-attr]


def test_writes_never_run_at_the_same_time(runner: JobRunner) -> None:
    inside, overlap = 0, []
    lock = threading.Lock()

    def write(ctx: JobContext) -> None:
        nonlocal inside
        with lock:
            inside += 1
            overlap.append(inside)
        time.sleep(0.05)
        with lock:
            inside -= 1

    jobs = [runner.submit("write", write, write=True) for _ in range(4)]
    for job in jobs:
        runner.wait(job.id, 10)
    assert max(overlap) == 1


def test_progress_and_done_events_reach_the_bus() -> None:
    bus = EventBus()
    pool = JobRunner(bus)
    try:
        with bus.subscribe() as events:
            job = pool.submit("scan", lambda ctx: ctx.progress(0.25, "reading"))
            pool.wait(job.id, 5)
            kinds = []
            while (event := events.get(0.2)) is not None:
                kinds.append((event.type, event.data["id"]))
        assert kinds[0] == (JOB_PROGRESS, job.id)
        assert kinds[-1] == (JOB_DONE, job.id)
    finally:
        pool.shutdown()


def test_only_the_newest_finished_jobs_are_remembered(runner: JobRunner) -> None:
    first = runner.submit("x", lambda ctx: None)
    runner.wait(first.id, 5)
    for _ in range(KEEP + 5):
        runner.wait(runner.submit("x", lambda ctx: None).id, 5)
    assert runner.get(first.id) is None


def test_an_unknown_job_is_none_and_a_stopped_runner_refuses_work() -> None:
    pool = JobRunner()
    assert pool.get("nope") is None
    assert pool.wait("nope") is None
    pool.shutdown()
    with pytest.raises(RuntimeError):
        pool.submit("x", lambda ctx: None)
