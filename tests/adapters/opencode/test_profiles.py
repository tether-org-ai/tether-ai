"""Where OpenCode's data is, who is signed in, and what of its database can never be read."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from tether.adapters.opencode import database
from tether.adapters.opencode.profiles import find_profiles

FIXTURE = "opencode/2.5.1"
SECRET = "planted" * 3


@pytest.fixture
def home(fixture_home: Callable[..., Path]) -> Path:
    return fixture_home(FIXTURE)


def store(home: Path) -> Path:
    return home / ".local" / "share" / "opencode" / "opencode.db"


def add_logins(path: Path) -> None:
    with closing(sqlite3.connect(path)) as db:
        db.executemany(
            "INSERT INTO credential (id, integration_id, label, value, active, time_created, time_updated)"
            " VALUES (?, ?, ?, ?, ?, 1, 1)",
            [
                ("c1", "anthropic", "Work", SECRET, 1),
                ("c2", "anthropic", "Old login", SECRET, 0),
                ("c3", "github-copilot", "default", SECRET, 1),
            ],
        )
        db.execute("INSERT INTO account VALUES ('a1', 'sam@example.com', 'https://x', ?, ?, 1, 1, 1)", (SECRET, SECRET))
        db.execute("INSERT INTO env_secret VALUES ('e1', 'TOKEN', 'global', '', NULL, ?, 1, 1)", (SECRET,))
        db.commit()


def test_the_data_folder_is_one_profile(home: Path) -> None:
    (profile,) = find_profiles(home, {})

    assert profile.id == "opencode:~/.local/share/opencode"
    assert (profile.agent, profile.kind, profile.root) == ("opencode", "config-dir", store(home).parent)
    assert profile.account is None, "nobody signed in"


def test_the_data_folder_can_be_somewhere_else(home: Path, tmp_path: Path) -> None:
    moved = tmp_path / "data"
    moved.mkdir()
    (home / ".local" / "share" / "opencode").rename(moved / "opencode")

    assert find_profiles(home, {}) == []
    assert [p.root for p in find_profiles(home, {"XDG_DATA_HOME": str(moved)})] == [moved / "opencode"]
    assert [p.root for p in find_profiles(home, {}, [moved / "opencode"])] == [moved / "opencode"]


def test_the_account_is_named_by_the_labels_in_use(home: Path) -> None:
    add_logins(store(home))

    (profile,) = find_profiles(home, {})

    assert profile.account is not None
    assert profile.account.display_name == "Work, github-copilot", "a label that says nothing gives way to its provider"
    assert SECRET not in profile.model_dump_json()


def test_an_active_opencode_account_gives_its_address(home: Path) -> None:
    add_logins(store(home))
    with closing(sqlite3.connect(store(home))) as db:
        db.execute("INSERT INTO account_state VALUES (1, 'a1', NULL)")
        db.commit()

    (profile,) = find_profiles(home, {})

    assert profile.account is not None
    assert profile.account.email == "sam@example.com"


@pytest.mark.parametrize(
    "query",
    [
        "SELECT value FROM credential",
        "SELECT * FROM credential",
        "SELECT label FROM credential WHERE value LIKE 'p%'",
        "SELECT (SELECT value FROM credential LIMIT 1) FROM session_v2",
        "SELECT access_token FROM account",
        "SELECT refresh_token FROM account",
        "SELECT * FROM account",
        "SELECT access_token FROM control_account",
        "SELECT value FROM env_secret",
        "SELECT count(*) FROM env_secret",
        "SELECT value FROM kv",
        "UPDATE session_v2 SET title = 'x'",
        "ATTACH DATABASE ':memory:' AS other",
    ],
)
def test_sqlite_refuses_every_query_for_a_secret(home: Path, query: str) -> None:
    add_logins(store(home))

    with pytest.raises(sqlite3.DatabaseError):
        database.read(store(home), lambda db: db.execute(query).fetchall())


def test_what_the_adapter_needs_can_be_read(home: Path) -> None:
    add_logins(store(home))

    labels, sessions = database.read(
        store(home),
        lambda db: (
            [tuple(r) for r in db.execute("SELECT integration_id, label, active FROM credential ORDER BY id")],
            db.execute("SELECT count(*) FROM session_v2").fetchone()[0],
        ),
    )

    assert labels == [("anthropic", "Work", 1), ("anthropic", "Old login", 0), ("github-copilot", "default", 1)]
    assert sessions == 15


def test_a_folder_without_a_database_is_a_profile_without_sessions(tmp_path: Path) -> None:
    (tmp_path / ".local" / "share" / "opencode").mkdir(parents=True)

    (profile,) = find_profiles(tmp_path, {})

    assert profile.account is None
