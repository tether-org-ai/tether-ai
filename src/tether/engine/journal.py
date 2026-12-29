"""The journal of every change, in history.db (SDD 8.5).

An operation starts as `applying` and ends as `applied`, `rolled_back` or `failed`; an applied one may later be
marked `undone`. A row still `applying` at start-up is a write that was cut off (SDD 8.6).
"""

import json
import secrets
import sqlite3
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from tether.domain.operations import Operation, OperationStatus, WritePlan

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_BATCH = "json_extract(plan_json, '$.provenance.batch')"
_COLUMNS = "id, status, plan_json, snapshot_id, result_json, error, undo_of, started_at, finished_at"


class JournalError(RuntimeError):
    pass


def new_id(at: datetime) -> str:
    """A ULID: 26 characters that sort by time."""
    value = (int(at.timestamp() * 1000) << 80) | secrets.randbits(80)
    return "".join(_CROCKFORD[(value >> shift) & 31] for shift in range(125, -1, -5))


class Journal:
    def __init__(self, conn: sqlite3.Connection) -> None:
        """`conn` is a connection from `history_db.connect`; the caller owns and closes it."""
        self.conn = conn

    def start(
        self, plan: WritePlan, at: datetime, *, op_id: str | None = None, undo_of: str | None = None
    ) -> Operation:
        """Record a write before its first change to a file. The snapshot has the operation's id."""
        op_id = op_id or new_id(at)
        self.conn.execute(
            "INSERT INTO operations (id, kind, title, status, plan_json, snapshot_id, undo_of, started_at)"
            " VALUES (?, ?, ?, 'applying', ?, ?, ?, ?)",
            (op_id, plan.kind, plan.title, plan.without_content().model_dump_json(), op_id, undo_of, at.isoformat()),
        )
        return self.get(op_id)

    def finish(
        self,
        op_id: str,
        status: OperationStatus,
        at: datetime,
        *,
        result: Mapping[str, Any] | None = None,
        error: str | None = None,
    ) -> Operation:
        if status not in ("applied", "rolled_back", "failed"):
            raise JournalError(f"a write cannot end as {status}")
        self._move(
            op_id,
            "applying",
            "status = ?, finished_at = ?, result_json = ?, error = ?",
            (status, at.isoformat(), json.dumps(dict(result or {})), error),
        )
        return self.get(op_id)

    def mark_undone(self, op_id: str) -> None:
        self._move(op_id, "applied", "status = 'undone'", ())

    def get(self, op_id: str) -> Operation:
        row = self.conn.execute(f"SELECT {_COLUMNS} FROM operations WHERE id = ?", (op_id,)).fetchone()  # noqa: S608
        if row is None:
            raise JournalError(f"no operation {op_id}")
        return _operation(row)

    def history(self, limit: int = 100, offset: int = 0, kind: str | None = None) -> list[Operation]:
        """Newest first; with `kind`, only the changes of that kind of plan (`delete`, `rename`...)."""
        rows = self.conn.execute(
            f"SELECT {_COLUMNS} FROM operations WHERE (? IS NULL OR json_extract(plan_json, '$.kind') = ?) "  # noqa: S608
            "ORDER BY started_at DESC, id DESC LIMIT ? OFFSET ?",
            (kind, kind, limit, offset),
        )
        return [_operation(row) for row in rows]

    def since(self, at: datetime) -> list[Operation]:
        """The changes that ended at this moment or later, newest first."""
        rows = self.conn.execute(
            f"SELECT {_COLUMNS} FROM operations WHERE finished_at >= ? ORDER BY started_at DESC, id DESC",  # noqa: S608
            (at.astimezone(UTC).isoformat(),),
        )
        return [_operation(row) for row in rows]

    def of_batch(self, batch_id: str) -> list[Operation]:
        """The changes made together for several sessions, newest first."""
        rows = self.conn.execute(
            f"SELECT {_COLUMNS} FROM operations WHERE {_BATCH} = ? AND undo_of IS NULL"  # noqa: S608
            " ORDER BY started_at DESC, id DESC",
            (batch_id,),
        )
        return [_operation(row) for row in rows]

    def find_batches(self, prefix: str, limit: int = 6) -> list[str]:
        """Ids of batches that start with `prefix` (any case), newest first."""
        text = prefix.upper()
        rows = self.conn.execute(
            f"SELECT DISTINCT {_BATCH} FROM operations WHERE substr({_BATCH}, 1, ?) = ? ORDER BY 1 DESC LIMIT ?",  # noqa: S608
            (len(text), text, limit),
        )
        return [row[0] for row in rows]

    def find_ids(self, prefix: str, limit: int = 6) -> list[str]:
        """Ids that start with `prefix` (any case), newest first."""
        text = prefix.upper()
        rows = self.conn.execute(
            "SELECT id FROM operations WHERE substr(id, 1, ?) = ? ORDER BY started_at DESC, id DESC LIMIT ?",
            (len(text), text, limit),
        )
        return [row[0] for row in rows]

    def unfinished(self) -> list[Operation]:
        rows = self.conn.execute(f"SELECT {_COLUMNS} FROM operations WHERE status = 'applying' ORDER BY id")  # noqa: S608
        return [_operation(row) for row in rows]

    def protected_ids(self) -> set[str]:
        """Operations whose snapshot is kept: still applying, or failed and waiting for a person (SDD 8.7)."""
        rows = self.conn.execute("SELECT id FROM operations WHERE status IN ('applying', 'failed')")
        return {row[0] for row in rows}

    def _move(self, op_id: str, expected: str, change: str, values: tuple[Any, ...]) -> None:
        cursor = self.conn.execute(
            f"UPDATE operations SET {change} WHERE id = ? AND status = ?",  # noqa: S608
            (*values, op_id, expected),
        )
        if cursor.rowcount != 1:
            raise JournalError(f"operation {op_id} is {self.get(op_id).status}, not {expected}")


def _operation(row: tuple[Any, ...]) -> Operation:
    op_id, status, plan_json, snapshot_id, result_json, error, undo_of, started_at, finished_at = row
    return Operation(
        id=op_id,
        plan=WritePlan.model_validate_json(plan_json),
        status=status,
        snapshot_id=snapshot_id,
        result=json.loads(result_json) if result_json else {},
        error=error,
        undo_of=undo_of,
        started_at=datetime.fromisoformat(started_at),
        finished_at=datetime.fromisoformat(finished_at) if finished_at else None,
    )
