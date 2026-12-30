"""Keep the index fresh while the agents write (SDD 7.3).

File changes under a profile's folders are debounced, mapped to the profiles they belong to, and turned into a
rescan of just those profiles. Each rescan that changed something publishes `index.changed`.
"""

import stat
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import watchfiles
from watchfiles import Change

from tether.adapters.base import FileLister, LinkFollower
from tether.adapters.registry import LoadedAdapter
from tether.domain.identity import Profile
from tether.infra.logs import get_logger
from tether.services.events import INDEX_CHANGED, WATCHER_DEGRADED, WATCHER_RECOVERED, Event, EventBus
from tether.services.scanner import Scanner, ScanReport

log = get_logger(__name__)

Changes = set[tuple[Any, str]]
WatchFn = Callable[..., Iterator[Changes]]

DEBOUNCE_MS = 1000
FALLBACK_INTERVAL_S = 60.0
"""When watching is impossible, a full fingerprint scan runs this often instead."""
RETRY_INTERVAL_S = 30.0
"""After watching failed, it is tried again this often, with a new connection to the index."""
TICK_MS = 1000
"""How often the watch loop wakes with no changes, to run timers."""


@dataclass(frozen=True)
class Target:
    """A profile and the paths whose changes can alter what is indexed for it."""

    profile: Profile
    agent: str
    paths: tuple[Path, ...]
    """They need not all exist: a database's write-ahead log comes and goes."""

    def owns(self, changed: Path) -> bool:
        return any(changed == p or p in changed.parents for p in self.paths)


def targets_of(loaded: Iterable[LoadedAdapter]) -> list[Target]:
    found: list[Target] = []
    for entry in loaded:
        try:
            profiles = entry.adapter.detect()
        except Exception as exc:
            log.warning("watch_detect_failed", adapter=entry.id, error=f"{type(exc).__name__}: {exc}")
            continue
        for profile in profiles:
            paths = [profile.root]
            try:
                if isinstance(entry.adapter, FileLister):
                    paths = entry.adapter.watched_files(profile)
                paths += entry.adapter.config_sources(profile)
                if isinstance(entry.adapter, LinkFollower):  # watching a folder does not follow the links in it
                    paths += entry.adapter.linked_folders(profile)
            except Exception as exc:
                log.warning("watch_sources_failed", profile=profile.id, error=f"{type(exc).__name__}: {exc}")
            found.append(Target(profile, entry.id, tuple(dict.fromkeys(paths))))
    return found


def present(targets: Iterable[Target]) -> dict[str, int]:
    """The paths of the targets that exist. A file comes with its inode: a watch stays on the file it was put on, so
    one that was replaced has to be watched anew."""
    found: dict[str, int] = {}
    for path in sorted({p for t in targets for p in t.paths}):
        try:
            info = path.stat()
        except OSError:
            continue
        found[str(path)] = 0 if stat.S_ISDIR(info.st_mode) else info.st_ino
    return found


def route(changes: Changes, targets: list[Target]) -> set[str]:
    """The profiles a set of changed paths affects. A change in a view over another store (a Claude Desktop account's
    pointers) also affects that store's own profile, because the pointers shape its sessions."""
    affected: set[str] = set()
    for _, raw in changes:
        path = Path(raw)
        for target in targets:
            if target.owns(path):
                affected.add(target.profile.id)
                if target.profile.kind == "desktop-account":
                    affected.update(
                        t.profile.id for t in targets if t.agent == target.agent and t.profile.kind == "config-dir"
                    )
    return affected


class Watcher:
    def __init__(
        self,
        scanner: Scanner | None,
        bus: EventBus,
        *,
        scanner_factory: Callable[[], Scanner] | None = None,
        debounce_ms: int = DEBOUNCE_MS,
        fallback_interval: float = FALLBACK_INTERVAL_S,
        retry_interval: float = RETRY_INTERVAL_S,
        watch_fn: WatchFn = watchfiles.watch,
        clock: Callable[[], float] = time.monotonic,
        repair: Callable[[Exception], bool] | None = None,
    ) -> None:
        if scanner is None and scanner_factory is None:
            raise ValueError("a watcher needs a scanner or a way to make one")
        self.scanner = scanner
        self.scanner_factory = scanner_factory
        """SQLite connections belong to the thread that made them. When the watcher runs on its own thread it opens its
        own scanner (and connection) there, through this factory, and closes it when it stops."""
        self.bus = bus
        self.debounce_ms = debounce_ms
        self.fallback_interval = fallback_interval
        self.retry_interval = retry_interval
        self.watch_fn = watch_fn
        self.clock = clock
        self.repair = repair
        """Asked about every error: True when it was a damaged index that is sound again, and watching can go on."""
        self._repaired = False
        self.degraded = False
        """True while watching has failed and the watcher scans on a timer instead, until a retry works."""
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def _scanner(self, given: Scanner | None) -> Scanner:
        scanner = given or self.scanner
        if (
            scanner is None
        ):  # pragma: no cover - the constructor rules this out for a watcher that is only given a factory
            raise RuntimeError("no scanner: call run(), or pass one")
        return scanner

    # --- the work done on a batch of changes ----------------------------------------------------

    def handle(self, changes: Changes, targets: list[Target], scanner: Scanner | None = None) -> ScanReport | None:
        """Rescan the profiles `changes` touches. Returns the report, or None when nothing relevant changed."""
        affected = route(changes, targets)
        if not affected:
            return None
        return self._rescan(affected, self._scanner(scanner))

    def _rescan(self, affected: set[str], scanner: Scanner) -> ScanReport:
        report = scanner.rescan(affected)
        if report.new or report.changed or report.removed:
            self.bus.publish(
                Event(
                    INDEX_CHANGED,
                    {
                        "profiles": sorted(affected),
                        "new": report.new,
                        "changed": report.changed,
                        "removed": report.removed,
                    },
                )
            )
        return report

    def catch_up(self, scanner: Scanner) -> None:
        """Read the text of the sessions the scanner put off, once their time has come: no file change says so."""
        if due := scanner.due():
            self._rescan(due, scanner)

    def fallback(
        self,
        scanner: Scanner,
        stop: threading.Event,
        interval: float = FALLBACK_INTERVAL_S,
        retry_after: float | None = None,
    ) -> None:
        """Watching failed: scan every profile by fingerprint every `interval` seconds until stopped, or until
        `retry_after` seconds have passed, when the caller tries to watch again. A scan that fails ends it too: the
        connection may be the broken part, and the caller opens a new one."""
        deadline = None if retry_after is None else self.clock() + retry_after
        while not stop.wait(interval):
            try:
                report = scanner.scan_all()
            except Exception as exc:
                log.warning("fallback_scan_failed", error=f"{type(exc).__name__}: {exc}")
                return
            if deadline is not None and self.clock() >= deadline:
                return
            if report.new or report.changed or report.removed:
                self.bus.publish(
                    Event(
                        INDEX_CHANGED,
                        {"new": report.new, "changed": report.changed, "removed": report.removed},
                    )
                )

    # --- the loop --------------------------------------------------------------------------------

    def _degrade(self, error: Exception) -> None:
        """Watching, or the connection it needs, failed. Say so once; a retry that fails again is not news."""
        log.warning("watcher_failed", error=f"{type(error).__name__}: {error}")
        if not self.degraded:
            self.degraded = True
            self.bus.publish(Event(WATCHER_DEGRADED, {"reason": type(error).__name__}))

    def _recover(self) -> None:
        if self.degraded:
            self.degraded = False
            log.info("watcher_recovered")
            self.bus.publish(Event(WATCHER_RECOVERED, {}))

    def run(self, stop: threading.Event | None = None) -> None:
        """Watch until stopped. When watching fails, scan on a timer, and every `retry_interval` seconds open a new
        connection and watch again: one failed batch (a busy index, a dropped connection) must not leave the app
        without file watching until it is restarted."""
        stop = stop or self._stop
        while not stop.is_set():
            try:
                scanner = self.scanner_factory() if self.scanner_factory else self._scanner(None)
            except Exception as exc:
                self._degrade(exc)
                if stop.wait(self.retry_interval):
                    return
                continue
            try:
                if self._loop(scanner, stop):
                    return
                if self._repaired:
                    self._repaired = False
                    continue  # with a new connection
                self.fallback(scanner, stop, self.fallback_interval, self.retry_interval)
            finally:
                if self.scanner_factory:
                    scanner.conn.close()

    def _loop(self, scanner: Scanner, stop: threading.Event) -> bool:
        """Watch until stopped. False when watching failed and the caller should scan on a timer for a while."""
        targets = targets_of(list(scanner.registry.adapters.values()))
        roots = present(targets)
        if not roots:
            return True
        try:
            while self._watch(targets, roots, scanner, stop):
                now = present(targets)
                moved = {(Change.modified, p) for p in now.keys() | roots.keys() if now.get(p) != roots.get(p)}
                roots = now
                self.handle(moved, targets, scanner)
        except Exception as exc:
            self._repaired = self.repair is not None and self.repair(exc)
            if not self._repaired:
                self._degrade(exc)
            return False
        return True

    def _watch(self, targets: list[Target], roots: dict[str, int], scanner: Scanner, stop: threading.Event) -> bool:
        """Handle what changes in `roots`, until stopped. True when a path came, went or was replaced since."""
        for changes in self.watch_fn(
            *roots,
            debounce=self.debounce_ms,
            rust_timeout=TICK_MS,
            yield_on_timeout=True,
            stop_event=stop,
            raise_interrupt=False,
        ):
            self._recover()  # the watch yields: it works
            if changes:
                self.handle(changes, targets, scanner)
            self.catch_up(scanner)
            if present(targets) != roots:
                return True
        return False

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self.run, name="tether-watcher", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout)
