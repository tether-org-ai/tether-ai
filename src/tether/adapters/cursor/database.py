"""The desktop app's database (docs/formats/cursor.md): chats, settings and logins in one SQLite file.

The logins are why nothing else opens the file. Cursor's tokens, its extensions' secrets and the OAuth state of MCP
servers are rows of `ItemTable`; `read` does not allow that table at all. The keys that encrypt a chat's blobs are in
the chat's own record, and `composer` drops them before anything else sees it.
"""

import json
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from tether.adapters.sdk.sqlite import read_tables

T = TypeVar("T")

VERSION = 18
"""The version of a chat's record (`_v`) this reads."""
DRAFT = "empty-state-draft"
FORBIDDEN = ("blobEncryptionKey", "speculativeSummarizationEncryptionKey")
ACCOUNT_KEYS = ("cursorAuth/cachedEmail", "cursorAuth/stripeMembershipType")
"""The only two rows of `ItemTable` that are ever read, to name the account: its address and its plan."""


def file_of(root: Path) -> Path:
    return root / "User" / "globalStorage" / "state.vscdb"


def read(path: Path, work: Callable[[sqlite3.Connection], T]) -> T:
    """What `work` returns for the chats. It may run twice, when Cursor writes meanwhile, so it only reads."""
    return read_tables(path, {"composerHeaders": None, "cursorDiskKV": ("key", "value")}, work)


def account_values(path: Path) -> dict[str, str]:
    """The two values that name the account. The query has its keys written in, and nothing else reads the table."""

    def look(db: sqlite3.Connection) -> dict[str, str]:
        found = db.execute("SELECT key, value FROM ItemTable WHERE key IN (?, ?)", ACCOUNT_KEYS)
        return {row["key"]: str(row["value"]) for row in found if row["value"]}

    return read_tables(path, {"ItemTable": ("key", "value")}, look)


def _record(value: object) -> dict[str, Any]:
    try:
        data = json.loads(value if isinstance(value, str | bytes) else "")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def headers(db: sqlite3.Connection) -> list[tuple[sqlite3.Row, dict[str, Any]]]:
    """The list of chats, each with what its row says about it."""
    rows = db.execute("SELECT * FROM composerHeaders WHERE composerId <> ? ORDER BY createdAt, composerId", (DRAFT,))
    return [(row, _record(row["value"])) for row in rows.fetchall()]


def composer(db: sqlite3.Connection, native: str) -> dict[str, Any]:
    """A chat's record without its encryption keys, empty when there is none."""
    row = db.execute("SELECT value FROM cursorDiskKV WHERE key = ?", (f"composerData:{native}",)).fetchone()
    data = _record(row["value"]) if row else {}
    return {key: value for key, value in data.items() if key not in FORBIDDEN}
