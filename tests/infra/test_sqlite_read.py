"""Reading an agent's database leaves its folder exactly as it was, running or not, writable or not (SDD 5.7)."""

import shutil
import sqlite3
import tempfile
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path

import pytest

from tether.infra.sqlite_read import DatabaseChanged, open_database, read_database


def files(folder: Path) -> dict[str, tuple[int, int]]:
    return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(folder.iterdir())}


def count(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT count(*) FROM t").fetchone()[0])


def new_database(path: Path, mode: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute(f"PRAGMA journal_mode = {mode}")
    conn.execute("CREATE TABLE t (x)")
    conn.executemany("INSERT INTO t VALUES (?)", [(1,), (2,)])
    return conn


def closed_wal(folder: Path) -> None:
    new_database(folder / "a.db", "WAL").close()


def closed_plain(folder: Path) -> None:
    new_database(folder / "a.db", "DELETE").close()


def after_a_crash(folder: Path) -> None:
    """The log is there and its index is not, as in a folder that was copied."""
    other = folder.parent / "other"
    other.mkdir()
    with closing(new_database(other / "a.db", "WAL")):
        for name in ("a.db", "a.db-wal"):
            shutil.copy(other / name, folder / name)


def interrupted(folder: Path) -> None:
    """A write in the middle, without a log: the journal says how to take it back."""
    other = folder.parent / "other"
    other.mkdir()
    with closing(new_database(other / "a.db", "DELETE")) as conn:
        conn.execute("PRAGMA cache_size = 1")
        conn.execute("PRAGMA synchronous = OFF")
        conn.execute("BEGIN")
        conn.executemany("INSERT INTO t VALUES (?)", [("y" * 500,)] * 500)
        for name in ("a.db", "a.db-journal"):
            shutil.copy(other / name, folder / name)
        conn.execute("ROLLBACK")


@pytest.fixture
def temporary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "tmp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


@pytest.fixture
def folder(tmp_path: Path) -> Iterator[Path]:
    made = tmp_path / "agent"
    made.mkdir()
    yield made
    made.chmod(0o755)


STATES = [closed_wal, closed_plain, after_a_crash, interrupted]


@pytest.mark.parametrize("read_only", [False, True])
@pytest.mark.parametrize("state", STATES)
def test_no_file_is_made_and_a_read_only_folder_works(
    folder: Path, temporary: Path, state: Callable[[Path], None], read_only: bool
) -> None:
    state(folder)
    before = files(folder)
    if read_only:
        folder.chmod(0o555)

    assert read_database(folder / "a.db", count) == 2

    assert files(folder) == before
    assert list(temporary.iterdir()) == [], "a private copy is deleted at once"


@pytest.mark.parametrize("read_only", [False, True])
def test_a_running_agents_last_messages_are_read(folder: Path, temporary: Path, read_only: bool) -> None:
    with closing(new_database(folder / "a.db", "WAL")) as agent:
        before = files(folder)
        assert "a.db-wal" in before
        if read_only:
            folder.chmod(0o555)
        assert read_database(folder / "a.db", count) == 2
        assert files(folder) == before
        folder.chmod(0o755)

        agent.execute("INSERT INTO t VALUES (3)")
        assert read_database(folder / "a.db", count) == 3


def test_a_file_that_changes_while_it_is_read_is_read_again(folder: Path) -> None:
    closed_wal(folder)
    path = folder / "a.db"
    seen: list[int] = []

    def slowly(conn: sqlite3.Connection) -> int:
        seen.append(count(conn))
        if len(seen) == 1:
            with closing(sqlite3.connect(path, isolation_level=None)) as agent:
                agent.execute("INSERT INTO t VALUES (3)")
        return seen[-1]

    assert read_database(path, slowly) == 3
    assert seen == [2, 3]


def test_the_plain_connection_says_when_what_was_read_cannot_be_trusted(folder: Path) -> None:
    closed_wal(folder)

    def read_while_the_agent_writes() -> None:
        with open_database(folder / "a.db") as conn:
            assert count(conn) == 2
            with closing(sqlite3.connect(folder / "a.db", isolation_level=None)) as agent:
                agent.execute("INSERT INTO t VALUES (3)")

    with pytest.raises(DatabaseChanged):
        read_while_the_agent_writes()


def test_a_private_copy_can_be_read_by_this_user_only(folder: Path, temporary: Path) -> None:
    after_a_crash(folder)

    def modes(_conn: sqlite3.Connection) -> set[int]:
        (made,) = temporary.iterdir()
        assert made.stat().st_mode & 0o777 == 0o700
        return {p.stat().st_mode & 0o777 for p in made.iterdir()}

    assert read_database(folder / "a.db", modes) == {0o600}


def test_nothing_can_be_written(folder: Path) -> None:
    for state in (closed_wal, closed_plain):
        state(folder)
        with pytest.raises(sqlite3.OperationalError):
            read_database(folder / "a.db", lambda conn: conn.execute("INSERT INTO t VALUES (9)").fetchall())
        (folder / "a.db").unlink()


def test_a_missing_database_is_an_error_and_is_not_made(folder: Path) -> None:
    with pytest.raises(sqlite3.OperationalError):
        read_database(folder / "a.db", count)
    assert files(folder) == {}
