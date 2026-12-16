"""Sign-in sessions (SDD 11.2.2, 11.2.5).

The browser holds a random 32-byte id in a cookie. history.db holds only its SHA-256, so a copy of the database cannot
be used to sign in. A session ends after `idle` without activity or `absolute` in total, whichever comes first.
Activity refreshes the idle timer at most once a minute, so a busy page does not write to the database per request.
"""

import hashlib
import secrets
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

COOKIE_NAME = "tether_session"
TOUCH_INTERVAL = timedelta(minutes=1)
MAX_AGENT_CHARS = 200


def utcnow() -> datetime:
    return datetime.now(UTC)


def iso(moment: datetime) -> str:
    """One fixed format, so stored times also compare correctly as text."""
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class Session:
    id: str
    """The stored hash. Safe to show and to use for "end this session": it cannot be turned back into the cookie."""
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    user_agent: str | None
    client_addr: str | None


class SessionStore:
    def __init__(
        self,
        conn: sqlite3.Connection,
        *,
        idle: timedelta,
        absolute: timedelta,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.conn = conn
        self.idle, self.absolute, self.clock = idle, absolute, clock

    def create(self, user_agent: str | None, client_addr: str | None) -> tuple[str, Session]:
        """Start a session. Returns the cookie value (shown once, never stored) and the stored record."""
        token = secrets.token_urlsafe(32)
        now = self.clock()
        agent = user_agent[:MAX_AGENT_CHARS] if user_agent else None
        session = Session(hash_token(token), now, now, now + self.absolute, agent, client_addr)
        self.conn.execute(
            "INSERT INTO auth_sessions (id_hash, created_at, last_seen_at, expires_at, user_agent, client_addr) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (session.id, iso(now), iso(now), iso(session.expires_at), agent, client_addr),
        )
        return token, session

    def resolve(self, token: str | None) -> Session | None:
        """The live session for a cookie value, or None. An expired one is deleted on the way."""
        if not token or len(token) > 200:
            return None
        row = self.conn.execute(
            "SELECT id_hash, created_at, last_seen_at, expires_at, user_agent, client_addr "
            "FROM auth_sessions WHERE id_hash = ?",
            (hash_token(token),),
        ).fetchone()
        if row is None:
            return None
        session = _session(row)
        now = self.clock()
        if now >= session.expires_at or now - session.last_seen_at >= self.idle:
            self.end(session.id)
            return None
        if now - session.last_seen_at >= TOUCH_INTERVAL:
            self.conn.execute("UPDATE auth_sessions SET last_seen_at = ? WHERE id_hash = ?", (iso(now), session.id))
            session = Session(
                session.id, session.created_at, now, session.expires_at, session.user_agent, session.client_addr
            )
        return session

    def is_alive(self, session_id: str) -> bool:
        """Whether the session still exists and is within its idle and absolute limits. Unlike `resolve` it does not
        count as activity: a long-lived event stream must not keep a session from going idle."""
        row = self.conn.execute(
            "SELECT id_hash, created_at, last_seen_at, expires_at, user_agent, client_addr "
            "FROM auth_sessions WHERE id_hash = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            return False
        session = _session(row)
        now = self.clock()
        return now < session.expires_at and now - session.last_seen_at < self.idle

    def end(self, session_id: str) -> bool:
        return self.conn.execute("DELETE FROM auth_sessions WHERE id_hash = ?", (session_id,)).rowcount > 0

    def end_all(self, keep: str | None = None) -> int:
        """End every session, except the one with id `keep` (the caller's own, after a password change)."""
        if keep is None:
            return self.conn.execute("DELETE FROM auth_sessions").rowcount
        return self.conn.execute("DELETE FROM auth_sessions WHERE id_hash != ?", (keep,)).rowcount

    def list(self) -> list[Session]:
        """Live sessions, newest activity first."""
        now = self.clock()
        rows = self.conn.execute(
            "SELECT id_hash, created_at, last_seen_at, expires_at, user_agent, client_addr "
            "FROM auth_sessions ORDER BY last_seen_at DESC"
        ).fetchall()
        return [s for s in map(_session, rows) if now < s.expires_at and now - s.last_seen_at < self.idle]

    def purge_expired(self) -> int:
        now = self.clock()
        return self.conn.execute(
            "DELETE FROM auth_sessions WHERE expires_at <= ? OR last_seen_at <= ?",
            (iso(now), iso(now - self.idle)),
        ).rowcount


def _session(row: tuple[str, str, str, str, str | None, str | None] | sqlite3.Row) -> Session:
    return Session(
        row[0],
        datetime.fromisoformat(row[1]),
        datetime.fromisoformat(row[2]),
        datetime.fromisoformat(row[3]),
        row[4],
        row[5],
    )
