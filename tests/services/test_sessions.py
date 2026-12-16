import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tether.infra import history_db
from tether.services.auth.sessions import SessionStore, hash_token, iso

T0 = datetime(2026, 12, 15, 10, 0, 0, tzinfo=UTC)
IDLE, ABSOLUTE = timedelta(hours=12), timedelta(days=30)


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    path = tmp_path / "history.db"
    history_db.migrate(path, "0.0.0")
    connection = history_db.connect(path)
    yield connection
    connection.close()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def store(conn: sqlite3.Connection, clock: Clock) -> SessionStore:
    return SessionStore(conn, idle=IDLE, absolute=ABSOLUTE, clock=clock)


def test_a_new_session_gives_a_cookie_value_and_stores_only_its_hash(
    store: SessionStore, conn: sqlite3.Connection
) -> None:
    token, session = store.create("Firefox/130", "203.0.113.5")
    assert len(token) >= 43
    assert session.id == hash_token(token) != token
    dump = " ".join(str(value) for row in conn.execute("SELECT * FROM auth_sessions") for value in row)
    assert token not in dump
    assert session.id in dump
    assert session.expires_at == T0 + ABSOLUTE


def test_every_session_has_its_own_random_id(store: SessionStore) -> None:
    assert len({store.create(None, None)[0] for _ in range(20)}) == 20


def test_the_cookie_value_resolves_to_its_session_and_the_stored_hash_does_not(store: SessionStore) -> None:
    token, session = store.create("agent", "1.2.3.4")
    resolved = store.resolve(token)
    assert resolved is not None
    assert (resolved.id, resolved.user_agent, resolved.client_addr) == (session.id, "agent", "1.2.3.4")
    assert store.resolve(session.id) is None, "a copied database cannot sign in"
    assert store.resolve(None) is None
    assert store.resolve("") is None
    assert store.resolve("x" * 500) is None
    assert store.resolve("not-a-session") is None


def test_a_session_ends_after_the_idle_time_without_activity(store: SessionStore, clock: Clock) -> None:
    token, _ = store.create(None, None)
    clock.advance(hours=11, minutes=59)
    assert store.resolve(token) is not None
    clock.advance(hours=11, minutes=59)
    assert store.resolve(token) is not None, "the visit 11h59 ago restarted the idle timer"
    clock.advance(hours=12)
    assert store.resolve(token) is None, "exactly the idle time without activity is over"
    assert store.resolve(token) is None
    assert store.list() == []


def test_activity_keeps_a_session_alive_but_never_past_the_absolute_limit(
    conn: sqlite3.Connection, clock: Clock
) -> None:
    store = SessionStore(conn, idle=timedelta(days=60), absolute=ABSOLUTE, clock=clock)  # idle never the reason here
    token, _ = store.create(None, None)
    for _ in range(29):
        clock.advance(days=1)
        assert store.resolve(token) is not None
    clock.advance(days=1, seconds=1)
    assert store.resolve(token) is None, "30 days in total, however active"


def test_activity_is_written_at_most_once_a_minute(store: SessionStore, clock: Clock, conn: sqlite3.Connection) -> None:
    token, _ = store.create(None, None)

    def last_seen() -> str:
        return str(conn.execute("SELECT last_seen_at FROM auth_sessions").fetchone()[0])

    first = last_seen()
    clock.advance(seconds=30)
    store.resolve(token)
    assert last_seen() == first
    clock.advance(seconds=31)
    store.resolve(token)
    assert last_seen() == iso(clock.now) != first


def test_ending_one_session_leaves_the_others(store: SessionStore) -> None:
    first, a = store.create(None, None)
    second, b = store.create(None, None)
    assert store.end(a.id) is True
    assert store.end(a.id) is False
    assert store.resolve(first) is None
    assert store.resolve(second) is not None
    assert [s.id for s in store.list()] == [b.id]


def test_end_all_can_keep_the_callers_own_session(store: SessionStore) -> None:
    tokens = [store.create(f"agent-{i}", None) for i in range(3)]
    keep = tokens[1][1].id
    assert store.end_all(keep=keep) == 2
    assert [s.id for s in store.list()] == [keep]
    assert store.end_all() == 1
    assert store.list() == []


def test_purge_removes_only_dead_sessions(store: SessionStore, clock: Clock, conn: sqlite3.Connection) -> None:
    old, _ = store.create(None, None)
    clock.advance(hours=13)
    fresh, fresh_session = store.create(None, None)
    assert store.purge_expired() == 1
    assert conn.execute("SELECT count(*) FROM auth_sessions").fetchone()[0] == 1
    assert store.resolve(old) is None
    assert store.resolve(fresh) is not None
    clock.advance(days=31)
    assert store.purge_expired() == 1
    assert fresh_session.id


def test_a_long_user_agent_is_cut(store: SessionStore) -> None:
    _, session = store.create("A" * 5000, None)
    assert session.user_agent is not None
    assert len(session.user_agent) == 200
