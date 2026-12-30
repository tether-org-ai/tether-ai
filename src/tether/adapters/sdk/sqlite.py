"""Read-only SQLite access for Cursor, OpenCode, Codex and Antigravity (SDD 5.1 and 5.7): it never writes and leaves no
file behind."""

import hashlib
import json
import sqlite3
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar

from tether.adapters.sdk.guard import check_readable
from tether.infra.sqlite_read import open_database, read_database

T = TypeVar("T")
Statement = tuple[str, tuple[Any, ...]]
Allowed = Iterable[str] | Mapping[str, Collection[str] | None]
"""The tables an adapter may read. As a mapping it also names the columns, for a table that keeps a secret next to what
is needed from it; None is every column."""


def quoted(name: str) -> str:
    """A table or column name as SQL writes it."""
    return '"' + name.replace('"', '""') + '"'


def insert_row(table: str, row: Mapping[str, Any]) -> Statement:
    """The statement that adds one row, for a write plan."""
    names, marks = ", ".join(quoted(n) for n in row), ", ".join("?" for _ in row)
    return f"INSERT INTO {quoted(table)} ({names}) VALUES ({marks})", tuple(row.values())  # noqa: S608 - quoted names


def stamp_of(rows: Iterable[Mapping[str, Any]]) -> str:
    """A fingerprint of a conversation kept in rows, in their order: the same when nobody touched them since they were
    written, so a session that was sent before is known to be untouched."""
    digest = hashlib.sha256()
    for row in rows:
        digest.update(json.dumps(dict(sorted(row.items())), ensure_ascii=False, default=repr).encode() + b"\n")
    return digest.hexdigest()


_SHAPE = frozenset({"data_version", "foreign_key_list", "table_info", "table_xinfo", "user_version"})
"""The pragmas that tell what a database looks like and nothing of what is in it."""


class TableNotAllowedError(PermissionError):
    """A query read a table or column that was not on the adapter's allow-list (such as OpenCode's credentials)."""


def read_tables(path: Path, allowed_tables: Allowed, work: Callable[[sqlite3.Connection], T]) -> T:
    """What `work` returns for the database, with only the allowed tables readable. `work` runs again when the agent
    wrote to the file meanwhile, so it must only read, and return everything it needs."""
    check_readable(path)
    allowed = _columns(allowed_tables)

    def limited(conn: sqlite3.Connection) -> T:
        _limit(conn, allowed)
        return work(conn)

    return read_database(path, limited)


@contextmanager
def open_readonly(path: Path, allowed_tables: Allowed) -> Iterator[sqlite3.Connection]:
    """Open a database read-only. Only the allowed tables can be read: SQLite itself refuses the others.

    The authorizer is the safety net for databases that mix sessions with secrets in one file (OpenCode keeps its
    credentials next to its sessions): a query that reads any other table or runs anything but SELECT fails.
    `read_tables` is the safer way while the agent runs: it reads again when the file changed meanwhile.
    """
    check_readable(path)
    with open_database(path) as conn:
        _limit(conn, _columns(allowed_tables))
        yield conn


def _columns(allowed: Allowed) -> dict[str, frozenset[str] | None]:
    if not isinstance(allowed, Mapping):
        return dict.fromkeys(allowed)
    return {table: None if columns is None else frozenset(columns) for table, columns in allowed.items()}


def _limit(conn: sqlite3.Connection, allowed: dict[str, frozenset[str] | None]) -> None:
    conn.row_factory = sqlite3.Row

    def authorizer(action: int, arg1: str | None, arg2: str | None, _db: str | None, _source: str | None) -> int:
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE):
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            if (arg1 or "").startswith("sqlite_"):
                return sqlite3.SQLITE_OK
            if arg1 not in allowed:
                return sqlite3.SQLITE_DENY
            columns = allowed[arg1]  # no column is named when only the rows are counted
            return sqlite3.SQLITE_OK if columns is None or not arg2 or arg2 in columns else sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_PRAGMA and arg1 in _SHAPE:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    conn.set_authorizer(authorizer)


def table_names(conn: sqlite3.Connection) -> list[str]:
    return [r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]


def tables_pointing_to(conn: sqlite3.Connection, table: str) -> dict[str, str]:
    """The tables whose rows belong to a row of `table`, and the column that names it: what the database itself would
    delete along with that row."""
    return {
        name: link["from"]
        for name in table_names(conn)
        for link in conn.execute(f"PRAGMA foreign_key_list({quoted(name)})").fetchall()
        if link["table"] == table
    }


def rows(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
    return conn.execute(sql, params).fetchall()
