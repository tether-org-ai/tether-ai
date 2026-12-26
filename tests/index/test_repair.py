"""A damaged index is a cache that can be emptied and filled again (SDD 7.1)."""

import sqlite3
from pathlib import Path

import pytest

from tests.damage import damage_table
from tether.index import db


@pytest.fixture
def index(tmp_path: Path) -> Path:
    path = tmp_path / "index.db"
    conn = db.open_index(path)
    conn.execute("INSERT INTO messages_fts (text, session_key) VALUES ('hello', 'k')")
    conn.close()
    return path


def the_error(path: Path) -> sqlite3.DatabaseError:
    conn = db.connect(path)
    with pytest.raises(sqlite3.DatabaseError) as caught:
        conn.execute("SELECT * FROM sessions").fetchall()
    conn.close()
    return caught.value


def test_a_healthy_index_is_not_damaged(index: Path) -> None:
    assert not db.is_damaged(index)


@pytest.mark.parametrize("table", ["sessions", "skills", "messages_fts_data"])
def test_damage_in_any_table_is_found_and_emptying_the_index_ends_it(index: Path, table: str) -> None:
    damage_table(index, table)
    assert db.is_damaged(index)

    db.empty(index)

    assert not db.is_damaged(index)
    conn = db.open_index(index)
    assert conn.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    conn.close()


def test_a_connection_that_is_open_meanwhile_goes_on_with_the_emptied_index(index: Path) -> None:
    damage_table(index, "sessions")
    open_meanwhile = db.connect(index)

    db.empty(index)

    open_meanwhile.execute("INSERT INTO meta (key, value) VALUES ('later', '1')")
    fresh = db.connect(index)
    assert fresh.execute("SELECT value FROM meta WHERE key = 'later'").fetchone()[0] == "1"
    fresh.close()
    open_meanwhile.close()


def test_a_file_too_damaged_to_open_is_replaced(index: Path) -> None:
    index.write_bytes(b"\xff" * 8192)
    assert db.is_damaged(index)

    db.empty(index)

    assert not db.is_damaged(index)


def test_only_damage_counts_as_damage(index: Path) -> None:
    damage_table(index, "sessions")
    assert db.says_damaged(the_error(index))
    assert not db.says_damaged(sqlite3.OperationalError("database is locked"))
    assert not db.says_damaged(ValueError("something else"))
