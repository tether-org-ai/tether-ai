"""What the Antigravity desktop app and the `agy` CLI have in common (docs/formats/antigravity.md). They run the same
engine on two folders, `~/.gemini/antigravity` and `~/.gemini/antigravity-cli`, so they are two agents with one reader.

A conversation is a file in `conversations/`. The list takes its titles and times from the folder's summaries database,
and from the conversation's own files where that database has no row or cannot be read. The database also names
conversations of the other app, and keeps rows of deleted ones, so the files decide what exists. It is never written.

The login itself is in the OS keyring, which is never opened. Of the desktop app's own folder only its settings file is
read, for the address that signed in last. The engine's `daemon/` folder and `plugin-secrets.json` are never opened.
"""

import hashlib
import json
import os
import re
import shlex
import sqlite3
import time
import uuid
from collections import defaultdict
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tether.adapters.sdk import antigravity_extensions as extensions
from tether.adapters.sdk import antigravity_history as history
from tether.adapters.sdk import antigravity_importer as importer
from tether.adapters.sdk import antigravity_projects as projects
from tether.adapters.sdk import antigravity_steps as steps
from tether.adapters.sdk import antigravity_transcript as transcript
from tether.adapters.sdk import antigravity_writes as writes
from tether.adapters.sdk import protobuf
from tether.adapters.sdk.forking import ForkDraft, ImportDraft
from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.mcp_write import McpChange
from tether.adapters.sdk.shell import command_line
from tether.adapters.sdk.sqlite import read_tables, rows
from tether.adapters.sdk.text import any_written_recently, clean_title, short_path
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AccountInfo, AgentId, Profile, SessionRef, Surface
from tether.domain.operations import FileAction, LiveStatus
from tether.domain.paths import PathRewrite
from tether.domain.session import FileStamp, SessionMeta, SessionSource, fingerprint
from tether.domain.uir import TextBlock, UIRMessage, UIRSession, UIRSource

UNKNOWN_TIME = datetime.fromtimestamp(0, tz=UTC)
SUMMARIES = "conversation_summaries.db"
NO_TRANSCRIPT = (
    "Content not supported yet: Antigravity wrote no transcript for this conversation, and Tether.ai reads its "
    "messages from that."
)
_COLUMNS = (
    "conversation_id",
    "title",
    "last_modified_time",
    "workspace_uris",
    "project_id",
    "parent_conversation_id",
)
_TABLES = {"steps": {"idx", "metadata"}, "trajectory_metadata_blob": {"data"}}
STAYS = (
    "Antigravity keeps this conversation under “CLI Project”, where it first listed it. To have it under its folder, "
    "delete it and send the session again."
)
_SETTINGS = (
    Path(".config") / "Antigravity" / "app_storage.json",
    Path("Library") / "Application Support" / "Antigravity" / "app_storage.json",
    Path("AppData") / "Roaming" / "Antigravity" / "app_storage.json",
)
"""The desktop app's settings on Linux, macOS and Windows."""
_ARCHIVED = re.compile(r"(?:^|\s)archived:\s*true\b")


@dataclass(frozen=True)
class Facts:
    """What a conversation's own database says about it."""

    created: datetime | None = None
    updated: datetime | None = None
    folder: str | None = None
    project: str | None = None
    parent: str | None = None


def account_from_login(home: Path) -> AccountInfo | None:
    """Who signed in last, from the desktop app's settings. Both programs share that one Google login. This is the one
    place the file is opened, and nothing but the address is kept."""
    for path in _SETTINGS:
        try:
            address = json.loads((home / path).read_text(encoding="utf-8"))["agy.onboarding.lastLoginUsername"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(address, str) and address:
            return AccountInfo(email=address, display_name=address)
    return None


def conversations(app: Path) -> dict[str, Path]:
    return {path.stem: path for path in sorted((app / "conversations").glob("*.db")) if path.is_file()}


def _summaries(app: Path) -> dict[str, dict[str, Any]]:
    """The rows of the summaries database by conversation, empty when it cannot be read or has another shape."""
    path = app / SUMMARIES

    def work(db: sqlite3.Connection) -> dict[str, dict[str, Any]]:
        columns = {r["name"] for r in db.execute("PRAGMA table_info(conversation_summaries)")}
        if not columns >= set(_COLUMNS):
            return {}
        query = f"SELECT {', '.join(_COLUMNS)} FROM conversation_summaries"  # noqa: S608 - fixed names
        return {r["conversation_id"]: dict(r) for r in rows(db, query)}

    if not path.is_file():
        return {}
    try:
        return read_tables(path, {"conversation_summaries": set(_COLUMNS)}, work)
    except (sqlite3.Error, OSError):
        return {}


def _seconds(metadata: object, number: int) -> datetime | None:
    """A protobuf timestamp inside a message."""
    if not isinstance(metadata, bytes):
        return None
    try:
        seconds = protobuf.whole(protobuf.sub(protobuf.fields(metadata), number), 1)
        return None if seconds is None else datetime.fromtimestamp(seconds, tz=UTC)
    except (ValueError, OverflowError, OSError):
        return None


def facts(path: Path) -> Facts:
    """Read from the conversation's database. Nothing when it cannot be read."""

    def work(db: sqlite3.Connection) -> tuple[list[Any], list[Any]]:
        ends = "SELECT metadata FROM steps ORDER BY idx {} LIMIT 1"
        steps = [r["metadata"] for order in ("", "DESC") for r in rows(db, ends.format(order))]
        return steps, [r["data"] for r in rows(db, "SELECT data FROM trajectory_metadata_blob")]

    try:
        steps, blobs = read_tables(path, _TABLES, work)
        about = protobuf.fields(blobs[0]) if blobs and isinstance(blobs[0], bytes) else []
        workspace = protobuf.text(protobuf.sub(about, 1), 1) or protobuf.text(about, 7)
    except (sqlite3.Error, OSError, ValueError):
        return Facts()
    return Facts(
        created=_seconds(steps[0], 1) if steps else None,
        updated=_seconds(steps[-1], 1) if steps else None,
        folder=workspace or None,
        project=protobuf.text(about, 18) or None,
        parent=protobuf.text(about, 5) or None,
    )


def annotation(app: Path, native_id: str) -> tuple[str | None, bool]:
    """The name the person gave the conversation, and whether they archived it, from its annotation."""
    try:
        said = check_readable(writes.annotation_file(app, native_id)).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None, False
    title = None
    if found := writes.TITLE.search(said):
        try:
            title = json.loads(found[1])
        except ValueError:
            title = found[1][1:-1]
    return title or None, bool(_ARCHIVED.search(writes.TITLE.sub("", said)))


def _when(text: object) -> datetime | None:
    """A time of the summaries database: Go's, to the nanosecond."""
    if not isinstance(text, str):
        return None
    try:
        found = datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", text))
    except ValueError:
        return None
    return found if found.tzinfo and found.year > 1 else None


def _first_workspace(row: Mapping[str, Any]) -> Path | None:
    try:
        uris = json.loads(row.get("workspace_uris") or "[]")
        return next((f for uri in uris if (f := projects.folder_of(uri))), None)
    except (ValueError, TypeError):
        return None


def _files(app: Path, native_id: str, database: Path) -> list[Path]:
    """The files of one conversation that change while it is used or renamed."""
    found = [database, database.with_name(f"{database.name}-wal"), writes.annotation_file(app, native_id)]
    if said := transcript.path_of(app, native_id):
        found.append(said)
    return [path for path in found if path.is_file()]


def _stamps(paths: list[Path]) -> list[FileStamp]:
    found = []
    for path in paths:
        stat = path.stat()
        found.append(FileStamp(path=path, size=stat.st_size, mtime_ns=stat.st_mtime_ns))
    return found


@dataclass(frozen=True)
class _Details:
    """What only the messages say."""

    messages: int = 0
    models: tuple[str, ...] = ()
    first_prompt: str | None = None


def _details(app: Path, native_id: str) -> _Details:
    try:
        messages = transcript.read(app, native_id) or []
    except (OSError, ValueError):
        return _Details()
    typed = (b.text for m in messages if m.role == "user" for b in m.blocks if isinstance(b, TextBlock))
    return _Details(len(messages), tuple(dict.fromkeys(m.model for m in messages if m.model)), next(typed, None))


@dataclass(frozen=True)
class _Read:
    """What was read of one conversation, kept until its files change."""

    version: str
    stamps: list[FileStamp]
    facts: Facts
    details: _Details


@dataclass(frozen=True)
class _Family:
    """The conversations of one folder and who started whom."""

    found: dict[str, Path]
    summaries: dict[str, dict[str, Any]]
    read: dict[str, _Read]
    parents: dict[str, str | None]

    def with_helpers(self, natives: list[str]) -> list[str]:
        """These, and every sub-agent below them."""
        children: dict[str, list[str]] = defaultdict(list)
        for child, parent in self.parents.items():
            if parent:
                children[parent].append(child)
        all_of = list(natives)
        for native in all_of:  # grows as helpers of helpers are found
            all_of.extend(child for child in children.get(native, []) if child not in all_of)
        return all_of


@dataclass
class AntigravityAdapter:
    """One of the two agents. A subclass says which: its id, its folder under `~/.gemini` and how it is started."""

    home: Path = field(default_factory=Path.home)
    env: Mapping[str, str] = field(default_factory=lambda: os.environ)
    extra_profiles: list[Path] = field(default_factory=list)
    mcp_key: bytes = b""
    _known: dict[tuple[Path, str], _Read] = field(default_factory=dict)

    id: AgentId = "antigravity"
    folder: str = "antigravity"
    surface: Surface = "desktop"
    source: int = 1
    """The number the program gives to the conversations it makes."""

    @property
    def gemini(self) -> Path:
        return self.home / ".gemini"

    def detect(self) -> list[Profile]:
        found: dict[Path, Path] = {}
        for app in (self.gemini / self.folder, *(p.expanduser() for p in self.extra_profiles)):
            if (app / "conversations").is_dir() and app.name == self.folder:
                found.setdefault(app.resolve(), app)
        account = account_from_login(self.home) if found else None
        return [
            Profile(
                id=f"{self.id}:{short_path(app, self.home)}",
                agent=self.id,
                kind="config-dir",
                root=app,
                account=account,
            )
            for app in found.values()
        ]

    def account(self, profile: Profile) -> AccountInfo | None:
        return profile.account

    def installed_version(self) -> str | None:
        """None: asking either program can start its engine, and the files that name a version hold secrets."""
        return None

    def is_live(self, profile: Profile) -> bool:
        return self.live_status(profile).live

    def live_status(
        self,
        profile: Profile,
        *,
        in_container: bool = False,
        window: float = 10.0,
        ignore: Collection[Path] = (),
        sessions: Collection[str] | None = None,
    ) -> LiveStatus:
        """Whether a conversation was written to a moment ago. The presence locks stay after a program ends, so they
        say nothing."""
        app = profile.root
        chosen = conversations(app)
        wanted = chosen if sessions is None else [native for native in sessions if native in chosen]
        changed = [p for native in wanted for p in _files(app, native, chosen[native]) if p not in ignore]
        reasons = []
        if any_written_recently(changed, window=window):
            reasons.append(f"an {self.name} conversation changed in the last {window:g} seconds")
        return LiveStatus(live=bool(reasons), reasons=reasons, process_check=not in_container)

    @property
    def name(self) -> str:
        return "Antigravity" if self.surface == "desktop" else "Antigravity CLI"

    def watched_files(self, profile: Profile) -> list[Path]:
        root = profile.root
        return [root / "conversations", root / SUMMARIES, root / "annotations", root / "brain"]

    def _profile(self, ref: SessionRef) -> Profile:
        profile = next((p for p in self.detect() if p.id == ref.profile_id), None)
        if profile is None:
            raise KeyError(f"unknown profile {ref.profile_id}")
        return profile

    def _read(self, app: Path, native_id: str, database: Path) -> _Read:
        stamps = _stamps(_files(app, native_id, database))
        version = fingerprint(stamps)
        before = self._known.get((app, native_id))
        if before is None or before.version != version:
            before = _Read(version, stamps, facts(database), _details(app, native_id))
            self._known[app, native_id] = before
        return before

    def _family(self, app: Path) -> "_Family":
        found, summaries = conversations(app), _summaries(app)
        read = {native: self._read(app, native, database) for native, database in found.items()}
        parents = {
            native: summaries.get(native, {}).get("parent_conversation_id") or one.facts.parent
            for native, one in read.items()
        }
        return _Family(found, summaries, read, parents)

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        family = self._family(profile.root)
        for native, database in family.found.items():
            if family.parents[native] in family.found:  # a sub-agent is part of what started it
                continue
            own = [family.read[n] for n in family.with_helpers([native])]
            yield self._meta(profile, database, family.read[native], family.summaries.get(native, {}), own)

    mcp_transports = extensions.TRANSPORTS
    skill_fields = extensions.SKILL_FIELDS

    def skills_dir(self, profile: Profile, scope: str, project: Path | None) -> Path | None:
        return extensions.skills_dir(self.gemini, scope, project)

    def plan_mcp(self, profile: Profile, changes: list[McpChange]) -> list[FileAction]:
        """The file changes that set or delete servers in `~/.gemini/config/mcp_config.json` (FR-MCP-04 to 08)."""
        return extensions.plan_mcp(self.gemini, changes)

    def plan_delete(self, *metas: SessionMeta) -> list[FileAction]:
        """The conversations and their sub-agents."""
        if not metas:
            return []
        app = self._profile(metas[0].ref).root
        return writes.delete(app, self._family(app).with_helpers([m.ref.native_id for m in metas]))

    def plan_rename(self, meta: SessionMeta, title: str) -> list[FileAction]:
        return writes.rename(self._profile(meta.ref).root, meta.ref.native_id, title)

    def _database(self, meta: SessionMeta) -> Path:
        path = conversations(self._profile(meta.ref).root).get(meta.ref.native_id)
        if path is None:
            raise FileNotFoundError(f"no {self.name} conversation {meta.ref.native_id}")
        return path

    def _said(self, app: Path, native_id: str) -> transcript.Conversation:
        path = transcript.path_of(app, native_id)
        return transcript.Conversation() if path is None else transcript.conversation(path)

    def _added(self) -> list[str]:
        """The desktop app lists what it found when it started."""
        if self.surface != "desktop":
            return []
        return [f"If {self.name} is open, restart it to see the conversation."]

    def plan_edit(self, meta: SessionMeta, message: str, text: str, block: int) -> tuple[list[FileAction], str]:
        app, native, database = self._profile(meta.ref).root, meta.ref.native_id, self._database(meta)
        _inner, rows = steps.read(database)
        new = history.edit(rows, self._said(app, native), message, text, block)
        return writes.edit(app, native, database, new.index, new.row, new.line), new.role

    def plan_fork(
        self,
        meta: SessionMeta,
        new_id: str,
        remove: set[str],
        trim: set[str],
        title: str | None,
        rewrite: PathRewrite | None = None,
    ) -> ForkDraft:
        """A second conversation. Its sub-agents and the files the program made for it stay with the original."""
        app, native, database = self._profile(meta.ref).root, meta.ref.native_id, self._database(meta)
        _inner, rows = steps.read(database)
        logs = transcript.logs_of(app, native)
        said = {name: history.records(logs / name) for name in transcript.NAMES if (logs / name).is_file()}
        forked = history.fork(rows, said, self._said(app, native), remove, trim, rewrite)
        cwd = rewrite.new if rewrite is not None else str(meta.cwd) if meta.cwd else None
        project = facts(database).project if rewrite is None else None
        place = projects.Place(project) if project else self._place(cwd)
        content = self._new_database(new_id, forked.rows, cwd, place.project)
        return ForkDraft(
            new_id,
            [*writes.new(app, new_id, content, forked.transcripts, title or meta.title), *place.actions],
            len(remove),
            len(trim),
            forked.tokens_before,
            forked.tokens_after,
            forked.words,
            self._added(),
        )

    def _place(self, cwd: str | None) -> projects.Place:
        """`agy` keeps its conversations in a project of its own; the app lists each under its folder's."""
        if cwd is None:
            return projects.Place(projects.CLI_PROJECT)
        if self.surface != "desktop":
            return projects.Place(projects.known(self.gemini, cwd) or projects.CLI_PROJECT)
        return projects.place(self.gemini, cwd, self.env)

    def linked_folders(self, profile: Profile) -> list[Path]:
        """The projects are beside the profile, where both programs find them."""
        return [projects.folder(self.gemini)]

    def _new_database(self, native: str, rows: list[steps.Row], cwd: str | None, project: str) -> bytes:
        now, inner = time.time_ns() // 1_000_000, str(uuid.uuid4())
        placed = steps.placed(rows, inner, native, now)
        return steps.database(native, inner, self.source, placed, steps.about(native, cwd, project, now))

    def plan_import(
        self,
        session: UIRSession,
        profile: Profile,
        cwd: str,
        new_id: str,
        title: str | None,
        closing_note: str | None = None,
    ) -> ImportDraft:
        built = importer.rebuild(session, time.time_ns() // 1_000_000, closing_note)
        place = self._place(cwd)
        content = self._new_database(new_id, built.rows, cwd, place.project)
        actions = writes.new(profile.root, new_id, content, built.transcripts, title or session.title)
        return ImportDraft(new_id, [*actions, *place.actions], [*built.notes, *self._added()])

    def plan_reimport(
        self,
        session: UIRSession,
        profile: Profile,
        existing: SessionMeta,
        cwd: str,
        closing_note: str | None = None,
    ) -> ImportDraft:
        """The conversation written again into the same one."""
        native, database, now = existing.ref.native_id, self._database(existing), time.time_ns() // 1_000_000
        inner, _rows = steps.read(database)
        built = importer.rebuild(session, now, closing_note)
        listed = _summaries(profile.root).get(native, {}).get("project_id")
        place = projects.Place(listed) if listed else self._place(cwd)
        about = steps.about(native, cwd, place.project, now)
        placed = steps.placed(built.rows, inner, native, now)
        actions = writes.rewritten(profile.root, native, database, placed, about, built.transcripts)
        stays = [STAYS] if listed == projects.CLI_PROJECT and self.surface == "desktop" else []
        return ImportDraft(native, [*actions, *place.actions], [*built.notes, *stays, *self._added()])

    def _meta(
        self, profile: Profile, database: Path, one: _Read, row: Mapping[str, Any], own: list[_Read]
    ) -> SessionMeta:
        app, native = profile.root, database.stem
        named, archived = annotation(app, native)
        title = named or row.get("title") or one.details.first_prompt
        created = one.facts.created or UNKNOWN_TIME
        updated = _when(row.get("last_modified_time")) or one.facts.updated or created
        cwd = (
            _first_workspace(row)
            or projects.folder_of(one.facts.folder)
            or projects.first_folder(self.gemini, row.get("project_id") or one.facts.project)
        )
        stamps = [stamp for each in own for stamp in each.stamps]
        said = json.dumps(dict(sorted(row.items())), default=str)
        mark = hashlib.sha256(said.encode()).hexdigest()[:16]
        path = transcript.path_of(app, native)
        return SessionMeta(
            ref=SessionRef(agent=profile.agent, profile_id=profile.id, native_id=native),
            title=clean_title(str(title)) if title else None,
            cwd=cwd,
            created_at=created,
            updated_at=max(updated, created),
            message_count=one.details.messages,
            size_bytes=sum(stamp.size for stamp in stamps),
            models=list(one.details.models),
            surfaces=[self.surface],
            archived=archived,
            sources=[SessionSource(role="transcript", path=path or database)],
            fingerprint=f"{fingerprint(stamps)}:{mark}",
        )

    def read_session(self, ref: SessionRef) -> UIRSession:
        profile = self._profile(ref)
        meta = next((m for m in self.list_sessions(profile) if m.ref.native_id == ref.native_id), None)
        if meta is None:
            raise FileNotFoundError(f"no {self.name} conversation {ref.native_id}")
        return self.read_listed(profile, meta)

    def read_listed(self, profile: Profile, meta: SessionMeta) -> UIRSession:
        ref = meta.ref
        messages = transcript.read(profile.root, ref.native_id)
        if messages is None:
            note = UIRMessage(id="no-transcript", role="system", blocks=[TextBlock(text=NO_TRANSCRIPT)])
            messages = [note]
        return UIRSession(
            id=ref.key,
            source=UIRSource(agent=self.id, native_id=ref.native_id, paths=[s.path for s in meta.sources]),
            title=meta.title,
            cwd=str(meta.cwd) if meta.cwd else None,
            created_at=meta.created_at,
            updated_at=meta.updated_at,
            messages=messages,
        )

    def resume_command(self, ref: SessionRef) -> str:
        """None for the desktop app: a conversation is opened in it, and no command opens one."""
        self._profile(ref)
        return ""

    def start_command(
        self, profile: Profile, folder: str, *, session: str | None = None, prompt: str | None = None
    ) -> str | None:
        return None

    def list_skills(self, profile: Profile) -> list[Skill]:
        return extensions.list_skills(self.id, profile, self.gemini)

    def read_mcp(self, profile: Profile) -> list[McpEntry]:
        return extensions.read_mcp(self.id, profile, self.mcp_key, self.gemini)

    def config_sources(self, profile: Profile) -> list[Path]:
        """The same two for both programs, so they are one column."""
        return extensions.config_sources(self.gemini)


def resume(native_id: str) -> str:
    return f"agy --conversation {shlex.quote(native_id)}"


def start(folder: str, session: str | None, prompt: str | None) -> str:
    words = ["agy", *(("--conversation", session) if session else ())]
    if prompt:
        words += ["--prompt-interactive", prompt]
    return command_line(folder, words, {})
