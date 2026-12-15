"""Back-off for failed sign-ins (SDD 11.2.3).

Per client address: the first 5 failures cost nothing; after the 5th the address waits 30 seconds, and each further
failure doubles the wait, up to 15 minutes. Across all remote addresses: 50 failures within an hour block every remote
sign-in for 15 minutes. The counters live in memory, so a restart clears them; that needs access to the machine anyway.

Admission is atomic. `begin` checks the limits and reserves a slot under one lock, so a burst of parallel requests
cannot all pass the check before any failure is recorded: while an address is in back-off only one attempt may be in
flight, before that at most as many as it has free failures left, and in-flight attempts count towards the global
limit. Every `begin` must be followed by exactly one of `fail`, `succeed` or `abandon`.

Addresses are grouped so the limits cannot be dodged cheaply: an IPv6 address counts as its /64 network, and an
IPv4-mapped IPv6 address as the IPv4 address. Loopback is exempt from the global block (distributed guessing cannot
come from it, and a person at this machine should not be locked out by strangers), but its own failures still back it
off and do not count towards the global limit.
"""

import ipaddress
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
IN_FLIGHT_WAIT_S = 1.0
"""What a refused attempt is told to wait when the only reason is that other attempts are still being checked."""


def group_of(address: str) -> tuple[str, bool]:
    """(the key the limits use, whether it is loopback) for a client address."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address, False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        else:
            network = ipaddress.ip_network(f"{ip}/64", strict=False)
            return str(network), ip.is_loopback
    return str(ip), ip.is_loopback


@dataclass
class _Address:
    failures: int = 0
    pending: int = 0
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
        self._pending_remote = 0
        self._global_until = 0.0

    def wait_for(self, address: str) -> float:
        """Seconds this address must still wait before it may try to sign in; 0 when it may. Reserves nothing."""
        key, loopback = group_of(address)
        now = self.clock()
        with self._lock:
            return self._wait(key, loopback, now)

    def begin(self, address: str) -> float:
        """Ask to try a sign-in. Returns 0 and reserves a slot, or the seconds to wait (nothing is reserved then)."""
        key, loopback = group_of(address)
        now = self.clock()
        with self._lock:
            wait = self._wait(key, loopback, now)
            if wait > 0:
                return wait
            entry = self._addresses.get(key)
            if entry is None:
                self._make_room(now)
                entry = self._addresses.setdefault(key, _Address())
            in_back_off = entry.failures >= FREE_FAILURES
            if (entry.pending >= 1) if in_back_off else (entry.failures + entry.pending >= FREE_FAILURES):
                return IN_FLIGHT_WAIT_S
            if not loopback and len(self._recent) + self._pending_remote >= GLOBAL_LIMIT:
                return IN_FLIGHT_WAIT_S
            entry.pending += 1
            if not loopback:
                self._pending_remote += 1
            return 0.0

    def fail(self, address: str) -> Failure:
        """The attempt `begin` admitted had the wrong credentials."""
        key, loopback = group_of(address)
        now = self.clock()
        with self._lock:
            entry = self._release(key, loopback)
            entry.failures += 1
            entry.last_failure = now
            wait = 0.0
            if entry.failures >= FREE_FAILURES:
                wait = min(BASE_WAIT_S * 2 ** (entry.failures - FREE_FAILURES), MAX_WAIT_S)
                entry.blocked_until = now + wait
            global_block = False
            if not loopback:
                self._recent.append(now)
                while self._recent and now - self._recent[0] >= GLOBAL_WINDOW_S:
                    self._recent.popleft()
                if len(self._recent) >= GLOBAL_LIMIT:
                    global_block = True
                    self._global_until = now + MAX_WAIT_S
                    self._recent.clear()  # the next block needs 50 fresh failures
            return Failure(entry.failures, wait, global_block)

    def succeed(self, address: str) -> None:
        """The attempt was correct: that address starts counting again from zero (the global count stays)."""
        key, loopback = group_of(address)
        with self._lock:
            self._release(key, loopback)
            entry = self._addresses.get(key)
            if entry is not None and entry.pending == 0:
                del self._addresses[key]
            elif entry is not None:
                entry.failures, entry.blocked_until = 0, 0.0

    def abandon(self, address: str) -> None:
        """The attempt ended without an answer (an error of ours): give the slot back, count nothing."""
        key, loopback = group_of(address)
        with self._lock:
            self._release(key, loopback)

    # --- internals (the lock is held) --------------------------------------------------------------------------

    def _wait(self, key: str, loopback: bool, now: float) -> float:
        entry = self._addresses.get(key)
        until = entry.blocked_until if entry else 0.0
        if not loopback:
            until = max(until, self._global_until)
        return max(0.0, until - now)

    def _release(self, key: str, loopback: bool) -> _Address:
        entry = self._addresses.setdefault(key, _Address())
        if entry.pending > 0:
            entry.pending -= 1
            if not loopback:
                self._pending_remote -= 1
        return entry

    def _make_room(self, now: float) -> None:
        """Drop addresses that have been quiet for an hour, and the oldest ones if the table is still full."""
        if len(self._addresses) < MAX_ADDRESSES:
            return
        stale = [
            key
            for key, entry in self._addresses.items()
            if entry.pending == 0 and now - entry.last_failure >= FORGET_AFTER_S and entry.blocked_until <= now
        ]
        for key in stale:
            del self._addresses[key]
        for key in [k for k, e in self._addresses.items() if e.pending == 0]:
            if len(self._addresses) < MAX_ADDRESSES:
                break
            del self._addresses[key]
