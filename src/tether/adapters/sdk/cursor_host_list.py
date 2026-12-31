"""The list of the sessions in the folders of Cursor's background service.

A helper (sub-agent) has a session of its own. As with the other agents it is not listed: it counts as part of the
session that started it, and only when that one is gone is it listed by itself.
"""

from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from tether.adapters.sdk import cursor_host
from tether.adapters.sdk.cursor_blobs import Conversation
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import Profile, SessionRef, Surface
from tether.domain.session import FileStamp, SessionMeta, SessionSource, fingerprint
from tether.domain.uir import TextBlock


@dataclass(frozen=True)
class Details:
    """What only the messages say."""

    messages: int = 0
    models: tuple[str, ...] = ()
    first_prompt: str | None = None


def _details(folder: cursor_host.Folder, read: Callable[[cursor_host.Folder], Conversation]) -> Details:
    try:
        messages = read(folder).messages
    except ValueError:  # reading the session says why
        return Details()
    typed = (b.text for m in messages if m.role == "user" for b in m.blocks if isinstance(b, TextBlock))
    return Details(len(messages), tuple(dict.fromkeys(m.model for m in messages if m.model)), next(typed, None))


def _stamps(folder: cursor_host.Folder) -> list[FileStamp]:
    found: list[FileStamp] = []
    for path in folder.files:
        stat = path.stat()
        found.append(FileStamp(path=path, size=stat.st_size, mtime_ns=stat.st_mtime_ns))
    return found


@dataclass
class SessionList:
    """The sessions of one host. It remembers what it read of each."""

    host: Path
    surface: Surface
    read: Callable[[cursor_host.Folder], Conversation] = cursor_host.conversation
    _known: dict[str, tuple[str, Details]] = field(default_factory=dict)

    def sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        folders = {f.native_id: f for f in cursor_host.folders(self.host)}
        stamps = {native: _stamps(folder) for native, folder in folders.items()}
        known: dict[str, tuple[str, Details]] = {}
        for native, folder in folders.items():
            version = fingerprint(stamps[native])
            before = self._known.get(native)
            known[native] = before if before and before[0] == version else (version, _details(folder, self.read))
        self._known = known

        parents = cursor_host.parents(self.host)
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
            yield _meta(profile, folder, details, self.surface, [stamp for n in own for stamp in stamps[n]])


def _meta(
    profile: Profile, folder: cursor_host.Folder, details: Details, surface: Surface, stamps: list[FileStamp]
) -> SessionMeta:
    title = folder.title or details.first_prompt
    return SessionMeta(
        ref=SessionRef(agent=profile.agent, profile_id=profile.id, native_id=folder.native_id),
        title=clean_title(title) if title else None,
        cwd=Path(folder.cwd) if folder.cwd else None,
        created_at=folder.created,
        updated_at=folder.updated,
        message_count=details.messages,
        size_bytes=sum(stamp.size for stamp in stamps),
        models=list(details.models),
        surfaces=[surface],
        archived=folder.meta.get("isArchived") is True,
        sources=[SessionSource(role="transcript", path=folder.database)],
        fingerprint=fingerprint(stamps),
    )
