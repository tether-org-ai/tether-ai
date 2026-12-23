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


def fingerprint(stamps: Iterable[FileStamp], name: str | None = None) -> str:
    """Order-independent hash of every source's (path, size, mtime), and of the session's name when that is kept outside
    its sources: equal means nothing changed."""
    digest = hashlib.sha256()
    for stamp in sorted(stamps, key=lambda s: str(s.path)):
        digest.update(f"{stamp.path}\0{stamp.size}\0{stamp.mtime_ns}\n".encode())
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
    """Profile ids that also list this session: the Claude Desktop accounts whose pointers name it (FR-SES-18)."""
    sources: list[SessionSource]
    fingerprint: str
    live: bool = False

    @property
    def key(self) -> str:
        return self.ref.key

    @property
    def started_in(self) -> Surface:
        return self.surfaces[0] if self.surfaces else "unknown"
