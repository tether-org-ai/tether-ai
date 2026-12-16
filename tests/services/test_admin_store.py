import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from tether.infra import history_db
from tether.services.auth.store import AdminExists, AdminStore, UsernameError, normalise_username


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    path = tmp_path / "history.db"
    history_db.migrate(path, "0.0.0")
    connection = history_db.connect(path)
    yield connection
    connection.close()


class Clock:
    def __init__(self) -> None:
        self.ticks = 0

    def __call__(self) -> str:
        self.ticks += 1
        return f"2026-12-15T10:00:0{self.ticks}+00:00"


def test_there_is_no_admin_until_one_is_created(conn: sqlite3.Connection) -> None:
    store = AdminStore(conn)
    assert store.get() is None
    assert store.exists() is False


def test_creating_the_admin_stores_the_hash_and_the_time(conn: sqlite3.Connection) -> None:
    store = AdminStore(conn, Clock())
    admin = store.create("Yasser", "$argon2id$fake")
    assert (admin.username, admin.password_hash) == ("yasser", "$argon2id$fake")
    assert admin.created_at == admin.password_changed_at == "2026-12-15T10:00:01+00:00"
    assert store.get() == admin
    assert store.exists() is True


def test_a_second_admin_cannot_be_created(conn: sqlite3.Connection) -> None:
    store = AdminStore(conn)
    store.create("first", "hash-1")
    with pytest.raises(AdminExists):
        store.create("second", "hash-2")
    admin = store.get()
    assert admin is not None
    assert admin.username == "first"


def test_the_database_itself_refuses_a_second_row(conn: sqlite3.Connection) -> None:
    AdminStore(conn).create("first", "hash-1")
    insert = "INSERT INTO admin VALUES ({id}, 'x', 'h', 't', 't')"
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert.format(id=2))  # the CHECK (id = 1)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert.format(id=1))  # the primary key


def test_a_new_password_updates_the_change_time_but_an_upgrade_of_the_hash_does_not(conn: sqlite3.Connection) -> None:
    store = AdminStore(conn, Clock())
    store.create("yasser", "hash-1")
    store.set_password_hash("hash-2")
    after_change = store.get()
    assert after_change is not None
    assert (after_change.password_hash, after_change.password_changed_at) == ("hash-2", "2026-12-15T10:00:02+00:00")
    store.set_password_hash("hash-3", changed=False)
    after_upgrade = store.get()
    assert after_upgrade is not None
    assert (after_upgrade.password_hash, after_upgrade.password_changed_at) == ("hash-3", "2026-12-15T10:00:02+00:00")


def test_the_username_can_change(conn: sqlite3.Connection) -> None:
    store = AdminStore(conn)
    store.create("yasser", "h")
    assert store.set_username("  Admin.Two ") == "admin.two"
    admin = store.get()
    assert admin is not None
    assert admin.username == "admin.two"


@pytest.mark.parametrize("name", ["abc", "a" * 32, "a.b_c-d", "user01", "  Padded  "])
def test_good_usernames(name: str) -> None:
    assert normalise_username(name) == name.strip().lower()


@pytest.mark.parametrize("name", ["", "ab", "a" * 33, "has space", "emoji😀", "semi;colon", "slash/name", "é" * 5])
def test_bad_usernames(name: str) -> None:
    with pytest.raises(UsernameError):
        normalise_username(name)


def test_a_bad_username_changes_nothing(conn: sqlite3.Connection) -> None:
    store = AdminStore(conn)
    with pytest.raises(UsernameError):
        store.create("no", "h")
    assert store.exists() is False
    store.create("fine-name", "h")
    with pytest.raises(UsernameError):
        store.set_username("x")
    admin = store.get()
    assert admin is not None
    assert admin.username == "fine-name"
