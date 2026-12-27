"""Work the server does on its own threads: the first scan and the file watcher (SDD 11.1).

Each thread opens its own SQLite connection. `state` tells the status route and the web app whether a scan is running.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from tether.index import db as index_db
from tether.infra.logs import get_logger
from tether.services.container import Services
from tether.services.events import INDEX_CHANGED, Event
from tether.services.scanner import ScanReport
from tether.services.watcher import Watcher

log = get_logger(__name__)
STOP_TIMEOUT_S = 5.0
PROGRESS_S = 2.0
"""While the first scan runs, the screens are told this often that there is more to show."""
REPAIR_REST_S = 600.0
"""An index damaged again within this time is not emptied again: something keeps damaging it."""
DAMAGED_AGAIN = (
    "the search index is damaged again, soon after it was made new. Look for another copy of Tether.ai that uses the "
    "same data folder (one in Docker and one started with uvx, for example), stop it, then rebuild the index."
)


@dataclass
class ScanState:
    running: bool = False
    started_at: datetime | None = None
    finished_at: datetime | None = None
    sessions_read: int = 0
    failures: int = 0
    error: str | None = None
    """Set when the whole scan failed. Failures of single sessions or adapters only raise `failures`."""
    index_damaged: bool = False
    """The index was found damaged and is not repaired yet: `error` says why, and building it again is what helps."""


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
        self._scan_lock = threading.Lock()
        self._scanning = self._again = False
        self._repair_lock = threading.Lock()
        self._repaired_at: float | None = None

    @property
    def idle(self) -> bool:
        """No scan is running or about to."""
        return not self._scanning

    def start(self) -> None:
        if self._watch:
            self._start_watcher()
        for interval, job in self.chores:
            thread = threading.Thread(target=self._repeat, args=(interval, job), name="tether-chore", daemon=True)
            thread.start()
            self._chore_threads.append(thread)
        self.request_scan()

    def _start_watcher(self) -> None:
        self.watcher = Watcher(
            None,
            self.services.bus,
            scanner_factory=self.services.new_scanner,
            debounce_ms=1000,
            repair=self.repair,
        )
        self.watcher.start()

    def request_scan(self) -> None:
        """Scan everything on the scan thread: now, or once more when the scan that is running ends."""
        with self._scan_lock:
            if self._scanning:
                self._again = True
                return
            self._scanning = True
            self._scan_thread = threading.Thread(target=self._scan_until_done, name="tether-scan", daemon=True)
            self._scan_thread.start()

    def _scan_until_done(self) -> None:
        while True:
            self._scan()
            with self._scan_lock:
                if not self._again or self._stop.is_set():
                    self._scanning = self._again = False
                    return
                self._again = False

    def repair(self, error: Exception) -> bool:
        """When `error` came from a damaged index, empty the index and scan everything again. True when the index is
        sound again. Never raises: the threads that ask must go on."""
        if not index_db.says_damaged(error):
            return False
        try:
            return self._repair(error)
        except Exception as exc:
            if self.state.index_damaged:
                self.state.error = f"the search index is damaged and could not be repaired: {exc}"
            log.error("index_repair_failed", error=f"{type(exc).__name__}: {exc}")
            return False

    def _repair(self, error: Exception) -> bool:
        """The error may be about another database (history.db), so the index is looked at first."""
        path = self.services.data.index_db
        with self._repair_lock:  # the scan, the watcher and requests can all meet the same damage
            recent = self._repaired_at is not None and time.monotonic() - self._repaired_at < REPAIR_REST_S
            if not index_db.is_damaged(path):
                return recent  # another thread has just repaired it
            self.state.index_damaged = True
            if recent:
                self.state.error = DAMAGED_AGAIN
                log.error("index_damaged_again")
                return False
            log.warning("index_damaged", error=f"{type(error).__name__}: {error}")
            index_db.empty(path)
            self._repaired_at = time.monotonic()
            self.state.index_damaged = False
        self.request_scan()
        return True

    def rebuild_index(self) -> None:
        """The person asked for it: empty the index, sound or damaged, and scan everything again. It also works after
        `repair` gave up. Raises when the index cannot be emptied (a full disk, a folder that cannot be written)."""
        with self._repair_lock:
            log.info("index_rebuild_requested")
            index_db.empty(self.services.data.index_db)
            self._repaired_at = time.monotonic()
            self.state.error = None
            self.state.index_damaged = False
            if self.watcher is not None and self.watcher.degraded:
                # It waits on a timer after a failure. A new one watches at once, with a new connection.
                self.watcher.stop(STOP_TIMEOUT_S)
                self._start_watcher()
        self.request_scan()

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
        self.state.error = None
        self.state.index_damaged = False
        scanner = None
        try:
            scanner = self.services.new_scanner()
            scanner.on_progress = self._progress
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
            if not self.repair(exc) and self.state.error is None:
                self.state.error = f"{type(exc).__name__}: {exc}"
                log.error("scan_crashed", error=self.state.error)
        finally:
            if scanner is not None:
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
