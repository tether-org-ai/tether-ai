"""Which session a transfer made from which: sending the same session again finds it (FR-SES-11)."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tests.engine.plans import create, plan_of
from tether.domain.operations import Operation
from tether.infra.history_db import migrate
from tether.services import transfers

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    path = tmp_path / "history.db"
    migrate(path, "0.1.0")
    with closing(sqlite3.connect(path)) as connection:
        yield connection


def applied(conn: sqlite3.Connection, op_id: str, target: str, digest: str, kind: str = "transfer") -> Operation:
    plan = plan_of(
        create(Path("/x")),
        kind=kind,
        provenance={
            "source_key": "claude:a",
            "target_profile_id": "codex:~/.codex",
            "target_key": target,
            "content_hash": digest,
        },
    )
    conn.execute(
        "INSERT INTO operations (id, kind, title, status, plan_json, started_at) VALUES (?,?,?,?,?,?)",
        (op_id, kind, "t", "applied", plan.model_dump_json(), NOW.isoformat()),
    )
    return Operation(id=op_id, plan=plan, status="applied", started_at=NOW, finished_at=NOW)


def test_the_newest_transfer_of_a_session_is_the_one_found_and_undoing_it_finds_the_one_before(
    conn: sqlite3.Connection,
) -> None:
    assert transfers.previous(conn, "claude:a", "codex:~/.codex") is None
    transfers.record(conn, applied(conn, "op1", "codex:one", "h1"), NOW)
    transfers.record(conn, applied(conn, "op2", "codex:one", "h2"), NOW + timedelta(minutes=1))

    assert transfers.previous(conn, "claude:a", "codex:~/.codex") == transfers.Earlier("codex:one", "h2")
    assert transfers.previous(conn, "claude:a", "claude:~/.claude") is None
    assert transfers.previous(conn, "claude:b", "codex:~/.codex") is None

    transfers.forget(conn, "op2")
    assert transfers.previous(conn, "claude:a", "codex:~/.codex") == transfers.Earlier("codex:one", "h1")
    transfers.forget(conn, "op1")
    assert transfers.previous(conn, "claude:a", "codex:~/.codex") is None


def test_only_an_applied_transfer_is_remembered(conn: sqlite3.Connection) -> None:
    transfers.record(conn, applied(conn, "op3", "codex:x", "h", kind="fork"), NOW)
    assert transfers.previous(conn, "claude:a", "codex:~/.codex") is None
