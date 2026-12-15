"""Back-off for failed sign-ins (SDD 11.2.3).

Per client address: the first 5 failures cost nothing; after the 5th the address waits 30 seconds, and each further
failure doubles the wait, up to 15 minutes. Across all addresses: 50 failures within an hour block every sign-in for
15 minutes. A blocked sign-in is refused before any password is hashed, and a refused attempt does not extend the wait.
The counters live in memory, so a restart clears them; that needs access to the machine anyway.
"""

import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

FREE_FAILURES = 5
BASE_WAIT_S = 30.0
MAX_WAIT_S = 900.0
GLOBAL_LIMIT = 50
GLOBAL_WINDOW_S = 3600.0
FORGET_AFTER_S = 3600.0
MAX_ADDRESSES = 10_000


@dataclass
class _Address:
    failures: int = 0
    last_failure: float = 0.0
    blocked_until: float = 0.0


@dataclass(frozen=True)
class Failure:
    """What a failed sign-in cost its address."""

    failures: int
    wait_s: float
    global_block: bool = False


class LoginThrottle:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self._lock = threading.Lock()
        self._addresses: dict[str, _Address] = {}
        self._recent: deque[float] = deque()
        self._global_until = 0.0

    def wait_for(self, address: str) -> float:
        """Seconds this address must still wait before it may try to sign in; 0 when it may."""
        now = self.clock()
        with self._lock:
            until = max(self._global_until, self._addresses.get(address, _Address()).blocked_until)
        return max(0.0, until - now)

    def record_failure(self, address: str) -> Failure:
        now = self.clock()
        with self._lock:
            self._forget_old(now)
            entry = self._addresses.setdefault(address, _Address())
            entry.failures += 1
            entry.last_failure = now
            wait = 0.0
            if entry.failures >= FREE_FAILURES:
                wait = min(BASE_WAIT_S * 2 ** (entry.failures - FREE_FAILURES), MAX_WAIT_S)
                entry.blocked_until = now + wait
            self._recent.append(now)
            while self._recent and now - self._recent[0] >= GLOBAL_WINDOW_S:
                self._recent.popleft()
            global_block = len(self._recent) >= GLOBAL_LIMIT
            if global_block:
                self._global_until = now + MAX_WAIT_S
                self._recent.clear()  # the next block needs 50 fresh failures
            return Failure(entry.failures, wait, global_block)

    def record_success(self, address: str) -> None:
        """A correct sign-in clears that address's count (not the global one)."""
        with self._lock:
            self._addresses.pop(address, None)

    def _forget_old(self, now: float) -> None:
        """Drop addresses that have been quiet for an hour, and the oldest ones if there are too many."""
        if len(self._addresses) < MAX_ADDRESSES:
            return
        stale = [
            a for a, e in self._addresses.items() if now - e.last_failure >= FORGET_AFTER_S and e.blocked_until <= now
        ]
        for address in stale:
            del self._addresses[address]
        while len(self._addresses) >= MAX_ADDRESSES:
            del self._addresses[next(iter(self._addresses))]
