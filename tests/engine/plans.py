"""Small plans for the engine's tests."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tether.domain.operations import FileAction, GuardSpec, PreviewItem, VerifySpec, WritePlan

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


def plan_of(*actions: FileAction, **changes: object) -> WritePlan:
    """A plan around these actions; `changes` replaces any other field."""
    fields: dict[str, object] = {
        "id": "plan-1",
        "kind": "test",
        "title": "A test change",
        "actions": list(actions),
        "guards": [GuardSpec(agent="codex", profile_id="p1")],
        "verify": VerifySpec(),
        "preview": [PreviewItem(path=a.path, change="change", summary="test") for a in actions],
        "created_at": NOW,
    }
    return WritePlan.model_validate({**fields, **changes})


def create(path: Path, content: bytes = b"new\n") -> FileAction:
    return FileAction(kind="create", path=path, content=content)


def query(path: Path, sql: str) -> list[tuple[Any, ...]]:
    """Rows from a database, with the connection closed again."""
    with closing(sqlite3.connect(path)) as conn:
        return conn.execute(sql).fetchall()
