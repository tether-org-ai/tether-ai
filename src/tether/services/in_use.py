"""Which sessions an agent is writing to right now (FR-SES-01).

This looks at the session files themselves, not at the index: a rescan can take longer than the window on a computer
with many long sessions, and an agent's process cannot be seen from inside a container.
"""

import sqlite3
import time

from tether.domain.session import SessionMeta
from tether.index import listing

IN_USE_SECONDS = 20
"""A session is in use for this long after its file last changed."""


def is_in_use(meta: SessionMeta, now: float | None = None) -> bool:
    """The session's own file changed in the last few seconds. One archived in its agent is never in use."""
    if meta.archived:
        return False
    moment = time.time() if now is None else now
    for source in meta.sources:
        if source.role != "transcript":
            continue
        if (
            source.db_row is not None
        ):  # its file changes with every other session in it, so the session's own time counts
            if moment - meta.updated_at.timestamp() < IN_USE_SECONDS:
                return True
            continue
        try:
            if moment - source.path.stat().st_mtime < IN_USE_SECONDS:
                return True
        except OSError:  # deleted since the last scan
            continue
    return False


def keys_in_use(conn: sqlite3.Connection) -> list[str]:
    """The sessions of the list that are in use, by key."""
    now = time.time()
    return [meta.key for meta in listing.active_sessions(conn) if is_in_use(meta, now)]
