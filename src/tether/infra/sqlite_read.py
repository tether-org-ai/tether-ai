"""Read an agent's SQLite database without leaving anything behind (SDD 5.7).

`mode=ro` alone is not enough for a database in WAL mode: SQLite then makes `-wal` and `-shm` files next to it, and
fails where it cannot, as in a folder mounted read-only. So how a file is opened depends on what is there:

- not in WAL mode: `mode=ro`, which makes no files;
- WAL mode with nothing in the log: `immutable=1`, and the read counts only if the file did not change meanwhile;
- WAL mode with a log and its index, as while the agent runs: `mode=ro`, with the index opened read-only too;
- anything else, such as a log left by a crash: a private copy that is deleted at once.
"""

import os
import shutil
import sqlite3
import tempfile
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")

TRIES = 3
_HEADER = 20
_WAL = 2
"""What bytes 18 and 19 of the file hold for a database in WAL mode."""


class DatabaseChanged(sqlite3.OperationalError):
    """The database was written to while it was read in a way that does not allow it. Reading again helps."""


def read_database(path: Path, work: Callable[[sqlite3.Connection], T], *, timeout: float = 2.0) -> T:
    """What `work` returns for a read-only connection to the database. `work` runs again when the agent wrote to the
    file meanwhile, so it must only read, and return everything it needs."""
    for _ in range(TRIES - 1):
        try:
            with open_database(path, timeout=timeout) as conn:
                return work(conn)
        except DatabaseChanged:
            continue
    with _from_copy(path, timeout) as conn:
        return work(conn)


@contextmanager
def open_database(path: Path, *, timeout: float = 2.0) -> Iterator[sqlite3.Connection]:
    """A read-only connection. Raises `DatabaseChanged` at the end when what was read cannot be trusted; prefer
    `read_database`, which tries again."""
    if not _in_wal_mode(path):
        conn = _connect(path, "mode=ro", timeout)
        with closing(conn):
            interrupted = _size(_beside(path, "-journal")) > 0 and not _works(conn)
            if not interrupted:
                yield conn
        if interrupted:  # a write the agent did not finish: only a copy can be put right
            with _from_copy(path, timeout) as conn:
                yield conn
    elif not _size(_beside(path, "-wal")):
        before = _stamp(path)
        with closing(_connect(path, "immutable=1", timeout)) as conn:
            try:
                yield conn
            except sqlite3.DatabaseError as error:
                if _stamp(path) != before:
                    raise DatabaseChanged(f"{path.name} changed while it was read") from error
                raise
        if _stamp(path) != before:
            raise DatabaseChanged(f"{path.name} changed while it was read")
    elif (live := _connect_live(path, timeout)) is not None:
        with closing(live):
            yield live
    else:
        with _from_copy(path, timeout) as conn:
            yield conn


@contextmanager
def readable(path: Path) -> Iterator[str]:
    """An address (URI) for the database that can be opened or attached more than once, for work that needs the same
    content each time. Raises `DatabaseChanged` at the end when anything was written to it meanwhile."""
    before = _stamp(path)
    if _in_wal_mode(path):
        if not _size(_beside(path, "-wal")):
            options = "immutable=1"
        elif (live := _connect_live(path, 2.0)) is not None:
            live.close()
            options = "mode=ro&readonly_shm=1"
        else:
            with _copy_of(path) as private:
                yield f"{private.absolute().as_uri()}?mode=rw"
            return
    else:
        options = "mode=ro"
    yield f"{path.absolute().as_uri()}?{options}"
    if _stamp(path) != before:
        raise DatabaseChanged(f"{path.name} changed while it was read")


@contextmanager
def _from_copy(path: Path, timeout: float) -> Iterator[sqlite3.Connection]:
    with _copy_of(path) as private, closing(_connect(private, "mode=rw", timeout)) as conn:
        conn.execute("PRAGMA query_only = ON")
        yield conn


def _connect(path: Path, options: str, timeout: float) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.absolute().as_uri()}?{options}", uri=True, timeout=timeout)


def _connect_live(path: Path, timeout: float) -> sqlite3.Connection | None:
    """A connection that uses the log's index as it is, or None when there is none or it cannot be used."""
    if not _beside(path, "-shm").is_file():
        return None
    conn = _connect(path, "mode=ro&readonly_shm=1", timeout)
    if not _works(conn):
        conn.close()
        return None
    return conn


def _works(conn: sqlite3.Connection) -> bool:
    try:
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlite3.OperationalError:
        return False
    return True


@contextmanager
def _copy_of(path: Path) -> Iterator[Path]:
    """A copy of the database with its log that only this user can read, gone when the block ends."""
    folder = Path(tempfile.mkdtemp(prefix="tether-read-"))  # made with mode 0700
    try:
        for _ in range(TRIES):
            before = _stamp(path)
            for suffix in ("", "-wal", "-journal"):
                source, target = _beside(path, suffix), folder / f"copy.db{suffix}"
                target.unlink(missing_ok=True)
                if _size(source):
                    with source.open("rb") as reading, os.fdopen(_private(target), "wb") as writing:
                        shutil.copyfileobj(reading, writing, 1024 * 1024)
            if _stamp(path) == before:
                break
        else:
            raise DatabaseChanged(f"{path.name} keeps changing")
        yield folder / "copy.db"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _private(path: Path) -> int:
    """A new file that only this user can read, from its first byte."""
    return os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)


def _in_wal_mode(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            header = handle.read(_HEADER)
    except OSError:
        return False  # SQLite says what is wrong with it
    return len(header) == _HEADER and header[18] == _WAL


def _beside(path: Path, suffix: str) -> Path:
    return path.with_name(path.name + suffix)


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _stamp(path: Path) -> tuple[tuple[int, int, int] | None, ...]:
    """The database and its log as they are now."""
    found: list[tuple[int, int, int] | None] = []
    for suffix in ("", "-wal"):
        try:
            stat = _beside(path, suffix).stat()
        except OSError:
            found.append(None)
        else:
            found.append((stat.st_ino, stat.st_size, stat.st_mtime_ns))
    return tuple(found)
