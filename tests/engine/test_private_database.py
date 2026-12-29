"""A database that also holds credentials: the snapshot keeps the changed rows and nothing else of it (ADR-19)."""

import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from tests.adapters.fake_database import TOKEN, add_message, make_database
from tether.domain.operations import FileAction
from tether.engine import faults
from tether.engine.engine import WriteFailed
from tether.engine.guards import PlanRefused

from .plans import plan_of, query
from .test_engine import Rig

DELETE: list[tuple[str, tuple[object, ...]]] = [
    ("DELETE FROM message WHERE session_id = ?", ("ses-00000000",)),
    ("DELETE FROM session WHERE id = ?", ("ses-00000000",)),
]
EVERYTHING = "SELECT * FROM session LEFT JOIN message ON session_id = session.id ORDER BY session.id, seq"


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    made.conn.close()


@pytest.fixture
def database(rig: Rig) -> Path:
    return make_database(rig.agent)


def change(path: Path, sql: list[tuple[str, tuple[object, ...]]]) -> FileAction:
    return FileAction(kind="sqlite", path=path, sql=sql, private=True)


def holding_the_token(folder: Path) -> list[Path]:
    return [p for p in folder.rglob("*") if p.is_file() and TOKEN.encode() in p.read_bytes()]


@pytest.mark.parametrize("running", [False, True])
def test_a_token_reaches_no_file_of_ours_and_every_row_comes_back(
    rig: Rig, database: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, running: bool
) -> None:
    temporary = tmp_path / "tmp"
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    before = query(database, EVERYTHING)
    with closing(sqlite3.connect(database)) as agent:
        if running:  # the agent has it open, so its log and index are there
            agent.execute("UPDATE credential SET id = 'c2'")
            agent.commit()

        done = rig.engine.apply(plan_of(change(database, DELETE)))
        assert query(database, "SELECT count(*) FROM session") == [(1,)]
        assert holding_the_token(rig.data) == []
        assert holding_the_token(temporary) == []

        undone = rig.engine.undo(done.id)
        assert query(database, EVERYTHING) == before
        rig.engine.undo(undone.id)
        assert query(database, "SELECT count(*) FROM session") == [(1,)]
    assert holding_the_token(rig.data) == []
    assert query(database, "SELECT value FROM credential") == [(TOKEN,)]


def test_what_the_agent_wrote_since_stays(rig: Rig, database: Path) -> None:
    done = rig.engine.apply(plan_of(change(database, DELETE)))
    add_message(database, "ses-00000001", "later")

    rig.engine.undo(done.id)

    assert query(database, "SELECT count(*) FROM message WHERE session_id = 'ses-00000001'") == [(4,)]
    assert query(database, "SELECT count(*) FROM message WHERE session_id = 'ses-00000000'") == [(3,)]


@pytest.mark.parametrize(
    "sql", [("DELETE FROM no_such_table", ()), ("SELECT 1", ())], ids=["cannot be tried", "writes nothing"]
)
def test_a_change_whose_rows_are_unknown_is_not_made(
    rig: Rig, database: Path, sql: tuple[str, tuple[object, ...]]
) -> None:
    before = query(database, EVERYTHING)

    with pytest.raises(PlanRefused, match="also holds sign-ins") as refused:
        rig.engine.apply(plan_of(change(database, [sql])))

    assert refused.value.code == "UNSUPPORTED"
    assert query(database, EVERYTHING) == before
    assert rig.snapshots.ids() == []
    assert rig.journal.history(10) == []


def test_a_failure_at_every_point_puts_the_rows_back(rig: Rig, database: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = query(database, EVERYTHING)
    monkeypatch.setenv("TETHER_DEV", "1")
    for point in ("after_snapshot", "after_start", "after_action:1", "after_record", "before_commit"):
        monkeypatch.setenv("TETHER_FAULT", point)
        with pytest.raises((WriteFailed, faults.FaultInjected)):
            rig.engine.apply(plan_of(change(database, DELETE)))
        assert query(database, EVERYTHING) == before, point
    assert holding_the_token(rig.data) == []


def test_a_database_that_is_gone_is_a_failed_undo_and_not_a_new_file(rig: Rig, database: Path) -> None:
    done = rig.engine.apply(plan_of(change(database, DELETE)))
    database.unlink()

    with pytest.raises((PlanRefused, WriteFailed, OSError)):
        rig.engine.undo(done.id, force=True)

    assert not database.exists()
