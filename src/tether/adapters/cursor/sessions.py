"""The list of the desktop app's chats.

All chats share one file, so each is stamped by its own rows (SDD 5.7). A helper's (sub-agent's) chat is not listed: it
counts as part of the chat that started it, and only when that one is gone is it listed by itself.
"""

import base64
import hashlib
import json
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from tether.adapters.cursor import database, mirror
from tether.adapters.sdk.cursor_blobs import Blobs, Conversation, read_conversation, stored_blobs, when
from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import Profile, SessionRef
from tether.domain.session import FileStamp, RowStamp, SessionMeta, SessionSource, fingerprint
from tether.domain.uir import TextBlock

UNKNOWN_TIME = datetime.fromtimestamp(0, tz=UTC)


def _root_of(data: dict[str, Any]) -> bytes | None:
    state = data.get("conversationState")
    if not isinstance(state, str) or not state.startswith("~"):
        return None
    try:
        return base64.b64decode(state[1:], validate=True)
    except ValueError:
        return None


def conversation(db: sqlite3.Connection, native: str, data: dict[str, Any], home: Path) -> tuple[Conversation, int]:
    """A chat's messages and the bytes they take: from its blobs, or from the text mirror when those can't be read.
    Raises ValueError for a version of the app's records this does not know."""
    version = data.get("_v")
    if data and version != database.VERSION:
        raise ValueError(f"This chat has version {version} of Cursor's format, which Tether.ai can't read.")
    size = 0
    stored = stored_blobs(db)

    def get(name: str) -> bytes | None:
        nonlocal size
        found = stored.get(name)
        size += len(found or b"")
        return found

    read = Conversation()
    if (root := _root_of(data)) is not None:
        try:
            read = read_conversation(root, Blobs(get, stored.every))
        except ValueError:
            read = Conversation()
    if not read.messages and (path := mirror.find(home, native)) is not None:
        messages, note = mirror.read(path, native)
        return Conversation(messages, [note]), path.stat().st_size
    return read, size


def folder_of(root: Path, workspace: str | None, header: dict[str, Any]) -> str | None:
    """The folder of the window a chat belongs to: what its workspace says, else what the chat's row says."""
    if workspace and Path(workspace).name == workspace:
        path = root / "User" / "workspaceStorage" / workspace / "workspace.json"
        try:
            uri = urlparse(str(json.loads(check_readable(path).read_text(encoding="utf-8")).get("folder") or ""))
        except (OSError, ValueError, AttributeError):
            uri = urlparse("")
        if uri.scheme == "file" and uri.path:
            return unquote(uri.path)
    identifier = header.get("workspaceIdentifier")
    given = identifier.get("uri") if isinstance(identifier, dict) else None
    path_of = given.get("fsPath") if isinstance(given, dict) else None
    return path_of if isinstance(path_of, str) and path_of else None


@dataclass(frozen=True)
class Details:
    """What only the messages say."""

    messages: int = 0
    size: int = 0
    models: tuple[str, ...] = ()
    first_prompt: str | None = None
    helpers: tuple[str, ...] = ()
    mirrored: Path | None = None


@dataclass(frozen=True)
class Listed:
    row: dict[str, Any]
    header: dict[str, Any]
    version: str
    details: Details


def _details(db: sqlite3.Connection, native: str, data: dict[str, Any], home: Path) -> Details:
    helpers = data.get("subagentComposerIds")
    helpers = tuple(i for i in helpers if isinstance(i, str)) if isinstance(helpers, list) else ()
    try:
        read, size = conversation(db, native, data, home)
    except ValueError:  # reading the session says why
        return Details(helpers=helpers)
    typed = (b.text for m in read.messages if m.role == "user" for b in m.blocks if isinstance(b, TextBlock))
    mirrored = next((Path(r.data["path"]) for r in read.others if r.format == mirror.FORMAT), None)
    models = tuple(dict.fromkeys(m.model for m in read.messages if m.model))
    return Details(len(read.messages), size, models, next(typed, None), helpers, mirrored)


@dataclass
class SessionList:
    """The chats of one user data folder. It remembers what it read of each."""

    root: Path
    home: Path
    _known: dict[str, tuple[str, Details]] = field(default_factory=dict)

    def _look(self, db: sqlite3.Connection) -> list[Listed]:
        found: list[Listed] = []
        for row, header in database.headers(db):
            native = row["composerId"]
            data = database.composer(db, native)
            kept = {key: row[key] for key in row.keys() if key != "value"}  # noqa: SIM118 - a Row has no items()
            seen = json.dumps([kept, header, data], sort_keys=True, default=repr)
            version = hashlib.sha256(seen.encode()).hexdigest()
            known = self._known.get(native)
            if known is None or known[0] != version:
                known = (version, _details(db, native, data, self.home))
                self._known[native] = known
            found.append(Listed(kept, header, version, known[1]))
        return found

    def sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        path = database.file_of(self.root)
        found = {item.row["composerId"]: item for item in database.read(path, self._look)}
        self._known = {native: self._known[native] for native in found}
        owned = {helper for item in found.values() for helper in item.details.helpers}

        def started_by(native: str, seen: frozenset[str]) -> Iterator[Listed]:
            for child in found[native].details.helpers:
                if child in found and child not in seen:
                    yield found[child]
                    yield from started_by(child, seen | {child})

        for native, item in found.items():
            if native in owned or not (item.details.messages or item.header.get("name")):
                continue
            yield self._meta(profile, item, list(started_by(native, frozenset({native}))))

    def _meta(self, profile: Profile, item: Listed, helpers: list[Listed]) -> SessionMeta:
        row, details = item.row, item.details
        native = row["composerId"]
        path = database.file_of(self.root)
        everyone = (item, *helpers)
        stamps: list[FileStamp | RowStamp] = [
            RowStamp(path=path, row=part.row["composerId"], version=part.version) for part in everyone
        ]
        for part in everyone:
            if (file := part.details.mirrored) is not None and file.is_file():
                stat = file.stat()
                stamps.append(FileStamp(path=file, size=stat.st_size, mtime_ns=stat.st_mtime_ns))
        name = item.header.get("name")
        title = name if isinstance(name, str) and name else details.first_prompt
        cwd = folder_of(self.root, row["workspaceId"], item.header)
        created = when(row["createdAt"]) or UNKNOWN_TIME
        return SessionMeta(
            ref=SessionRef(agent=profile.agent, profile_id=profile.id, native_id=native),
            title=clean_title(title) if title else None,
            cwd=Path(cwd) if cwd else None,
            created_at=created,
            updated_at=max(when(row["lastUpdatedAt"]) or created, created),
            message_count=details.messages,
            size_bytes=sum(part.details.size for part in everyone),
            models=list(details.models),
            surfaces=["desktop"],
            archived=bool(row["isArchived"]),
            sources=[SessionSource(role="transcript", path=path, db_row=native)],
            fingerprint=fingerprint(stamps, title),
        )
