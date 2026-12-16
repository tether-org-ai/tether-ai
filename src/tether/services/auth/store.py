"""The single admin account, in history.db (SDD 11.2.5).

`admin.id` is constrained to 1, so the database itself refuses a second admin; `create` turns that refusal into
`AdminExists`. Only the Argon2id hash is stored, never the password.
"""

import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

USERNAME = re.compile(r"[a-z0-9._-]{3,32}")


class AdminExists(Exception):
    """The admin account is already set up."""


class UsernameError(ValueError):
    pass


@dataclass(frozen=True)
class Admin:
    username: str
    password_hash: str
    created_at: str
    password_changed_at: str


def normalise_username(username: str) -> str:
    """Lower-case and trimmed; raises UsernameError unless it is 3 to 32 characters of a-z, 0-9, '.', '_' or '-'."""
    cleaned = username.strip().lower()
    if not USERNAME.fullmatch(cleaned):
        raise UsernameError("Use 3 to 32 characters: letters, digits, '.', '_' or '-'.")
    return cleaned


def _now() -> str:
    return datetime.now(UTC).isoformat()


class AdminStore:
    def __init__(self, conn: sqlite3.Connection, clock: Callable[[], str] = _now) -> None:
        self.conn = conn
        self.clock = clock

    def get(self) -> Admin | None:
        row = self.conn.execute(
            "SELECT username, password_hash, created_at, password_changed_at FROM admin WHERE id = 1"
        ).fetchone()
        return Admin(*row) if row else None

    def exists(self) -> bool:
        return self.conn.execute("SELECT 1 FROM admin WHERE id = 1").fetchone() is not None

    def create(self, username: str, password_hash: str) -> Admin:
        name, now = normalise_username(username), self.clock()
        try:
            self.conn.execute(
                "INSERT INTO admin (id, username, password_hash, created_at, password_changed_at) "
                "VALUES (1, ?, ?, ?, ?)",
                (name, password_hash, now, now),
            )
        except sqlite3.IntegrityError as exc:
            raise AdminExists("the admin account already exists") from exc
        return Admin(name, password_hash, now, now)

    def set_password_hash(self, password_hash: str, *, changed: bool = True) -> None:
        """Store a new hash. `changed=False` is for an upgrade of the same password's hash, which is not a change."""
        if changed:
            self.conn.execute(
                "UPDATE admin SET password_hash = ?, password_changed_at = ? WHERE id = 1",
                (password_hash, self.clock()),
            )
        else:
            self.conn.execute("UPDATE admin SET password_hash = ? WHERE id = 1", (password_hash,))

    def set_username(self, username: str) -> str:
        name = normalise_username(username)
        self.conn.execute("UPDATE admin SET username = ? WHERE id = 1", (name,))
        return name
