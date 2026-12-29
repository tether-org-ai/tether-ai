"""What a change does to the rows of a database, and how to put those rows back (SDD 8.2).

An agent writes to its database all the time, so putting the whole file back would undo the agent's work too. The
statements are tried on a copy, and the rows they change are kept in the snapshot. Undo and rollback touch only these.
"""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, suppress
from pathlib import Path

from tether.domain.base import Model
from tether.infra.sqlite_read import TRIES, DatabaseChanged, read_database, readable

Statement = tuple[str, tuple[object, ...]]

_WRITES = (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE)


class Blob(Model):
    """Bytes, in a form that JSON keeps."""

    hex: str


Value = int | float | str | Blob | None
Row = dict[str, Value]


class RowChange(Model):
    table: str
    key: Row
    before: Row | None
    """None: the change added the row."""
    after: Row | None
    """None: the change deleted the row."""

    def columns(self) -> list[str]:
        """The columns the change set, for a row that was there before and after."""
        before, after = self.before or {}, self.after or {}
        return [name for name in before if not _same(before[name], after.get(name))]


def changes_of(database: Path, statements: Sequence[Statement]) -> list[RowChange] | None:
    """The rows the statements change, found by running them on a temporary copy of `database`. None when they cannot be
    tried, or write to no table: the snapshot then stands for the whole database.

    The copy is a database without a name: SQLite removes its file as soon as it is open, so nothing of it stays even
    after a crash. That matters for a database that also holds credentials."""
    for _ in range(TRIES):
        try:
            with readable(database) as address:
                return _try(address, statements)
        except DatabaseChanged:
            continue  # the agent wrote to it: what was compared is not one moment
        except (sqlite3.Error, UnicodeError):
            return None
    return None


def _try(address: str, statements: Sequence[Statement]) -> list[RowChange] | None:
    with closing(sqlite3.connect("", isolation_level=None, uri=True)) as trial:
        with closing(sqlite3.connect(address, uri=True)) as source:
            source.backup(trial)
        written: list[str] = []

        def note(action: int, table: str | None, *_: object) -> int:
            if action in _WRITES and table and not table.startswith("sqlite_") and table not in written:
                written.append(table)
            return sqlite3.SQLITE_OK

        trial.set_authorizer(note)
        for text, parameters in statements:
            trial.execute(text, parameters)
        trial.set_authorizer(None)
        trial.execute("ATTACH ? AS old", (address,))
        return [change for table in written for change in _compare(trial, table)] if written else None


def _compare(trial: sqlite3.Connection, table: str) -> Iterator[RowChange]:
    columns, keys = _shape(trial, table)
    # quote() tells apart what a comparison takes for the same: 1 and 1.0, or two spellings in a NOCASE column
    exact = ", ".join([_name(k) for k in keys] + [f"quote({_name(c)})" for c in columns])
    found: list[tuple[object, ...]] = []
    for one, other in (("old", "main"), ("main", "old")):
        query = f"SELECT {exact} FROM {one}.{_name(table)} EXCEPT SELECT {exact} FROM {other}.{_name(table)}"  # noqa: S608 - names from the database itself, quoted
        for row in trial.execute(query):
            if row[: len(keys)] not in found:
                found.append(row[: len(keys)])
    for values in found:
        key = {name: _keep(value) for name, value in zip(keys, values, strict=True)}
        before, after = (_read(trial, table, key, columns, schema) for schema in ("old", "main"))
        yield RowChange(table=table, key=key, before=before, after=after)


def _shape(conn: sqlite3.Connection, table: str) -> tuple[list[str], list[str]]:
    """The table's columns, and the ones that name a row: its primary key, else SQLite's own row number."""
    info = conn.execute(f"PRAGMA table_info({_name(table)})").fetchall()
    keys = [str(row[1]) for row in sorted(info, key=lambda row: row[5]) if row[5]]
    return [str(row[1]) for row in info], keys or ["rowid"]


def conflicts(database: Path, changes: Sequence[RowChange]) -> bool:
    """Whether one of the rows was changed again since. What the agent wrote elsewhere does not count, nor what it
    added to a row the change made (undo removes that row) or wrote in columns the change left alone."""
    if not changes:
        return False
    try:
        return read_database(database, lambda conn: any(_differs(change, _now(conn, change)) for change in changes))
    except (sqlite3.Error, UnicodeError):
        return True


def _differs(change: RowChange, now: Row | None) -> bool:
    if change.before is None or _is_back(change, now):
        return False
    if change.after is None or now is None:
        return (now is None) != (change.after is None)
    return any(not _same(now.get(name), change.after.get(name)) for name in change.columns())


def _is_back(change: RowChange, now: Row | None) -> bool:
    if change.before is None or now is None:
        return change.before is None and now is None
    names = change.before if change.after is None else change.columns()
    return all(name in now and _same(now[name], change.before[name]) for name in names)


def are_back(database: Path, changes: Sequence[RowChange]) -> bool:
    if not changes:
        return True
    try:
        return read_database(database, lambda conn: all(_is_back(change, _now(conn, change)) for change in changes))
    except (sqlite3.Error, UnicodeError):
        return False


def undo_statements(database: Path, changes: Sequence[RowChange]) -> list[Statement]:
    """What puts the rows back as they were, given how they are now. Empty when they already are."""
    if not changes:
        return []
    return read_database(
        database, lambda conn: [s for change in reversed(changes) for s in _undo_one(change, _now(conn, change))]
    )


def _undo_one(change: RowChange, now: Row | None) -> Iterator[Statement]:
    if _is_back(change, now):
        return
    table = _name(change.table)
    where = " AND ".join(f"{_name(k)} IS ?" for k in change.key)
    key = tuple(_plain(v) for v in change.key.values())
    if change.before is None:
        yield f"DELETE FROM {table} WHERE {where}", key  # noqa: S608 - names from the database itself, quoted
        return
    names = list(change.before) if change.after is None or now is None else change.columns()
    if now is None:
        row = {**change.key, **change.before}
        marks = ", ".join("?" for _ in row)
        yield (
            f"INSERT INTO {table} ({', '.join(map(_name, row))}) VALUES ({marks})",  # noqa: S608 - as above
            tuple(_plain(v) for v in row.values()),
        )
    # after an insert too: a trigger of the agent's may have filled in columns of the row that came back
    yield (
        f"UPDATE {table} SET {', '.join(f'{_name(n)} = ?' for n in names)} WHERE {where}",  # noqa: S608 - as above
        (*(_plain(change.before[n]) for n in names), *key),
    )


def put_back(database: Path, changes: Sequence[RowChange], busy_seconds: float = 2.0) -> None:
    """Put the rows back in one transaction. A database that already has them is not written to."""
    if are_back(database, changes):
        return
    with closing(sqlite3.connect(database, timeout=busy_seconds, isolation_level=None)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            for change in reversed(changes):
                for text, parameters in _undo_one(change, _now(conn, change)):
                    conn.execute(text, parameters)
            conn.execute("COMMIT")
        except BaseException:
            with suppress(sqlite3.Error):
                conn.execute("ROLLBACK")
            raise


def _now(conn: sqlite3.Connection, change: RowChange) -> Row | None:
    return _read(conn, change.table, change.key, list(change.before or change.after or {}), "main")


def _read(conn: sqlite3.Connection, table: str, key: Row, columns: Sequence[str], schema: str) -> Row | None:
    row = conn.execute(
        f"SELECT {', '.join(map(_name, columns))} FROM {schema}.{_name(table)}"  # noqa: S608 - as above
        f" WHERE {' AND '.join(f'{_name(k)} IS ?' for k in key)}",
        tuple(_plain(v) for v in key.values()),
    ).fetchone()
    return None if row is None else {name: _keep(value) for name, value in zip(columns, row, strict=True)}


def _name(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _keep(value: object) -> Value:
    if isinstance(value, bytes):
        return Blob(hex=value.hex())
    if value is None or isinstance(value, int | float | str):
        return value
    raise TypeError(f"not a value of a database: {type(value).__name__}")


def _plain(value: Value) -> object:
    return bytes.fromhex(value.hex) if isinstance(value, Blob) else value


def _same(one: Value, other: Value) -> bool:
    return type(one) is type(other) and one == other
