"""Undo in files an agent keeps writing to: a database gets back only the rows the change touched, and a log keeps the
lines added since (FR-SAFE-06, SDD 8.7)."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from tether.domain.operations import FileAction
from tether.engine.guards import PlanRefused
from tether.infra.fingerprint import state_of

from .plans import create, plan_of, query
from .test_engine import Rig

ALL = "SELECT id, name, seen FROM threads ORDER BY id"


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    made.conn.close()


@pytest.fixture
def database(rig: Rig) -> Path:
    path = rig.agent / "state.sqlite"
    run(
        path,
        "CREATE TABLE threads (id TEXT PRIMARY KEY, name TEXT COLLATE NOCASE, seen INTEGER, extra BLOB)",
        "INSERT INTO threads VALUES ('one', 'First', 1, x'00ff'), ('two', 'Second', 1, NULL)",
    )
    return path


def run(path: Path, *statements: str) -> None:
    with closing(sqlite3.connect(path)) as conn:
        for text in statements:
            conn.execute(text)
        conn.commit()


def change(rig: Rig, path: Path, *sql: tuple[str, tuple[object, ...]]) -> str:
    return rig.engine.apply(plan_of(FileAction(kind="sqlite", path=path, sql=list(sql)))).id


def test_a_deleted_row_comes_back_and_what_the_agent_wrote_since_stays(rig: Rig, database: Path) -> None:
    op_id = change(rig, database, ("DELETE FROM threads WHERE id = ?", ("one",)))
    run(
        database, "INSERT INTO threads VALUES ('three', 'Third', 1, NULL)", "UPDATE threads SET seen = 9 WHERE id='two'"
    )

    rig.engine.undo(op_id)

    assert query(database, ALL) == [("one", "First", 1), ("three", "Third", 1), ("two", "Second", 9)]
    assert query(database, "SELECT extra FROM threads WHERE id = 'one'") == [(b"\x00\xff",)]


def test_an_added_row_goes_even_when_the_agent_filled_in_more_of_it(rig: Rig, database: Path) -> None:
    op_id = change(rig, database, ("INSERT INTO threads (id, name) VALUES (?, ?)", ("new", "New")))
    run(database, "UPDATE threads SET seen = 5 WHERE id = 'new'")

    rig.engine.undo(op_id)

    assert query(database, "SELECT id FROM threads ORDER BY id") == [("one",), ("two",)]


def test_only_the_columns_the_change_set_go_back(rig: Rig, database: Path) -> None:
    op_id = change(rig, database, ("UPDATE threads SET name = ? WHERE id = ?", ("FIRST", "one")))
    run(database, "UPDATE threads SET seen = 7 WHERE id = 'one'")

    rig.engine.undo(op_id)

    assert query(database, ALL)[0] == ("one", "First", 7)


def test_a_value_changed_again_since_stops_the_undo_unless_forced(rig: Rig, database: Path) -> None:
    op_id = change(rig, database, ("UPDATE threads SET name = ? WHERE id = ?", ("Mine", "one")))
    run(database, "UPDATE threads SET name = 'Theirs' WHERE id = 'one'", "UPDATE threads SET seen = 9 WHERE id = 'two'")

    with pytest.raises(PlanRefused) as caught:
        rig.engine.undo(op_id)
    assert (caught.value.code, caught.value.paths) == ("HASH_CONFLICT", [database])

    rig.engine.undo(op_id, force=True)
    assert query(database, ALL) == [("one", "First", 1), ("two", "Second", 9)]


def test_a_row_the_agent_made_again_stops_the_undo(rig: Rig, database: Path) -> None:
    op_id = change(rig, database, ("DELETE FROM threads WHERE id = ?", ("one",)))
    run(database, "INSERT INTO threads VALUES ('one', 'Made again', 2, NULL)")

    with pytest.raises(PlanRefused):
        rig.engine.undo(op_id)


def test_the_undo_of_a_database_change_can_be_undone(rig: Rig, database: Path) -> None:
    op_id = change(rig, database, ("DELETE FROM threads WHERE id = ?", ("one",)))
    undo_id = rig.engine.undo(op_id).id
    run(database, "INSERT INTO threads VALUES ('three', 'Third', 1, NULL)")

    rig.engine.undo(undo_id)

    assert query(database, "SELECT id FROM threads ORDER BY id") == [("three",), ("two",)]


def test_a_trigger_does_not_change_what_comes_back(rig: Rig, database: Path) -> None:
    run(
        database,
        "CREATE TRIGGER fill AFTER INSERT ON threads WHEN NEW.seen = 1 BEGIN"
        " UPDATE threads SET seen = 100 WHERE id = NEW.id; END",
    )
    op_id = change(rig, database, ("DELETE FROM threads WHERE id = ?", ("one",)))

    rig.engine.undo(op_id)

    assert query(database, ALL)[0] == ("one", "First", 1)


def test_a_failed_check_puts_back_the_rows_and_keeps_the_agents(rig: Rig, database: Path) -> None:
    def the_agent_writes_then_it_fails(_plan: object) -> list[str]:
        run(database, "INSERT INTO threads VALUES ('three', 'Third', 1, NULL)")
        return ["it does not read back"]

    rig.engine.verify = the_agent_writes_then_it_fails
    with pytest.raises(Exception, match="does not read back"):
        change(rig, database, ("DELETE FROM threads WHERE id = ?", ("one",)))

    assert query(database, "SELECT id FROM threads ORDER BY id") == [("one",), ("three",), ("two",)]


def index_change(rig: Rig, content: bytes) -> tuple[Path, str]:
    path = rig.agent / "session_index.jsonl"
    if path.exists():
        action = FileAction(kind="replace", path=path, content=content, expected_hash=state_of(path), log=True)
    else:
        action = FileAction(kind="create", path=path, content=content, log=True)
    return path, rig.engine.apply(plan_of(action, create(rig.agent / "rollout.jsonl"))).id


def test_lines_added_to_a_log_since_are_kept(rig: Rig) -> None:
    (rig.agent / "session_index.jsonl").write_bytes(b"one\ntwo\n")
    path, op_id = index_change(rig, b"two\n")
    path.write_bytes(path.read_bytes() + b"three\n")

    undo_id = rig.engine.undo(op_id).id
    assert path.read_bytes() == b"one\ntwo\nthree\n"

    rig.engine.undo(undo_id)
    assert path.read_bytes() == b"two\nthree\n"


def test_a_log_the_change_made_keeps_only_what_was_added_since(rig: Rig) -> None:
    path, op_id = index_change(rig, b"mine\n")
    path.write_bytes(b"mine\ntheirs\n")

    rig.engine.undo(op_id)

    assert path.read_bytes() == b"theirs\n"


def test_a_log_that_was_rewritten_still_stops_the_undo(rig: Rig) -> None:
    (rig.agent / "session_index.jsonl").write_bytes(b"one\ntwo\n")
    path, op_id = index_change(rig, b"two\n")
    path.write_bytes(b"other\n")

    with pytest.raises(PlanRefused):
        rig.engine.undo(op_id)


def test_a_file_that_is_not_a_log_still_stops_the_undo_when_it_grew(rig: Rig) -> None:
    _path, op_id = index_change(rig, b"mine\n")
    (rig.agent / "rollout.jsonl").write_bytes(b"new\nand more\n")

    with pytest.raises(PlanRefused):
        rig.engine.undo(op_id)
