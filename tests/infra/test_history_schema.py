import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from tether.infra.history_db import migrate


@pytest.fixture
def db(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    path = tmp_path / "history.db"
    applied = migrate(path, "0.1.0")
    assert [m.name for m in applied] == ["operations", "auth", "shared_imports", "transfers"]
    conn = sqlite3.connect(path)
    yield conn
    conn.close()


def test_operations_journal_accepts_only_known_statuses(db: sqlite3.Connection) -> None:
    row = ("01J0", "delete", "Delete a session", "applying", "{}", "2026-12-14T10:00:00Z")
    db.execute("INSERT INTO operations (id, kind, title, status, plan_json, started_at) VALUES (?,?,?,?,?,?)", row)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO operations (id, kind, title, status, plan_json, started_at) VALUES (?,?,?,?,?,?)",
            ("01J1", "delete", "x", "half-done", "{}", "2026-12-14T10:00:00Z"),
        )


def test_there_can_be_only_one_admin(db: sqlite3.Connection) -> None:
    db.execute("INSERT INTO admin VALUES (1, 'admin', '$argon2id$...', 'now', 'now')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO admin VALUES (2, 'second', '$argon2id$...', 'now', 'now')")


def test_sign_in_sessions_store_only_hashes(db: sqlite3.Connection) -> None:
    columns = {r[1] for r in db.execute("PRAGMA table_info(auth_sessions)")}
    assert "id_hash" in columns
    assert not columns & {"id", "token", "cookie", "session_id"}


def test_an_import_is_remembered_by_the_session_it_made(db: sqlite3.Connection) -> None:
    row = ("k1", "01PKG", "Dana", "2026-12-18T10:00:00Z", "claude", "2026-12-18T11:00:00Z")
    sql = (
        "INSERT INTO shared_imports (session_key, package_id, shared_by, shared_at, source_agent, imported_at)"
        " VALUES (?,?,?,?,?,?)"
    )
    db.execute(sql, row)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(sql, row)


def test_a_transfer_is_remembered_by_its_operation(db: sqlite3.Connection) -> None:
    db.execute(
        "INSERT INTO operations (id, kind, title, status, plan_json, started_at) VALUES (?,?,?,?,?,?)",
        ("01OP", "transfer", "Send", "applied", "{}", "2026-12-20T10:00:00Z"),
    )
    row = ("01OP", "claude:a", "codex:~/.codex", "codex:b", "h", "2026-12-20T10:00:00Z")
    sql = (
        "INSERT INTO transfers (operation_id, source_key, target_profile_id, target_key, content_hash, transferred_at)"
        " VALUES (?,?,?,?,?,?)"
    )
    db.execute(sql, row)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(sql, row)
