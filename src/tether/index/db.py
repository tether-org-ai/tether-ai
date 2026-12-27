"""Open index.db, creating it or rebuilding it when it is missing, unreadable or from another schema version."""

import contextlib
import os
import sqlite3
from pathlib import Path

from tether.index.schema import PRAGMAS, SCHEMA_VERSION, TABLES
from tether.infra.datadir import FILE_MODE


def _lower(value: str | bytes | float | None) -> str | bytes | float | None:
    """SQL's `lower`, for every letter. SQLite's own changes A to Z only, so a search for "élan", or for "Élan" once it
    is lower-cased, did not find a folder called "Élan"."""
    return value.lower() if isinstance(value, str) else value


def connect(path: Path) -> sqlite3.Connection:
    """A connection with the cache's settings. Statements run in autocommit unless the caller opens a transaction.

    One owner uses a connection at a time, but not always the thread that opened it: the web framework opens a request's
    connection in one worker thread and runs the endpoint in another.
    """
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    try:
        conn.row_factory = sqlite3.Row
        conn.create_function("lower", 1, _lower, deterministic=True)
        for pragma in PRAGMAS:
            conn.execute(pragma)
    except BaseException:
        conn.close()  # a file that is not a database fails on the first PRAGMA; do not leave the connection open
        raise
    return conn


def _version(conn: sqlite3.Connection) -> int | None:
    """The schema version, or None when the file has none to give: no such table, or a file SQLite cannot read. A
    locked file or a failing disk raises instead: they say nothing about what is in the file."""
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        return int(row["value"]) if row else None
    except sqlite3.OperationalError as error:
        if "no such table" in str(error):
            return None
        raise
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
    files the database's own mode, so the file is created, or tightened, before SQLite opens it.

    An index that exists is never opened here, only changed by path: closing any descriptor of a file releases every
    lock this process holds on it (POSIX), including those of the connections the server's other threads are using,
    which then fail with `disk I/O error` and lose their WAL. `O_EXCL` opens a file only when this call creates it, so
    nothing else can have it open."""
    with contextlib.suppress(FileExistsError):
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, FILE_MODE))
    for candidate in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
        with contextlib.suppress(FileNotFoundError):  # the last connection to close removes the WAL and shared memory
            candidate.chmod(FILE_MODE)


def open_index(path: Path) -> sqlite3.Connection:
    """Open the index. A missing file is created; one from another schema version, or one that is damaged, is
    deleted and created again (SDD 7.1): the index is a cache, and a scan fills it back.

    Only a file that is wrong is deleted. One that is busy (the server has it, and a command opens it too) or on a
    failing disk raises `OperationalError`, and is left as it is: deleting it would pull the files out from under the
    process that has them open."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        _make_private(path)
        conn: sqlite3.Connection | None = None
        try:
            conn = connect(path)
            if _version(conn) == SCHEMA_VERSION:
                return conn
        except sqlite3.OperationalError:
            if conn is not None:
                conn.close()
            raise
        except sqlite3.DatabaseError:
            pass
        if conn is not None:
            conn.close()
        _delete(path)
    _make_private(path)
    conn = connect(path)
    _create(conn)
    return conn


def says_damaged(error: BaseException) -> bool:
    """Whether SQLite says that the content of a database is damaged: not that it is busy, or that a disk fails. It does
    not say which database, so ask `is_damaged` before emptying the index."""
    code = getattr(error, "sqlite_errorcode", None)
    return (
        isinstance(error, sqlite3.DatabaseError)
        and isinstance(code, int)
        and code & 0xFF in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)
    )


def is_damaged(path: Path) -> bool:
    """Read the whole index and say whether it is damaged. Slow on a large one: only for after an error."""
    try:
        conn = connect(path)
        try:
            if conn.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                return True
            conn.execute("INSERT INTO messages_fts (messages_fts) VALUES ('integrity-check')")
        finally:
            conn.close()
    except sqlite3.DatabaseError as error:
        if says_damaged(error):
            return True
        raise
    return False


def empty(path: Path) -> None:
    """Make a damaged index a new, empty one; a scan fills it back.

    The file stays, and a new index is copied over it in one transaction: the server's other connections have it open,
    and go on with the new content. Only a file that cannot be opened at all is deleted (`open_index`)."""
    fresh = sqlite3.connect(":memory:", isolation_level=None)
    try:
        _create(fresh)
        conn = open_index(path)
        try:
            fresh.backup(conn)
        finally:
            conn.close()
    finally:
        fresh.close()
