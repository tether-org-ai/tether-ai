"""The list of the Cursor CLI's sessions.

A helper (sub-agent) has a session of its own. As with the other agents it is not listed: it counts as part of the
session that started it, and only when that one is gone is it listed by itself.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from tether.adapters.cursor_cli import store
from tether.adapters.sdk.cursor_blobs import when
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import Profile, SessionRef
from tether.domain.session import FileStamp, SessionMeta, SessionSource, fingerprint
from tether.domain.uir import TextBlock

UNKNOWN_TIME = datetime.fromtimestamp(0, tz=UTC)


@dataclass(frozen=True)
class Details:
    """What only the messages say."""

    messages: int = 0
    models: tuple[str, ...] = ()
    first_prompt: str | None = None


def _details(folder: store.Folder) -> Details:
    try:
        messages = store.conversation(folder).messages
    except ValueError:  # reading the session says why
        return Details()
    typed = (b.text for m in messages if m.role == "user" for b in m.blocks if isinstance(b, TextBlock))
    return Details(len(messages), tuple(dict.fromkeys(m.model for m in messages if m.model)), next(typed, None))


def _stamps(folder: store.Folder) -> list[FileStamp]:
    found: list[FileStamp] = []
    for path in folder.files:
        stat = path.stat()
        found.append(FileStamp(path=path, size=stat.st_size, mtime_ns=stat.st_mtime_ns))
    return found


@dataclass
class SessionList:
    """The sessions of one CLI folder. It remembers what it read of each."""

    root: Path
    _known: dict[str, tuple[str, Details]] = field(default_factory=dict)

    def sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        folders = {f.native_id: f for f in store.folders(self.root)}
        stamps = {native: _stamps(folder) for native, folder in folders.items()}
        known: dict[str, tuple[str, Details]] = {}
        for native, folder in folders.items():
            version = fingerprint(stamps[native])
            before = self._known.get(native)
            known[native] = before if before and before[0] == version else (version, _details(folder))
        self._known = known

        parents = store.parents(self.root)
        children: dict[str, list[str]] = defaultdict(list)
        for child, parent in parents.items():
            if child in folders:
                children[parent].append(child)

        def started_by(native: str, seen: frozenset[str]) -> Iterator[str]:
            for child in children.get(native, []):
                if child not in seen:
                    yield child
                    yield from started_by(child, seen | {child})

        for native, folder in folders.items():
            details = known[native][1]
            # one that was never used has no title and nothing said
            if parents.get(native) in folders or not (details.messages or folder.meta.get("title")):
                continue
            own = [native, *started_by(native, frozenset({native}))]
            yield _meta(profile, folder, details, [stamp for n in own for stamp in stamps[n]])


def _meta(profile: Profile, folder: store.Folder, details: Details, stamps: list[FileStamp]) -> SessionMeta:
    meta = folder.meta
    created = when(meta.get("createdAtMs")) or UNKNOWN_TIME
    title = meta.get("title") if isinstance(meta.get("title"), str) else None
    title = title or details.first_prompt
    paths = meta.get("workspacePaths")
    return SessionMeta(
        ref=SessionRef(agent=profile.agent, profile_id=profile.id, native_id=folder.native_id),
        title=clean_title(title) if title else None,
        cwd=Path(paths[0]) if isinstance(paths, list) and paths and isinstance(paths[0], str) else None,
        created_at=created,
        updated_at=max(when(meta.get("updatedAtMs")) or created, created),
        message_count=details.messages,
        size_bytes=sum(stamp.size for stamp in stamps),
        models=list(details.models),
        surfaces=["cli"],
        archived=meta.get("isArchived") is True,
        sources=[SessionSource(role="transcript", path=folder.database)],
        fingerprint=fingerprint(stamps),
    )
