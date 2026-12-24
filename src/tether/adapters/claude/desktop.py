"""Claude Desktop pointers (SDD 5.5, ADR-10).

Desktop keeps each Code-tab session as a small pointer file next to a Claude Code transcript:
`<account>/<org>/local_<id>.json`, naming the transcript in `cliSessionId` (and earlier ones in
`priorCliSessionIds`). Archiving sets `isArchived` and adds the id to `archived-sessions.idx`; deleting leaves a
tiny `deleted_<id>` tombstone. The account whose folder holds a pointer is the account that lists the session.
"""

import json
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

from tether.domain.session import FileStamp

ARCHIVE_INDEX = "archived-sessions.idx"
LOCAL_PREFIX = "local_"
TOMBSTONE_PREFIX = "deleted_"


@dataclass(frozen=True)
class Pointer:
    path: Path
    profile_id: str
    local_id: str  # "local_<uuid>", the file name without .json
    cli_session_id: str | None
    prior_ids: tuple[str, ...] = ()
    title: str | None = None
    cwd: str | None = None
    created: datetime | None = None
    last_activity: datetime | None = None
    model: str | None = None
    archived: bool = False
    stamp: FileStamp | None = field(default=None, compare=False)

    @property
    def transcript_ids(self) -> tuple[str, ...]:
        """Every transcript this Desktop session covers, current one first."""
        return (*((self.cli_session_id,) if self.cli_session_id else ()), *self.prior_ids)

    def current(self, on_disk: Collection[str]) -> str | None:
        """The transcript that stands for this Desktop session: the active one, or, when that is gone, the newest of
        the earlier ones still on disk (Desktop adds the one it leaves at the end)."""
        latest_first = (self.cli_session_id, *reversed(self.prior_ids))
        return next((i for i in latest_first if i is not None and i in on_disk), None)


def earlier_parts(pointers: Iterable[Pointer], on_disk: Collection[str]) -> dict[str, set[str]]:
    """The transcripts Desktop has left for a newer one (after a rewind, for example), each with the active transcripts
    of the sessions that name it. Desktop shows one session and never opens these again. One that some session is
    still on is not left behind."""
    current = {p: p.current(on_disk) for p in pointers}
    active = set(current.values())
    found: dict[str, set[str]] = {}
    for pointer, transcript in current.items():
        if transcript is None:
            continue
        for prior in pointer.prior_ids:
            if prior in on_disk and prior not in active:
                found.setdefault(prior, set()).add(transcript)
    return found


def _millis(value: object) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        return datetime.fromtimestamp(value / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def tombstones(folder: Path) -> set[str]:
    """Local ids deleted in this account: `deleted_<uuid>` files. Their content (a timestamp) is not needed."""
    return {
        f"{LOCAL_PREFIX}{path.name[len(TOMBSTONE_PREFIX) :]}"
        for path in folder.glob(f"{TOMBSTONE_PREFIX}*")
        if path.is_file()
    }


def archived_ids(folder: Path) -> set[str]:
    index = folder / ARCHIVE_INDEX
    try:
        data = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    archived = data.get("archived") if isinstance(data, dict) else None
    return {item for item in archived if isinstance(item, str)} if isinstance(archived, list) else set()


_read: dict[Path, tuple[tuple[int, int, int], Pointer | None]] = {}
"""Pointer file -> its inode, size and time, and what it said. Every scan needs them all, and few change."""


def _read_pointer(path: Path, profile_id: str) -> Pointer | None:
    """What one pointer file says, or None when it is not a pointer. Raises `OSError` when it cannot be read."""
    stat = path.stat()  # before reading: what is written meanwhile makes the next stamp differ
    stamp = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
    known = _read.get(path)
    if known is not None and known[0] == stamp:
        return known[1]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        data = None
    pointer: Pointer | None = None
    if isinstance(data, dict):
        prior = data.get("priorCliSessionIds")
        pointer = Pointer(
            path=path,
            profile_id=profile_id,
            local_id=path.stem,
            cli_session_id=_text(data.get("cliSessionId")),
            prior_ids=tuple(i for i in prior if isinstance(i, str)) if isinstance(prior, list) else (),
            title=_text(data.get("title")),
            cwd=_text(data.get("cwd")),
            created=_millis(data.get("createdAt")),
            last_activity=_millis(data.get("lastActivityAt")),
            model=_text(data.get("model")),
            archived=data.get("isArchived") is True,
            stamp=FileStamp(path=path, size=stat.st_size, mtime_ns=stat.st_mtime_ns),
        )
    _read[path] = (stamp, pointer)
    return pointer


def read_pointers(folder: Path, profile_id: str) -> list[Pointer]:
    """The live pointers of one Desktop account folder. Deleted sessions and unreadable files are left out."""
    deleted, archived = tombstones(folder), archived_ids(folder)
    found: list[Pointer] = []
    for path in sorted(folder.glob(f"{LOCAL_PREFIX}*.json")):
        if path.stem in deleted:
            continue
        try:
            pointer = _read_pointer(path, profile_id)
        except OSError:
            continue
        if pointer is not None:
            is_archived = pointer.archived or pointer.local_id in archived
            found.append(replace(pointer, profile_id=profile_id, archived=is_archived))
    return found
