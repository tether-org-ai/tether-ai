"""Open index.db, creating it or rebuilding it when it is missing, unreadable or from another schema version."""

import os
import sqlite3
from pathlib import Path

from tether.index.schema import PRAGMAS, SCHEMA_VERSION, TABLES
from tether.infra.datadir import FILE_MODE


def connect(path: Path) -> sqlite3.Connection:
    """A connection with the cache's settings. Statements run in autocommit unless the caller opens a transaction.

    One owner uses a connection at a time, but not always the thread that opened it: the web framework opens a request's
    connection in one worker thread and runs the endpoint in another.
    """
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    try:
        conn.row_factory = sqlite3.Row
        for pragma in PRAGMAS:
            conn.execute(pragma)
    except BaseException:
        conn.close()  # a file that is not a database fails on the first PRAGMA; do not leave the connection open
        raise
    return conn


def _version(conn: sqlite3.Connection) -> int | None:
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        return int(row["value"]) if row else None
    except (sqlite3.DatabaseError, ValueError):
        return None


def _delete(path: Path) -> None:
    for candidate in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
        candidate.unlink(missing_ok=True)


def _create(conn: sqlite3.Connection) -> None:
    conn.execute("BEGIN")
    try:
        for statement in TABLES:
            conn.execute(statement)
        conn.execute("INSERT INTO meta (key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def _make_private(path: Path) -> None:
    """Only the owner may read the index: it holds the text of every session. SQLite gives the WAL and shared-memory
    files the database's own mode, so the file is created, or tightened, before SQLite opens it."""
    os.close(os.open(path, os.O_WRONLY | os.O_CREAT, FILE_MODE))
    for candidate in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
        if candidate.exists():
            candidate.chmod(FILE_MODE)


def open_index(path: Path) -> sqlite3.Connection:
    """Open the index. A missing file is created; one from another schema version, or one that is damaged, is
    deleted and created again (SDD 7.1): the index is a cache, and a scan fills it back."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        _make_private(path)
        try:
            conn = connect(path)
            if _version(conn) == SCHEMA_VERSION:
                return conn
            conn.close()
        except sqlite3.DatabaseError:
            pass
        _delete(path)
    _make_private(path)
    conn = connect(path)
    _create(conn)
    return conn
