import fcntl
import os
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from tests.sqlite_helpers import query
from tether.index.db import open_index
from tether.index.schema import SCHEMA_VERSION


def tables(conn: sqlite3.Connection) -> set[str]:
    return {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")}


def test_a_new_index_has_every_table_and_the_schema_version(tmp_path: Path) -> None:
    conn = open_index(tmp_path / "data" / "index.db")
    try:
        assert {"meta", "profiles", "sessions", "messages_fts", "skills", "mcp_entries"} <= tables(conn)
        assert conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0] == str(SCHEMA_VERSION)
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()


def test_reopening_keeps_the_data(tmp_path: Path) -> None:
    path = tmp_path / "index.db"
    first = open_index(path)
    first.execute("INSERT INTO meta (key, value) VALUES ('last_full_scan', 'now')")
    first.close()
    second = open_index(path)
    try:
        assert second.execute("SELECT value FROM meta WHERE key = 'last_full_scan'").fetchone()[0] == "now"
    finally:
        second.close()


def test_another_schema_version_is_deleted_and_rebuilt(tmp_path: Path) -> None:
    path = tmp_path / "index.db"
    conn = open_index(path)
    conn.execute("UPDATE meta SET value = '0' WHERE key = 'schema_version'")
    conn.execute("INSERT INTO meta (key, value) VALUES ('stale', 'yes')")
    conn.close()
    fresh = open_index(path)
    try:
        assert fresh.execute("SELECT value FROM meta WHERE key = 'stale'").fetchone() is None
        assert fresh.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0] == str(SCHEMA_VERSION)
    finally:
        fresh.close()


def test_a_damaged_or_foreign_file_is_replaced(tmp_path: Path) -> None:
    path = tmp_path / "index.db"
    path.write_bytes(b"this is not a database" * 100)
    conn = open_index(path)
    try:
        assert "sessions" in tables(conn)
    finally:
        conn.close()
    other = tmp_path / "other.db"
    plain = sqlite3.connect(other)
    plain.execute("CREATE TABLE unrelated (x)")
    plain.commit()
    plain.close()
    conn = open_index(other)
    try:
        assert "unrelated" not in tables(conn)
        assert "sessions" in tables(conn)
    finally:
        conn.close()


@pytest.mark.parametrize("message", ["database is locked", "disk I/O error", "unable to open database file"])
def test_a_busy_or_failing_index_is_left_alone_not_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, message: str
) -> None:
    """Another process may hold the index (the server while a command runs): a lock or an I/O error says nothing about
    the file, so it must not be deleted and rebuilt under the process that has it open."""
    path = tmp_path / "index.db"
    conn = open_index(path)
    conn.execute("INSERT INTO meta (key, value) VALUES ('kept', 'yes')")
    conn.close()

    def busy(_conn: sqlite3.Connection) -> int:
        raise sqlite3.OperationalError(message)

    monkeypatch.setattr("tether.index.db._version", busy)
    with pytest.raises(sqlite3.OperationalError, match=message):
        open_index(path)
    monkeypatch.undo()

    again = open_index(path)
    try:
        assert again.execute("SELECT value FROM meta WHERE key = 'kept'").fetchone()[0] == "yes"
    finally:
        again.close()


def test_a_corrupt_index_is_still_replaced(tmp_path: Path) -> None:
    path = tmp_path / "index.db"
    open_index(path).close()
    data = bytearray(path.read_bytes())
    data[100:200] = b"\xff" * 100  # the header after the magic string: a file SQLite calls malformed or not a database
    path.write_bytes(bytes(data))
    for suffix in ("-wal", "-shm"):
        Path(f"{path}{suffix}").unlink(missing_ok=True)

    conn = open_index(path)
    try:
        assert "sessions" in tables(conn)
    finally:
        conn.close()


def test_the_busy_timeout_is_set_before_the_first_statement_that_can_wait() -> None:
    from tether.index.schema import PRAGMAS

    assert PRAGMAS[0].startswith("PRAGMA busy_timeout")


def test_the_full_text_table_matches_words_without_regard_to_accents(tmp_path: Path) -> None:
    conn = open_index(tmp_path / "index.db")
    try:
        conn.execute(
            "INSERT INTO messages_fts (text, session_key, message_id, role, ts) VALUES (?, 's', 'm', 'user', 't')",
            ("Déployer le service café",),
        )
        assert conn.execute("SELECT count(*) FROM messages_fts WHERE messages_fts MATCH 'cafe'").fetchone()[0] == 1
        assert query(tmp_path / "index.db", "SELECT count(*) FROM messages_fts")[0][0] == 1
    finally:
        conn.close()


@pytest.mark.skipif(os.name != "posix", reason="file modes are POSIX")
def test_a_new_index_and_its_wal_are_private(tmp_path: Path) -> None:
    path = tmp_path / "index.db"
    before = os.umask(0o022)
    try:
        conn = open_index(path)
        conn.execute("INSERT INTO meta (key, value) VALUES ('last_full_scan', 'now')")
        try:
            files = [path, Path(f"{path}-wal"), Path(f"{path}-shm")]
            assert [stat.S_IMODE(f.stat().st_mode) for f in files] == [0o600] * 3
        finally:
            conn.close()
    finally:
        os.umask(before)


@pytest.mark.skipif(os.name != "posix", reason="file modes are POSIX")
def test_an_index_left_readable_by_an_earlier_version_is_tightened(tmp_path: Path) -> None:
    path = tmp_path / "index.db"
    open_index(path).close()
    path.chmod(0o644)

    open_index(path).close()

    assert stat.S_IMODE(path.stat().st_mode) == 0o600


_TRY_THE_LOCK = """
import fcntl, os, sys
fd = os.open(sys.argv[1], os.O_RDWR)
try:
    fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB, 1, 100)
except OSError:
    sys.exit(7)
"""


@pytest.mark.skipif(os.name != "posix", reason="POSIX record locks")
def test_opening_the_index_again_does_not_drop_the_locks_other_connections_hold(tmp_path: Path) -> None:
    """Every scan opens the index while requests have it open. On Linux, closing any descriptor of a file releases all
    of the process's locks on it, so an extra open-and-close in `open_index` (to tighten the mode) took the locks away
    from the other connections: they failed with `disk I/O error` and the WAL was deleted from under them. SQLite never
    locks bytes 0-0x3fffffff, so a lock there stands for any of the locks a connection holds."""
    path = tmp_path / "index.db"
    first = open_index(path)
    held = os.open(path, os.O_RDONLY)
    try:
        fcntl.lockf(held, fcntl.LOCK_SH, 1, 100)

        open_index(path).close()

        probe = subprocess.run(  # noqa: S603 - this interpreter running the constant above
            [sys.executable, "-c", _TRY_THE_LOCK, str(path)], check=False
        )
        assert probe.returncode == 7, "the lock this process holds was released by opening the index again"
    finally:
        os.close(held)
        first.close()
