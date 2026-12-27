"""The server's own threads: a damaged index is emptied and filled again, without a restart (SDD 7.3)."""

import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.damage import damage_table
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.infra import history_db
from tether.infra.settings import Settings
from tether.services.background import Background
from tether.services.container import Services, build_services


@pytest.fixture
def services(fixture_home: Callable[..., Path], tmp_path: Path) -> Services:
    adapter = ClaudeAdapter(home=fixture_home("claude/2.1.339"), env={}, platform="linux")
    registry = Registry(adapters={"claude": LoadedAdapter("claude", adapter, set(adapter.capabilities))})
    made = build_services(Settings(home=tmp_path / "tether-home"), registry)
    history_db.migrate(made.data.history_db, "0.0.0")
    return made


def scan(services: Services) -> None:
    scanner = services.new_scanner()
    scanner.scan_all()
    scanner.conn.close()


def count(services: Services) -> int:
    with services.index() as conn:
        return int(conn.execute("SELECT count(*) FROM sessions").fetchone()[0])


def wait_for(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 10
    while not condition():
        assert time.monotonic() < deadline, "it did not happen in time"
        time.sleep(0.02)


def damage_error(services: Services) -> sqlite3.DatabaseError:
    try:
        with services.index() as conn:
            conn.execute("SELECT * FROM sessions").fetchall()  # a count reads an index of the table, not the table
    except sqlite3.DatabaseError as error:
        return error
    raise AssertionError("the index is not damaged")


@pytest.mark.parametrize("table", ["sessions", "profiles", "skills", "messages_fts_data"])
def test_a_first_scan_that_meets_damage_empties_the_index_and_scans_again(services: Services, table: str) -> None:
    scan(services)
    before = count(services)
    assert before > 0
    damage_table(services.data.index_db, table)
    background = Background(services, watch=False)

    background.start()
    wait_for(lambda: not background.state.running and background.state.finished_at is not None and background.idle)
    background.stop()

    assert background.state.error is None
    assert count(services) == before


def test_damage_met_elsewhere_is_repaired_and_everything_is_scanned_again(services: Services) -> None:
    scan(services)
    before = count(services)
    damage_table(services.data.index_db, "sessions")
    background = Background(services, watch=False)

    assert background.repair(damage_error(services))

    wait_for(lambda: background.idle)
    background.stop()
    assert count(services) == before


def test_an_error_that_is_not_the_index_being_damaged_repairs_nothing(services: Services) -> None:
    scan(services)
    before = count(services)
    background = Background(services, watch=False)
    elsewhere = sqlite3.DatabaseError("database disk image is malformed")
    elsewhere.sqlite_errorcode = sqlite3.SQLITE_CORRUPT  # another database's, such as history.db

    assert not background.repair(elsewhere)
    assert not background.repair(sqlite3.OperationalError("database is locked"))

    assert count(services) == before


def test_an_index_damaged_again_soon_is_left_and_says_what_to_look_for(services: Services) -> None:
    scan(services)
    background = Background(services, watch=False)
    damage_table(services.data.index_db, "sessions")
    assert background.repair(damage_error(services))
    wait_for(lambda: background.idle)

    damage_table(services.data.index_db, "sessions")
    assert not background.repair(damage_error(services))

    background.stop()
    assert background.state.error is not None
    assert "another copy of Tether.ai" in background.state.error


def give_up(services: Services, background: Background) -> None:
    """The index is damaged twice in a row, so the automatic repair leaves it."""
    damage_table(services.data.index_db, "sessions")
    assert background.repair(damage_error(services))
    wait_for(lambda: background.idle)
    damage_table(services.data.index_db, "sessions")
    assert not background.repair(damage_error(services))
    assert background.state.error is not None


def test_a_rebuild_that_is_asked_for_reads_everything_again(services: Services) -> None:
    scan(services)
    before = count(services)
    with services.index() as conn:
        conn.execute("UPDATE sessions SET title = 'out of date'")
    background = Background(services, watch=False)

    background.rebuild_index()

    wait_for(lambda: background.idle)
    background.stop()
    assert count(services) == before
    with services.index() as conn:
        assert conn.execute("SELECT count(*) FROM sessions WHERE title = 'out of date'").fetchone()[0] == 0


def test_a_rebuild_that_is_asked_for_works_after_the_automatic_repair_gave_up(services: Services) -> None:
    scan(services)
    before = count(services)
    background = Background(services, watch=False)
    give_up(services, background)

    background.rebuild_index()

    wait_for(lambda: background.idle)
    background.stop()
    assert background.state.error is None
    assert count(services) == before


def test_a_rebuild_starts_file_watching_again_at_once(services: Services) -> None:
    """Without it the notice "File watching failed" stays for a minute or more after the index is sound again."""
    background = Background(services)
    background.start()
    wait_for(lambda: background.idle and background.state.finished_at is not None)
    before = count(services)
    give_up(services, background)
    failed = background.watcher
    assert failed is not None
    transcript = next(iter(sorted(services.registry.adapters["claude"].adapter.detect()[0].root.rglob("*.jsonl"))))

    def noticed() -> bool:
        with transcript.open("a", encoding="utf-8") as file:
            file.write("\n")
        time.sleep(0.3)
        return failed.degraded

    wait_for(noticed)

    background.rebuild_index()

    wait_for(lambda: background.idle)
    assert background.watcher is not None
    assert background.watcher is not failed
    assert not background.watcher.degraded
    assert count(services) == before
    background.stop()
