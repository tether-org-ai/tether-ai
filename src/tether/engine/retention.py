"""Retention (SDD 8.7, FR-SAFE-08): snapshots are kept for `retention_days` and up to `retention_gb` in all.

The history stays when a snapshot goes; only the undo of that change is lost. The snapshot of an operation that is
still applying, or that failed and needs a person to look at it, is never deleted.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from tether.engine.journal import Journal
from tether.engine.snapshot import SnapshotStore

GIGABYTE = 1024**3


@dataclass(frozen=True)
class Removed:
    op_id: str
    size: int
    reason: Literal["age", "size"]


def collect(journal: Journal, snapshots: SnapshotStore, *, now: datetime, days: int, gb: float) -> list[Removed]:
    """Delete snapshots older than `days`, then the oldest ones until the total is under `gb` gigabytes."""
    protected = journal.protected_ids()
    sizes = {op_id: snapshots.size(op_id) for op_id in snapshots.ids()}
    taken = {op_id: snapshots.created_at(op_id) for op_id in sizes}
    removed: list[Removed] = []

    def remove(op_id: str, reason: Literal["age", "size"]) -> None:
        snapshots.delete(op_id)
        removed.append(Removed(op_id, sizes.pop(op_id), reason))

    for op_id in sorted(sizes, key=lambda i: taken[i]):
        if op_id not in protected and now - taken[op_id] > timedelta(days=days):
            remove(op_id, "age")
    for op_id in sorted(sizes, key=lambda i: taken[i]):
        if sum(sizes.values()) <= gb * GIGABYTE:
            break
        if op_id not in protected:
            remove(op_id, "size")
    return removed
