"""Work the server does on its own threads: the first scan and the file watcher (SDD 11.1).

Each thread opens its own SQLite connection. `state` tells the status route and the web app whether a scan is running.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from tether.infra.logs import get_logger
from tether.services.container import Services
from tether.services.events import INDEX_CHANGED, Event
from tether.services.scanner import ScanReport
from tether.services.watcher import Watcher

log = get_logger(__name__)
STOP_TIMEOUT_S = 5.0
PROGRESS_S = 2.0
"""While the first scan runs, the screens are told this often that there is more to show."""


@dataclass
class ScanState:
    running: bool = False
    started_at: datetime | None = None
    finished_at: datetime | None = None
    sessions_read: int = 0
    failures: int = 0
    error: str | None = None
    """Set when the whole scan failed. Failures of single sessions or adapters only raise `failures`."""


class Background:
    def __init__(
        self,
        services: Services,
        *,
        watch: bool = True,
        chores: list[tuple[float, Callable[[], object]]] | None = None,
    ) -> None:
        """`chores` are small jobs repeated every N seconds on their own thread, such as deleting expired sign-ins."""
        self.services = services
        self.chores = chores or []
        self._chore_threads: list[threading.Thread] = []
        self.state = ScanState()
        self.first_scan_done = threading.Event()
        self._watch = watch
        self._scan_thread: threading.Thread | None = None
        self.watcher: Watcher | None = None
        self._stop = threading.Event()
        self._told = 0.0

    def start(self) -> None:
        if self._watch:
            self.watcher = Watcher(
                None,
                self.services.bus,
                scanner_factory=self.services.new_scanner,
                debounce_ms=1000,
            )
            self.watcher.start()
        for interval, job in self.chores:
            thread = threading.Thread(target=self._repeat, args=(interval, job), name="tether-chore", daemon=True)
            thread.start()
            self._chore_threads.append(thread)
        self._scan_thread = threading.Thread(target=self._scan, name="tether-scan", daemon=True)
        self._scan_thread.start()

    def _repeat(self, interval: float, job: Callable[[], object]) -> None:
        while not self._stop.wait(interval):
            try:
                job()
            except Exception as exc:
                log.error("chore_failed", job=getattr(job, "__name__", "job"), error=f"{type(exc).__name__}: {exc}")

    def _progress(self, report: ScanReport) -> None:
        self.state.sessions_read = report.read
        now = time.monotonic()
        if now - self._told >= PROGRESS_S:
            self._told = now
            self.services.bus.publish(
                Event(INDEX_CHANGED, {"scan": "running", "new": report.new, "changed": report.changed})
            )

    def _scan(self) -> None:
        self.state.running = True
        self.state.started_at = datetime.now(UTC)
        scanner = self.services.new_scanner()
        scanner.on_progress = self._progress
        try:
            report = scanner.scan_all()
            self.state.sessions_read = report.read
            self.state.failures = len(report.failures)
            for failure in report.failures:
                log.warning("scan_failure", where=failure.where, error=failure.error)
            log.info(
                "scan_done",
                profiles=report.profiles,
                new=report.new,
                changed=report.changed,
                removed=report.removed,
                seconds=round(report.seconds, 2),
            )
            self.services.bus.publish(
                Event(INDEX_CHANGED, {"scan": "done", "new": report.new, "changed": report.changed})
            )
        except Exception as exc:
            self.state.error = f"{type(exc).__name__}: {exc}"
            log.error("scan_crashed", error=self.state.error)
        finally:
            scanner.conn.close()
            self.state.running = False
            self.state.finished_at = datetime.now(UTC)
            self.first_scan_done.set()

    def stop(self) -> None:
        self._stop.set()
        if self.watcher is not None:
            self.watcher.stop(STOP_TIMEOUT_S)
        for thread in self._chore_threads:
            thread.join(STOP_TIMEOUT_S)
        if self._scan_thread is not None:
            self._scan_thread.join(STOP_TIMEOUT_S)
