"""Keep the index fresh while the agents write (SDD 7.3).

File changes under a profile's folders are debounced, mapped to the profiles they belong to, and turned into a
rescan of just those profiles. Each rescan that changed something publishes `index.changed`.
"""

import threading
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import watchfiles

from tether.adapters.registry import LoadedAdapter
from tether.domain.identity import Profile
from tether.infra.logs import get_logger
from tether.services.events import INDEX_CHANGED, WATCHER_DEGRADED, Event, EventBus
from tether.services.scanner import Scanner, ScanReport

log = get_logger(__name__)

Changes = set[tuple[Any, str]]
WatchFn = Callable[..., Iterator[Changes]]

DEBOUNCE_MS = 1000
LIVE_WINDOW_S = 10.0
"""A session counts as live for this long after its file was last written (SDD 7.3)."""
FALLBACK_INTERVAL_S = 60.0
"""When watching is impossible, a full fingerprint scan runs this often instead."""
TICK_MS = 1000
"""How often the watch loop wakes with no changes, to run timers."""


@dataclass(frozen=True)
class Target:
    """A profile and the paths whose changes can alter what is indexed for it."""

    profile: Profile
    agent: str
    paths: tuple[Path, ...]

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
                paths += [s for s in entry.adapter.config_sources(profile) if s.exists()]
            except Exception as exc:
                log.warning("watch_sources_failed", profile=profile.id, error=f"{type(exc).__name__}: {exc}")
            found.append(Target(profile, entry.id, tuple(dict.fromkeys(p for p in paths if p.exists()))))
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
        watch_fn: WatchFn = watchfiles.watch,
        clock: Callable[[], float] = time.monotonic,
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
        self.watch_fn = watch_fn
        self.clock = clock
        self._last_scan: dict[str, float] = {}
        self.degraded = False
        """True once watching failed and the watcher fell back to scanning on a timer."""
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
        scanner = self._scanner(scanner)
        report = scanner.rescan(affected)
        now = self.clock()
        for profile_id in affected:
            self._last_scan[profile_id] = now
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

    def clear_stale_live_flags(self, scanner: Scanner | None = None) -> ScanReport | None:
        """A session stops being live without any file changing, so nothing wakes the watcher for it. On each quiet
        tick, rescan the profiles that still have live sessions, once the live window has passed since their last
        scan."""
        scanner = self._scanner(scanner)
        now = self.clock()
        due = {
            profile_id
            for profile_id in scanner.repo.profile_ids()
            if scanner.repo.live_keys(profile_id) and now - self._last_scan.get(profile_id, 0.0) >= LIVE_WINDOW_S
        }
        if not due:
            return None
        report = scanner.rescan(due)
        for profile_id in due:
            self._last_scan[profile_id] = now
        return report

    def fallback(self, scanner: Scanner, stop: threading.Event, interval: float = FALLBACK_INTERVAL_S) -> None:
        """Watching failed: scan every profile by fingerprint every `interval` seconds until stopped."""
        while not stop.wait(interval):
            report = scanner.scan_all()
            if report.new or report.changed or report.removed:
                self.bus.publish(
                    Event(
                        INDEX_CHANGED,
                        {"new": report.new, "changed": report.changed, "removed": report.removed},
                    )
                )

    # --- the loop --------------------------------------------------------------------------------

    def run(self, stop: threading.Event | None = None) -> None:
        stop = stop or self._stop
        scanner = self.scanner_factory() if self.scanner_factory else self._scanner(None)
        try:
            self._loop(scanner, stop)
        finally:
            if self.scanner_factory:
                scanner.conn.close()

    def _loop(self, scanner: Scanner, stop: threading.Event) -> None:
        loaded = list(scanner.registry.adapters.values())
        targets = targets_of(loaded)
        roots = sorted({str(p) for t in targets for p in t.paths})
        if not roots:
            return
        try:
            for changes in self.watch_fn(
                *roots,
                debounce=self.debounce_ms,
                rust_timeout=TICK_MS,
                yield_on_timeout=True,
                stop_event=stop,
                raise_interrupt=False,
            ):
                if changes:
                    self.handle(changes, targets, scanner)
                else:
                    self.clear_stale_live_flags(scanner)
        except Exception as exc:
            log.warning("watcher_failed", error=f"{type(exc).__name__}: {exc}")
            self.degraded = True
            self.bus.publish(Event(WATCHER_DEGRADED, {"reason": type(exc).__name__}))
            self.fallback(scanner, stop, self.fallback_interval)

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
