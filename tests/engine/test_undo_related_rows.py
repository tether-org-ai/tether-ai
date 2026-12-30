"""Undo of rows that other rows point to: what the agent added to them since, and what others came to use."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from tether.domain.operations import FileAction
from tether.engine.guards import PlanRefused

from .plans import plan_of, query
from .test_engine import Rig

ADD: list[tuple[str, tuple[object, ...]]] = [
    ("INSERT OR IGNORE INTO project VALUES (?)", ("p1",)),
    ("INSERT OR IGNORE INTO folder VALUES (?, ?)", ("/work", "p1")),
    ("INSERT INTO session VALUES (?, ?)", ("s1", "p1")),
    ("INSERT INTO message VALUES (?, ?)", ("m1", "s1")),
]


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    made.conn.close()


@pytest.fixture
def database(rig: Rig) -> Path:
    path = rig.agent / "related.db"
    with closing(sqlite3.connect(path)) as db:
        db.executescript(
            """
            CREATE TABLE project (id TEXT PRIMARY KEY);
            CREATE TABLE folder (path TEXT PRIMARY KEY, project_id TEXT REFERENCES project ON DELETE CASCADE);
            CREATE TABLE session (id TEXT PRIMARY KEY, project_id TEXT REFERENCES project(id) ON DELETE CASCADE);
            CREATE TABLE message (id TEXT PRIMARY KEY, session_id TEXT REFERENCES session(id) ON DELETE CASCADE);
            """
        )
        db.commit()
    return path


def agent(path: Path, statement: str) -> None:
    with closing(sqlite3.connect(path)) as db:
        db.execute(statement)
        db.commit()


def all_of(path: Path) -> list[object]:
    return [query(path, f"SELECT * FROM {t} ORDER BY 1") for t in ("project", "folder", "session", "message")]  # noqa: S608


@pytest.mark.parametrize("private", [False, True])
def test_everything_added_goes_when_nobody_used_it(rig: Rig, database: Path, private: bool) -> None:
    done = rig.engine.apply(plan_of(FileAction(kind="sqlite", path=database, sql=ADD, private=private)))
    assert all_of(database) == [[("p1",)], [("/work", "p1")], [("s1", "p1")], [("m1", "s1")]]

    rig.engine.undo(done.id)

    assert all_of(database) == [[], [], [], []]


def test_a_shared_row_that_others_came_to_use_stays(rig: Rig, database: Path) -> None:
    done = rig.engine.apply(plan_of(FileAction(kind="sqlite", path=database, sql=ADD)))
    agent(database, "INSERT INTO session VALUES ('theirs', 'p1')")

    undone = rig.engine.undo(done.id)
    assert all_of(database) == [[("p1",)], [("/work", "p1")], [("theirs", "p1")], []]

    rig.engine.undo(undone.id)
    assert all_of(database)[2:] == [[("s1", "p1"), ("theirs", "p1")], [("m1", "s1")]]


def test_a_row_that_was_there_before_is_not_the_changes_to_remove(rig: Rig, database: Path) -> None:
    agent(database, "INSERT INTO project VALUES ('p1')")
    done = rig.engine.apply(plan_of(FileAction(kind="sqlite", path=database, sql=ADD)))

    rig.engine.undo(done.id)

    assert all_of(database) == [[("p1",)], [], [], []]


def test_a_session_the_agent_went_on_with_stops_the_undo_unless_forced(rig: Rig, database: Path) -> None:
    done = rig.engine.apply(plan_of(FileAction(kind="sqlite", path=database, sql=ADD)))
    agent(database, "INSERT INTO message VALUES ('theirs', 's1')")

    with pytest.raises(PlanRefused) as refused:
        rig.engine.undo(done.id)
    assert refused.value.code == "HASH_CONFLICT"

    undone = rig.engine.undo(done.id, force=True)
    assert query(database, "SELECT id FROM session") == []
    rig.engine.undo(undone.id)
    assert query(database, "SELECT id FROM message ORDER BY id") == [("m1",), ("theirs",)]
