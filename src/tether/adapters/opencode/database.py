"""OpenCode's database (docs/formats/opencode.md): every session, message and login in one SQLite file.

The logins are why nothing here opens the file by itself. `read` is the only way in, and it lets SQLite refuse every
table and column that is not in `READABLE`: `credential.value`, the tokens of `account` and `control_account`, and all
of `env_secret` can't be selected, whatever a query says.
"""

import sqlite3
from collections.abc import Callable, Collection
from pathlib import Path
from typing import TypeVar

from tether.adapters.sdk.sqlite import read_tables

T = TypeVar("T")

NAME = "opencode.db"

READABLE: dict[str, Collection[str] | None] = {
    "account": ("id", "email"),
    "account_state": ("active_account_id",),
    "credential": ("id", "integration_id", "label", "active", "time_created", "time_updated"),
    "event_sequence": None,
    "migration": None,
    "project": None,
    "session_message": None,
    "session_part": None,
    "session_v2": None,
    "worktree": None,
}


def read(path: Path, work: Callable[[sqlite3.Connection], T]) -> T:
    """What `work` returns for the database. It may run twice, when OpenCode writes meanwhile, so it only reads."""
    return read_tables(path, READABLE, work)
