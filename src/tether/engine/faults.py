"""Fault injection (SDD 8.8): stop the engine at a named point, to prove that a crash never leaves a half-written disk.

`TETHER_FAULT=after_action:2` raises FaultInjected there; `TETHER_FAULT=after_action:2:exit` ends the process at once,
as a crash would. It does nothing unless `TETHER_DEV=1` is set too, so a release build ignores it.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager

CRASH_EXIT_CODE = 70

_trace: list[str] | None = None


class FaultInjected(RuntimeError):
    """The engine was stopped on purpose at `TETHER_FAULT`."""


@contextmanager
def trace_into(points: list[str]) -> Iterator[None]:
    """Record every point the engine passes while the block runs (tests)."""
    global _trace
    _trace = points
    try:
        yield
    finally:
        _trace = None


def hit(point: str) -> None:
    """Called by the engine at each step where a crash is simulated."""
    if _trace is not None:
        _trace.append(point)
    wanted = os.environ.get("TETHER_FAULT")
    if not wanted or os.environ.get("TETHER_DEV") != "1":
        return
    name, _, mode = wanted.rpartition(":")
    if mode not in ("raise", "exit"):
        name, mode = wanted, "raise"
    if name != point:
        return
    if mode == "exit":
        os._exit(CRASH_EXIT_CODE)
    raise FaultInjected(f"fault injected at {point}")
