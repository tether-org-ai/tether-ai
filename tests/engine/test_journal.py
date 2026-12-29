"""The journal of changes in history.db (SDD 8.5)."""

import sqlite3
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest

from tether.domain.operations import OperationStatus
from tether.engine.journal import Journal, JournalError, new_id
from tether.infra import history_db

from .plans import NOW, create, plan_of


@pytest.fixture
def journal(tmp_path: Path) -> Iterator[Journal]:
    path = tmp_path / "history.db"
    history_db.migrate(path, "0.2.0")
    conn = history_db.connect(path)
    yield Journal(conn)
    conn.close()


def test_ids_sort_by_time_and_never_repeat() -> None:
    early, late = new_id(NOW), new_id(NOW + timedelta(milliseconds=1))

    assert len(early) == 26
    assert early < late
    assert new_id(NOW) != new_id(NOW)


def test_a_started_operation_is_applying_and_keeps_no_file_contents(journal: Journal, tmp_path: Path) -> None:
    plan = plan_of(create(tmp_path / "config.toml", b"token = 'sk-not-a-real-key'\n"))

    started = journal.start(plan, NOW)

    assert started.status == "applying"
    assert started.snapshot_id == started.id
    assert started.started_at == NOW
    assert started.finished_at is None
    assert journal.get(started.id) == started
    assert started.plan == plan.without_content()
    stored = journal.conn.execute("SELECT plan_json FROM operations").fetchone()[0]
    assert "sk-not-a-real-key" not in stored


@pytest.mark.parametrize("status", ["applied", "rolled_back", "failed"])
def test_an_applying_operation_ends_in_one_of_three_states(
    journal: Journal, tmp_path: Path, status: OperationStatus
) -> None:
    started = journal.start(plan_of(create(tmp_path / "a")), NOW)

    ended = journal.finish(started.id, status, NOW + timedelta(seconds=1), result={"files": 1}, error="why")

    assert ended.status == status
    assert ended.finished_at == NOW + timedelta(seconds=1)
    assert ended.result == {"files": 1}
    assert ended.error == "why"
    assert journal.get(started.id) == ended


@pytest.mark.parametrize(
    ("first", "then"),
    [("applied", "rolled_back"), ("rolled_back", "applied"), ("failed", "undone"), ("undone", "applied")],
)
def test_a_state_that_cannot_follow_is_refused(
    journal: Journal, tmp_path: Path, first: OperationStatus, then: OperationStatus
) -> None:
    started = journal.start(plan_of(create(tmp_path / "a")), NOW)
    if first == "undone":
        journal.finish(started.id, "applied", NOW)
        journal.mark_undone(started.id)
    else:
        journal.finish(started.id, first, NOW)

    with pytest.raises(JournalError):
        journal.finish(started.id, then, NOW)


def test_only_an_applied_operation_can_be_marked_undone(journal: Journal, tmp_path: Path) -> None:
    started = journal.start(plan_of(create(tmp_path / "a")), NOW)
    with pytest.raises(JournalError):
        journal.mark_undone(started.id)

    journal.finish(started.id, "applied", NOW)
    journal.mark_undone(started.id)

    assert journal.get(started.id).status == "undone"


def test_an_undo_records_which_operation_it_undid(journal: Journal, tmp_path: Path) -> None:
    first = journal.start(plan_of(create(tmp_path / "a")), NOW)
    second = journal.start(plan_of(create(tmp_path / "b")), NOW + timedelta(seconds=1), undo_of=first.id)

    assert journal.get(second.id).undo_of == first.id
    with pytest.raises(sqlite3.IntegrityError):
        journal.start(plan_of(create(tmp_path / "c")), NOW, undo_of="no-such-operation")


def test_the_history_is_newest_first_and_unfinished_ones_can_be_found(journal: Journal, tmp_path: Path) -> None:
    old = journal.start(plan_of(create(tmp_path / "a")), NOW)
    journal.finish(old.id, "applied", NOW)
    new = journal.start(plan_of(create(tmp_path / "b")), NOW + timedelta(seconds=1))

    assert [op.id for op in journal.history()] == [new.id, old.id]
    assert [op.id for op in journal.history(limit=1)] == [new.id]
    assert [op.id for op in journal.history(limit=1, offset=1)] == [old.id]
    assert [op.id for op in journal.unfinished()] == [new.id]


def test_an_unknown_operation_is_an_error(journal: Journal) -> None:
    with pytest.raises(JournalError, match="no operation"):
        journal.get("nope")


def test_the_changes_since_a_moment_are_all_found_however_many(journal: Journal, tmp_path: Path) -> None:
    for minute in range(30):
        started = journal.start(plan_of(create(tmp_path / f"{minute}")), NOW + timedelta(minutes=minute))
        journal.finish(started.id, "applied", NOW + timedelta(minutes=minute))
    still = journal.start(plan_of(create(tmp_path / "still")), NOW + timedelta(minutes=31))

    recent = journal.since(NOW + timedelta(minutes=10))

    assert [op.plan.actions[0].path.name for op in recent] == [str(n) for n in range(29, 9, -1)]
    assert still.id not in {op.id for op in recent}


def test_the_changes_of_a_batch_are_found_by_its_id_and_an_undo_is_not_one_of_them(
    journal: Journal, tmp_path: Path
) -> None:
    batch = new_id(NOW)
    together = [
        journal.start(plan_of(create(tmp_path / name), provenance={"batch": batch}), NOW + timedelta(seconds=n))
        for n, name in enumerate("ab")
    ]
    journal.start(plan_of(create(tmp_path / "c")), NOW)
    journal.start(plan_of(create(tmp_path / "a"), provenance={"batch": batch}), NOW, undo_of=together[0].id)

    assert [op.id for op in journal.of_batch(batch)] == [together[1].id, together[0].id]
    assert journal.find_batches(batch[:20].lower()) == [batch]
    assert journal.find_batches("ZZZZZZ") == []
