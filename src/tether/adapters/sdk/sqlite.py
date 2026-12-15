"""Read-only SQLite access for Cursor, OpenCode, Codex and Antigravity (SDD 5.1: mode=ro, never writes)."""

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from tether.adapters.sdk.guard import check_readable


class TableNotAllowedError(PermissionError):
    """A query touched a table that was not on the adapter's allow-list (for example OpenCode's credentials)."""


@contextmanager
def open_readonly(path: Path, allowed_tables: Iterable[str]) -> Iterator[sqlite3.Connection]:
    """Open a database read-only. Only the allowed tables can be read: SQLite itself refuses the others.

    The authorizer is the safety net for databases that mix sessions with secrets in one file (OpenCode keeps its
    credentials next to its sessions): a query that reads any other table or runs anything but SELECT fails.
    """
    check_readable(path)
    allowed = frozenset(allowed_tables)
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row

    def authorizer(action: int, arg1: str | None, arg2: str | None, _db: str | None, _source: str | None) -> int:
        if action == sqlite3.SQLITE_SELECT or action == sqlite3.SQLITE_FUNCTION:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            if arg1 in allowed or (arg1 or "").startswith("sqlite_"):
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_PRAGMA and arg1 in {"table_info", "table_xinfo", "user_version", "data_version"}:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    conn.set_authorizer(authorizer)
    try:
        yield conn
    finally:
        conn.close()


def table_names(conn: sqlite3.Connection) -> list[str]:
    return [r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]


def rows(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
    return conn.execute(sql, params).fetchall()
