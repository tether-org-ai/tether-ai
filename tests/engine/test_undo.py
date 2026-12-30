"""Undo: put back what an operation changed, from its snapshot (SDD 8.7, FR-SAFE-06)."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from tether.domain.operations import FileAction, LiveStatus
from tether.engine.guards import PlanRefused

from .plans import create, plan_of, query
from .test_engine import Rig
from .test_engine import replace as replace_action
from .test_snapshot import tree, write


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    made.conn.close()


def a_busy_change(rig: Rig) -> tuple[str, dict[str, tuple[str, int]]]:
    """Replace a file, delete a folder with a script in it, create a file in new folders."""
    write(rig.agent / "config.toml", b"before", mode=0o640)
    write(rig.agent / "skill" / "SKILL.md", b"a skill")
    write(rig.agent / "skill" / "run.sh", b"#!/bin/sh", mode=0o755)
    before = tree(rig.agent)
    plan = plan_of(
        replace_action(rig.agent / "config.toml", b"after"),
        FileAction(kind="delete", path=rig.agent / "skill", expected_hash=_state(rig.agent / "skill")),
        create(rig.agent / "sessions" / "2026" / "a.jsonl", b"new"),
    )
    return rig.engine.apply(plan).id, before


def _state(path: Path) -> str:
    from tether.engine.files import state_of

    return state_of(path)


def test_apply_then_undo_leaves_identical_bytes_modes_and_folders(rig: Rig) -> None:
    op_id, before = a_busy_change(rig)
    assert tree(rig.agent) != before

    undone = rig.engine.undo(op_id)

    assert tree(rig.agent) == before
    assert (undone.status, undone.undo_of) == ("applied", op_id)
    assert rig.journal.get(op_id).status == "undone"
    assert undone.plan.title == "Undo: A test change"


def test_an_undo_can_itself_be_undone(rig: Rig) -> None:
    op_id, _ = a_busy_change(rig)
    after = tree(rig.agent)

    redo = rig.engine.undo(rig.engine.undo(op_id).id)

    assert tree(rig.agent) == after
    assert redo.undo_of is not None


def test_a_change_cannot_be_undone_twice_or_when_it_never_happened(rig: Rig) -> None:
    op_id, _ = a_busy_change(rig)
    rig.engine.undo(op_id)
    rig.problems = ["bad"]
    with pytest.raises(Exception, match="bad"):
        rig.engine.apply(plan_of(create(rig.agent / "x")))
    (failed,) = [op for op in rig.journal.history() if op.status == "rolled_back"]

    for operation in (op_id, failed.id):
        with pytest.raises(PlanRefused) as caught:
            rig.engine.undo(operation)
        assert caught.value.code == "UNSUPPORTED"


def test_files_changed_since_are_named_and_undo_waits_for_a_forced_yes(rig: Rig) -> None:
    op_id, _ = a_busy_change(rig)
    (rig.agent / "config.toml").write_text("edited since by someone")

    with pytest.raises(PlanRefused) as caught:
        rig.engine.undo(op_id)

    assert caught.value.code == "HASH_CONFLICT"
    assert caught.value.paths == [rig.agent / "config.toml"]
    assert (rig.agent / "config.toml").read_text() == "edited since by someone"
    assert rig.journal.get(op_id).status == "applied"

    rig.engine.undo(op_id, force=True)

    assert (rig.agent / "config.toml").read_text() == "before"
    assert rig.journal.get(op_id).status == "undone"


def test_a_running_agent_blocks_an_undo_too(rig: Rig) -> None:
    op_id, _ = a_busy_change(rig)
    rig.status = LiveStatus(live=True, reasons=["Codex is running (pid 41)"])

    with pytest.raises(PlanRefused) as caught:
        rig.engine.undo(op_id)

    assert caught.value.code == "LIVE_TARGET"
    assert rig.journal.get(op_id).status == "applied"


def test_a_snapshot_that_was_cleaned_up_means_no_undo(rig: Rig) -> None:
    op_id, _ = a_busy_change(rig)
    rig.snapshots.delete(op_id)

    with pytest.raises(PlanRefused) as caught:
        rig.engine.undo(op_id)

    assert caught.value.code == "NOT_FOUND"


def test_a_failed_undo_leaves_the_files_as_they_were(rig: Rig, monkeypatch: pytest.MonkeyPatch) -> None:
    op_id, _ = a_busy_change(rig)
    after = tree(rig.agent)
    real_restore = rig.snapshots.restore
    calls: list[str] = []

    def restore(target: str) -> None:
        calls.append(target)
        if target == op_id:
            raise OSError("disk full")
        real_restore(target)

    monkeypatch.setattr(rig.snapshots, "restore", restore)
    with pytest.raises(Exception, match="disk full"):
        rig.engine.undo(op_id)

    assert tree(rig.agent) == after
    assert rig.journal.get(op_id).status == "applied"


def test_a_database_comes_back_through_sqlite(rig: Rig) -> None:
    path = rig.agent / "state.sqlite"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE threads (id TEXT)")
    conn.execute("INSERT INTO threads VALUES ('one')")
    conn.commit()
    conn.close()
    plan = plan_of(FileAction(kind="sqlite", path=path, sql=[("DELETE FROM threads", ())]))
    op_id = rig.engine.apply(plan).id

    rig.engine.undo(op_id)

    assert query(path, "SELECT id FROM threads") == [("one",)]


def a_database() -> bytes:
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.execute("CREATE TABLE said (text TEXT)")
        conn.execute("INSERT INTO said VALUES ('hello')")
        conn.commit()
        return conn.serialize()


def test_a_database_a_write_made_is_compared_by_what_it_holds(rig: Rig) -> None:
    """A later change that was itself undone leaves the same rows in other bytes, and the first change still undoes."""
    path = rig.agent / "session.sqlite"
    made = rig.engine.apply(plan_of(create(path, a_database())))
    original = path.read_bytes()
    change = FileAction(kind="sqlite", path=path, sql=[("UPDATE said SET text = ?", ("changed",))])
    rig.engine.undo(rig.engine.apply(plan_of(change)).id)
    assert path.read_bytes() != original, "the rows are back, the bytes are not"

    rig.engine.undo(made.id)

    assert not path.exists()


def test_a_database_a_write_made_and_someone_went_on_with_asks_first(rig: Rig) -> None:
    path = rig.agent / "session.sqlite"
    made = rig.engine.apply(plan_of(create(path, a_database())))
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("INSERT INTO said VALUES ('and more')")
        conn.commit()

    with pytest.raises(PlanRefused) as refused:
        rig.engine.undo(made.id)

    assert refused.value.code == "HASH_CONFLICT"
