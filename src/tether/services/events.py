"""An in-process event bus (SDD 7.3 and 11): the watcher publishes, the server's event stream subscribes.

Publishing never blocks and never raises: a subscriber that falls behind loses events instead of slowing the scan.
"""

import queue
import threading
from dataclasses import dataclass, field
from types import TracebackType
from typing import Any

INDEX_CHANGED = "index.changed"
WATCHER_DEGRADED = "watcher.degraded"
WATCHER_RECOVERED = "watcher.recovered"
JOB_PROGRESS = "job.progress"
JOB_DONE = "job.done"
WARNING = "warning"


@dataclass(frozen=True)
class Event:
    type: str
    data: dict[str, Any] = field(default_factory=dict)


class Subscription:
    def __init__(self, bus: "EventBus", maxsize: int) -> None:
        self._bus = bus
        self.queue: queue.Queue[Event] = queue.Queue(maxsize=maxsize)
        self.dropped = 0

    def get(self, timeout: float | None = None) -> Event | None:
        """The next event, or None when none arrives within `timeout` seconds."""
        try:
            return self.queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        self._bus._remove(self)

    def __enter__(self) -> "Subscription":
        return self

    def __exit__(self, *exc: type[BaseException] | BaseException | TracebackType | None) -> None:
        self.close()


class EventBus:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscriptions: list[Subscription] = []

    @property
    def subscribers(self) -> int:
        with self._lock:
            return len(self._subscriptions)

    def subscribe(self, maxsize: int = 100) -> Subscription:
        subscription = Subscription(self, maxsize)
        with self._lock:
            self._subscriptions.append(subscription)
        return subscription

    def _remove(self, subscription: Subscription) -> None:
        with self._lock:
            if subscription in self._subscriptions:
                self._subscriptions.remove(subscription)

    def publish(self, event: Event) -> None:
        with self._lock:
            targets = list(self._subscriptions)
        for subscription in targets:
            try:
                subscription.queue.put_nowait(event)
            except queue.Full:
                subscription.dropped += 1
