"""Retention: old and surplus snapshots are deleted, never the ones of unfinished or failed writes (FR-SAFE-08)."""

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest

from tether.domain.operations import FileAction
from tether.engine.retention import collect

from .plans import NOW, create, plan_of
from .test_engine import Rig, replace

GB = 1024**3


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    made.conn.close()


def make_operation(rig: Rig, name: str, age_days: float = 0, size: int = 10) -> str:
    """An applied operation whose snapshot is `age_days` old and holds about `size` bytes."""
    rig.now = NOW - timedelta(days=age_days)
    target = rig.agent / name
    target.write_bytes(b"x" * size)
    op = rig.engine.apply(plan_of(_replace(target)))
    return op.id


def _replace(path: Path) -> FileAction:
    return replace(path, b"y")


def run(rig: Rig, days: int = 30, gb: float = 2) -> list[str]:
    return [removed.op_id for removed in collect(rig.journal, rig.snapshots, now=NOW, days=days, gb=gb)]


def test_snapshots_older_than_the_limit_go_and_newer_ones_stay(rig: Rig) -> None:
    old = make_operation(rig, "a", age_days=31)
    recent = make_operation(rig, "b", age_days=29)

    assert run(rig) == [old]
    assert not rig.snapshots.folder(old).exists()
    assert rig.snapshots.folder(recent).exists()
    assert rig.journal.get(old).status == "applied"  # the history stays; only the undo is gone


def test_the_oldest_go_first_until_the_total_fits(rig: Rig) -> None:
    oldest = make_operation(rig, "a", age_days=3, size=3000)
    middle = make_operation(rig, "b", age_days=2, size=3000)
    newest = make_operation(rig, "c", age_days=1, size=3000)
    one = rig.snapshots.size(newest)

    removed = run(rig, gb=(one * 2 + 100) / GB)

    assert removed == [oldest]
    assert rig.snapshots.folder(middle).exists()
    assert rig.snapshots.folder(newest).exists()


def test_the_snapshot_of_an_unfinished_or_failed_write_is_never_deleted(rig: Rig) -> None:
    applying = make_operation(rig, "a", age_days=90)
    failed = make_operation(rig, "b", age_days=90)
    done = make_operation(rig, "c", age_days=90)
    rig.conn.execute("UPDATE operations SET status = 'applying', finished_at = NULL WHERE id = ?", (applying,))
    rig.conn.execute("UPDATE operations SET status = 'failed' WHERE id = ?", (failed,))

    assert run(rig, days=1, gb=1 / GB) == [done]
    assert rig.snapshots.folder(applying).exists()
    assert rig.snapshots.folder(failed).exists()


def test_a_snapshot_with_no_journal_row_is_old_news_after_the_limit(rig: Rig) -> None:
    orphan = rig.snapshots.take("01ORPHAN", [create(rig.agent / "a")], NOW - timedelta(days=40))

    assert run(rig) == [orphan.op_id]


def test_nothing_to_do_removes_nothing(rig: Rig) -> None:
    make_operation(rig, "a")

    assert run(rig) == []
