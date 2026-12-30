"""Session metadata as listed and indexed (SDD 4.2). Messages live in the UIR (domain.uir)."""

import hashlib
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import Field

from tether.domain.base import Model
from tether.domain.identity import SessionRef, Surface


class SessionSource(Model):
    """A file or database row that backs a session: a transcript, a desktop pointer, an index row, a tombstone, or an
    earlier part: a transcript the agent has left for the current one, kept but no longer used."""

    role: Literal["transcript", "pointer", "index-row", "tombstone", "earlier"]
    path: Path
    db_row: str | None = None


class FileStamp(Model):
    """What changes when a source file changes: enough to know whether to re-read it."""

    path: Path
    size: int
    mtime_ns: int


class RowStamp(Model):
    """The same for a session that shares a database with others: the file changes with every message in any of them, so
    the session is stamped by its own rows (SDD 5.7)."""

    path: Path
    row: str
    """What names the session in the database."""
    version: str
    """Something that changes with every change to the session's rows: when it was updated, its last message."""


def fingerprint(stamps: Iterable[FileStamp | RowStamp], name: str | None = None) -> str:
    """Order-independent hash of every source's (path, size, mtime), or of its rows, and of the session's name when that
    is kept outside its sources: equal means nothing changed."""
    digest = hashlib.sha256()
    lines = [
        f"{s.path}\0{s.size}\0{s.mtime_ns}\n" if isinstance(s, FileStamp) else f"{s.path}\0row\0{s.row}\0{s.version}\n"
        for s in stamps
    ]
    for line in sorted(lines):
        digest.update(line.encode())
    if name:
        digest.update(f"name\0{name}\n".encode())
    return digest.hexdigest()


class SessionMeta(Model):
    """One session as the list and the index see it."""

    ref: SessionRef
    title: str | None = None
    cwd: Path | None = None
    created_at: datetime
    updated_at: datetime
    message_count: int = Field(ge=0)
    size_bytes: int = Field(ge=0)
    models: list[str] = Field(default_factory=list)
    surfaces: list[Surface] = Field(default_factory=list)
    """Surfaces in the order the session used them: the first is where it started (FR-SES-18)."""
    account_uuid: str | None = None
    archived: bool = False
    """Archived in its agent: in Claude Desktop by every account that lists it, or in Codex's `archived_sessions`."""
    listed_in: list[str] = Field(default_factory=list)
    history_profiles: list[str] = Field(default_factory=list)
    """Every profile that shares the history this session is in (SDD 10.4), the one that lists it first. Empty when the
    history is the profile's own."""
    """Profile ids that also list this session: the Claude Desktop accounts whose pointers name it (FR-SES-18)."""
    sources: list[SessionSource]
    fingerprint: str

    @property
    def key(self) -> str:
        return self.ref.key

    @property
    def in_database(self) -> bool:
        """Its conversation is rows in a database that it shares with other sessions, not a file of its own."""
        return any(s.role == "transcript" and s.db_row is not None for s in self.sources)

    @property
    def started_in(self) -> Surface:
        return self.surfaces[0] if self.surfaces else "unknown"
