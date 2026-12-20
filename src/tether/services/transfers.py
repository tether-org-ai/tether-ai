"""Which session a transfer made from which (SDD 9.2, FR-SES-11). The rows live in history.db, so an index rebuild does
not lose them; sending the same session again finds the session it made last time and updates that one."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from tether.domain.operations import Operation


@dataclass(frozen=True)
class Earlier:
    """The session an earlier transfer made, and the fingerprint of its transcript when Tether.ai wrote it."""

    target_key: str
    content_hash: str


def record(conn: sqlite3.Connection, operation: Operation, now: datetime) -> None:
    """Remember what a `transfer` plan just wrote. The plan carries the facts."""
    facts = operation.plan.provenance
    needed = ("source_key", "target_profile_id", "target_key", "content_hash")
    if operation.plan.kind != "transfer" or operation.status != "applied" or any(k not in facts for k in needed):
        return
    conn.execute(
        "INSERT OR REPLACE INTO transfers (operation_id, source_key, target_profile_id, target_key, content_hash,"
        " transferred_at) VALUES (?, ?, ?, ?, ?, ?)",
        (
            operation.id,
            facts["source_key"],
            facts["target_profile_id"],
            facts["target_key"],
            facts["content_hash"],
            now.isoformat(),
        ),
    )
    conn.commit()


def forget(conn: sqlite3.Connection, operation_id: str) -> None:
    """An undone transfer is no longer one: the one before it, if any, is the answer again."""
    conn.execute("DELETE FROM transfers WHERE operation_id = ?", (operation_id,))
    conn.commit()


def previous(conn: sqlite3.Connection, source_key: str, target_profile_id: str) -> Earlier | None:
    """The session the newest applied transfer of `source_key` to this profile made."""
    row = conn.execute(
        "SELECT target_key, content_hash FROM transfers WHERE source_key = ? AND target_profile_id = ?"
        " ORDER BY transferred_at DESC, rowid DESC LIMIT 1",
        (source_key, target_profile_id),
    ).fetchone()
    return None if row is None else Earlier(target_key=str(row[0]), content_hash=str(row[1]))
