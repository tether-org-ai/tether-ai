"""The session folders of Cursor's background service (docs/formats/cursor.md).

The CLI and the desktop app each run one, with a folder of its own ("host" here): `~/.grok/agent-host` and
`~/.grok/agent-host-daemon`. Neither lists the other's sessions. A session is a folder: `meta.json`, which is what is
listed, and `session.sqlite` with the blobs of the conversation. Which session a helper (sub-agent) belongs to is
recorded in the host's `data.sqlite`.
"""

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tether.adapters.sdk import cursor_root
from tether.adapters.sdk.cursor_blobs import Conversation, read_conversation, stored_blobs, when
from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.sqlite import read_tables
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import SessionRef
from tether.domain.uir import UIRSession, UIRSource

SCHEMA = 1
UNKNOWN_TIME = datetime.fromtimestamp(0, tz=UTC)
_CHILD = "agentHostDaemon:subagentChild:"


def sessions_dir(host: Path) -> Path:
    return host / "sessions"


def database_of(host: Path) -> Path:
    """The database of the service itself."""
    return host / "data.sqlite"


@dataclass(frozen=True)
class Folder:
    path: Path
    meta: dict[str, Any]

    @property
    def native_id(self) -> str:
        return self.path.name

    @property
    def database(self) -> Path:
        return self.path / "session.sqlite"

    @property
    def created(self) -> datetime:
        return when(self.meta.get("createdAtMs")) or UNKNOWN_TIME

    @property
    def updated(self) -> datetime:
        return max(when(self.meta.get("updatedAtMs")) or self.created, self.created)

    @property
    def title(self) -> str | None:
        title = self.meta.get("title")
        return clean_title(title) if isinstance(title, str) and title else None

    @property
    def cwd(self) -> str | None:
        paths = self.meta.get("workspacePaths")
        return paths[0] if isinstance(paths, list) and paths and isinstance(paths[0], str) else None

    @property
    def files(self) -> list[Path]:
        """The files that change when the session does."""
        candidates = (self.path / "meta.json", self.database, self.path / "session.sqlite-wal")
        return [p for p in candidates if p.is_file()]


def folder_of(host: Path, native: str) -> Folder | None:
    """The session in the folder of this name, or None when it has no `meta.json` that can be read."""
    path = sessions_dir(host) / native
    try:
        meta = json.loads(check_readable(path / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return Folder(path, meta) if isinstance(meta, dict) else None


def folders(host: Path) -> list[Folder]:
    base = sessions_dir(host)
    if not base.is_dir():
        return []
    return [found for child in sorted(base.iterdir()) if (found := folder_of(host, child.name)) is not None]


def parents(host: Path) -> dict[str, str]:
    """Which session started each helper's session."""
    path = database_of(host)
    if not path.is_file():
        return {}

    def look(db: sqlite3.Connection) -> list[tuple[str, object]]:
        rows = db.execute("SELECT key, value FROM ItemTable WHERE key >= ? AND key < ?", (_CHILD, _CHILD[:-1] + ";"))
        return [(str(row["key"]), row["value"]) for row in rows]

    try:
        found = read_tables(path, {"ItemTable": ("key", "value")}, look)
    except sqlite3.Error:
        return {}
    links: dict[str, str] = {}
    for key, value in found:
        try:
            child = json.loads(value if isinstance(value, str | bytes) else "")
        except ValueError:
            continue
        if isinstance(child, str):
            links[child] = key.removeprefix(_CHILD).partition(":")[0]
    return links


def conversation(folder: Folder) -> Conversation:
    """The session's messages. Raises ValueError when its version or the files don't allow it."""
    version = folder.meta.get("schemaVersion")
    if version != SCHEMA:
        raise ValueError(f"This session has version {version} of Cursor's format, which Tether.ai can't read.")
    name = str(folder.meta.get("latestRootBlobIdHex") or "")

    def look(db: sqlite3.Connection) -> Conversation:
        blobs = stored_blobs(db)
        root = blobs.get(name)
        return Conversation() if root is None else read_conversation(cursor_root.whole(root, db), blobs)

    if not name or not folder.database.is_file():
        return Conversation()
    try:
        return read_tables(folder.database, {"cursorDiskKV": ("key", "value")}, look)
    except sqlite3.Error as error:
        raise ValueError(f"The session's database could not be read: {error}") from error


def session_of(folder: Folder, read: Conversation, ref: SessionRef, version: str | None) -> UIRSession:
    """The session as the neutral model, with what was read of its conversation."""
    return UIRSession(
        id=ref.key,
        source=UIRSource(agent=ref.agent, agent_version=version, native_id=ref.native_id, paths=[folder.database]),
        title=folder.title,
        cwd=folder.cwd,
        created_at=folder.created,
        updated_at=folder.updated,
        messages=read.messages,
        passthrough=read.others,
    )
