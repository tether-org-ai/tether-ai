"""The `move` and `rmdir` actions (ADR-21): history moves into a shared folder and the profiles link to it. Nothing is
copied and nothing is deleted, so undo renames everything back."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from tether.domain.operations import FileAction, WritePlan
from tether.engine.engine import WriteFailed
from tether.engine.guards import PlanRefused

from .plans import plan_of
from .test_engine import Rig
from .test_snapshot import tree, write


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    write(made.agent / "a" / "projects" / "p" / "1.jsonl", b"one\n", mode=0o600)
    write(made.agent / "a" / "projects" / "p" / "memory" / "MEMORY.md", b"notes\n")
    write(made.agent / "b" / "projects" / "p" / "2.jsonl", b"two\n")
    (made.agent / "b" / "projects" / "empty").mkdir()
    yield made
    made.conn.close()


def move(source: Path, destination: Path) -> FileAction:
    return FileAction(kind="move", path=source, target=destination)


def rmdir(path: Path) -> FileAction:
    return FileAction(kind="rmdir", path=path)


def link(path: Path, target: Path) -> FileAction:
    return FileAction(kind="symlink", path=path, target=target)


def shared_of(rig: Rig) -> Path:
    return rig.agent.parent / "shared"


def share(rig: Rig) -> WritePlan:
    a, b, shared = rig.agent / "a" / "projects", rig.agent / "b" / "projects", shared_of(rig)
    return plan_of(
        move(a / "p" / "1.jsonl", shared / "p" / "1.jsonl"),
        move(a / "p" / "memory" / "MEMORY.md", shared / "p" / "memory" / "MEMORY.md"),
        move(b / "p" / "2.jsonl", shared / "p" / "2.jsonl"),
        rmdir(a / "p" / "memory"),
        rmdir(a / "p"),
        rmdir(a),
        rmdir(b / "p"),
        rmdir(b / "empty"),
        rmdir(b),
        link(a, shared),
        link(b, shared),
        projects=[shared],
    )


def whole(rig: Rig) -> dict[str, tuple[str, int]]:
    return tree(rig.agent.parent / "agent")


def test_history_is_moved_and_linked_without_a_copy(rig: Rig) -> None:
    session = rig.agent / "a" / "projects" / "p" / "1.jsonl"
    inode = session.stat().st_ino
    plan = share(rig)

    assert rig.snapshots.size_for(plan.actions) == 0
    done = rig.engine.apply(plan)

    assert done.status == "applied"
    assert (shared_of(rig) / "p" / "1.jsonl").stat().st_ino == inode, "renamed, not copied"
    assert (rig.agent / "a" / "projects").readlink() == shared_of(rig)
    assert (rig.agent / "b" / "projects" / "p" / "1.jsonl").read_text() == "one\n"
    assert list((rig.snapshots.folder(done.id) / "files").iterdir()) == []


def test_undo_renames_everything_back(rig: Rig) -> None:
    before = whole(rig)
    session = rig.agent / "a" / "projects" / "p" / "1.jsonl"
    inode, changed = session.stat().st_ino, session.stat().st_mtime_ns
    done = rig.engine.apply(share(rig))

    rig.engine.undo(done.id)

    assert whole(rig) == before
    assert (session.stat().st_ino, session.stat().st_mtime_ns) == (inode, changed)
    assert not shared_of(rig).exists()


def test_what_was_added_to_a_moved_file_goes_back_with_it(rig: Rig) -> None:
    done = rig.engine.apply(share(rig))
    with (shared_of(rig) / "p" / "1.jsonl").open("a") as handle:
        handle.write("later\n")

    rig.engine.undo(done.id)

    assert (rig.agent / "a" / "projects" / "p" / "1.jsonl").read_text() == "one\nlater\n"


def test_a_file_removed_since_stops_the_undo_unless_forced(rig: Rig) -> None:
    done = rig.engine.apply(share(rig))
    (shared_of(rig) / "p" / "2.jsonl").unlink()

    with pytest.raises(PlanRefused) as refused:
        rig.engine.undo(done.id)
    assert refused.value.code == "HASH_CONFLICT"

    rig.engine.undo(done.id, force=True)
    assert (rig.agent / "a" / "projects" / "p" / "1.jsonl").read_text() == "one\n"
    assert not (rig.agent / "b" / "projects").is_symlink()


def test_an_undo_can_itself_be_undone(rig: Rig) -> None:
    done = rig.engine.apply(share(rig))
    shared = tree(shared_of(rig))
    undone = rig.engine.undo(done.id)

    rig.engine.undo(undone.id)

    assert (rig.agent / "a" / "projects").readlink() == shared_of(rig)
    assert tree(shared_of(rig)) == shared


def test_a_link_replaced_by_a_folder_with_files_is_never_removed(rig: Rig) -> None:
    lonely = rig.agent / "c"
    lonely.mkdir()
    plan = share(rig)
    plan = plan.model_copy(update={"actions": [*plan.actions, link(lonely / "projects", shared_of(rig))]})
    done = rig.engine.apply(plan)
    (lonely / "projects").unlink()
    write(lonely / "projects" / "p" / "mine.jsonl", b"mine\n")

    with pytest.raises((PlanRefused, WriteFailed)):
        rig.engine.undo(done.id, force=True)

    assert (lonely / "projects" / "p" / "mine.jsonl").read_text() == "mine\n"


def test_a_move_onto_a_file_or_from_nothing_is_refused(rig: Rig) -> None:
    a = rig.agent / "a" / "projects" / "p"
    for action in (move(a / "1.jsonl", rig.agent / "b" / "projects" / "p" / "2.jsonl"), move(a / "no", a / "yes")):
        with pytest.raises(PlanRefused) as refused:
            rig.engine.apply(plan_of(action))
        assert refused.value.code == "HASH_CONFLICT"


def test_a_move_out_of_the_allowed_folders_is_refused(rig: Rig) -> None:
    action = move(rig.agent / "a" / "projects" / "p" / "1.jsonl", shared_of(rig) / "1.jsonl")

    with pytest.raises(PlanRefused) as refused:
        rig.engine.apply(plan_of(action))

    assert refused.value.code == "PATH_NOT_ALLOWED"


def test_a_folder_that_is_not_empty_is_not_removed_and_all_goes_back(rig: Rig) -> None:
    before = whole(rig)
    a = rig.agent / "a" / "projects"
    plan = plan_of(move(a / "p" / "1.jsonl", a / "1.jsonl"), rmdir(a / "p"))

    with pytest.raises(WriteFailed):
        rig.engine.apply(plan)

    assert whole(rig) == before


@pytest.mark.parametrize(
    "point", ["after_snapshot", "after_action:1", "after_action:6", "after_action:10", "after_record"]
)
def test_a_crash_part_way_is_recovered(rig: Rig, point: str, monkeypatch: pytest.MonkeyPatch) -> None:
    before = whole(rig)
    monkeypatch.setenv("TETHER_DEV", "1")
    monkeypatch.setenv("TETHER_FAULT", f"{point}:raise")
    monkeypatch.setattr(rig.engine, "_roll_back", lambda _op, error: error)  # as if the process had died

    with pytest.raises(Exception, match=point):
        rig.engine.apply(share(rig))
    os.environ.pop("TETHER_FAULT")
    rig.engine.recover()

    assert whole(rig) == before
    assert not shared_of(rig).exists()
