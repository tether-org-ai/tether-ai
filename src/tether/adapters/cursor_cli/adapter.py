"""The Cursor CLI adapter: the sessions of the `agent` command."""

import json
import os
import shlex
import sqlite3
import time
from collections.abc import Collection, Iterator, Mapping
from pathlib import Path

from tether.adapters.cursor_cli import extensions, history, importer, store, writing
from tether.adapters.cursor_cli.profiles import AGENT, find_profiles, usual_folder
from tether.adapters.cursor_cli.sessions import UNKNOWN_TIME, SessionList
from tether.adapters.sdk import cursor_extensions
from tether.adapters.sdk.cursor_blobs import when
from tether.adapters.sdk.forking import ForkDraft, ImportDraft, ImportRefused
from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.mcp_write import McpChange
from tether.adapters.sdk.shell import command_line
from tether.adapters.sdk.sqlite import read_tables
from tether.adapters.sdk.text import any_written_recently, clean_title
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.operations import FileAction, LiveStatus
from tether.domain.paths import PathRewrite
from tether.domain.session import SessionMeta
from tether.domain.uir import UIRSession, UIRSource


class Adapter:
    id = AGENT
    tested_versions = ["2.0.21"]  # noqa: RUF012 - the protocol declares a plain list attribute
    capabilities = {  # noqa: RUF012
        "sessions.read", "sessions.write", "skills.read", "mcp.read", "accounts", "skills.write", "mcp.write",
    }  # fmt: skip

    def __init__(
        self,
        home: Path | None = None,
        env: Mapping[str, str] | None = None,
        extra_profiles: list[Path] | None = None,
        mcp_key: bytes = b"",
    ) -> None:
        self.home = home or Path.home()
        self.env = os.environ if env is None else env
        self.extra_profiles = extra_profiles or []
        self.mcp_key = mcp_key
        self._lists: dict[Path, SessionList] = {}

    def detect(self) -> list[Profile]:
        return find_profiles(self.home, self.env, self.extra_profiles)

    def account(self, profile: Profile) -> AccountInfo | None:
        return profile.account

    def installed_version(self) -> str | None:
        """From the CLI's own version file: running `agent` can start its daemon."""
        path = usual_folder(self.home, self.env) / "agent-host-version.json"
        try:
            version = json.loads(check_readable(path).read_text(encoding="utf-8")).get("version")
        except (OSError, ValueError, AttributeError):
            return None
        return str(version) if version else None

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
        """Whether a session was written to a moment ago. The CLI's lock files stay after it ends, so they say
        nothing."""
        chosen = (
            store.folders(profile.root)
            if sessions is None
            else [f for native in sessions if (f := store.folder_of(profile.root, native)) is not None]
        )
        changed = [path for folder in chosen for path in folder.files if path not in ignore]
        reasons = []
        if any_written_recently(changed, window=window):
            reasons.append(f"a Cursor CLI session changed in the last {window:g} seconds")
        return LiveStatus(live=bool(reasons), reasons=reasons, process_check=not in_container)

    def watched_files(self, profile: Profile) -> list[Path]:
        """The sessions. The folder also holds the program's downloads and its logs."""
        return [store.sessions_dir(profile.root), profile.root / "agent-host" / "data.sqlite"]

    def _profile(self, ref: SessionRef) -> Profile:
        profile = next((p for p in self.detect() if p.id == ref.profile_id), None)
        if profile is None:
            raise KeyError(f"unknown profile {ref.profile_id}")
        return profile

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        yield from self._lists.setdefault(profile.root, SessionList(profile.root)).sessions(profile)

    def read_session(self, ref: SessionRef) -> UIRSession:
        folder = store.folder_of(self._profile(ref).root, ref.native_id)
        if folder is None:
            raise FileNotFoundError(f"no Cursor CLI session {ref.native_id}")
        read = store.conversation(folder)
        meta = folder.meta
        created = when(meta.get("createdAtMs")) or UNKNOWN_TIME
        title, paths = meta.get("title"), meta.get("workspacePaths")
        return UIRSession(
            id=ref.key,
            source=UIRSource(
                agent=self.id,
                agent_version=self.installed_version(),
                native_id=ref.native_id,
                paths=[folder.database],
            ),
            title=clean_title(title) if isinstance(title, str) and title else None,
            cwd=paths[0] if isinstance(paths, list) and paths and isinstance(paths[0], str) else None,
            created_at=created,
            updated_at=when(meta.get("updatedAtMs")) or created,
            messages=read.messages,
            passthrough=read.others,
        )

    # --- changes ----------------------------------------------------------------------------------

    def _folder(self, meta: SessionMeta) -> store.Folder:
        folder = store.folder_of(self._profile(meta.ref).root, meta.ref.native_id)
        if folder is None:
            raise FileNotFoundError(f"no Cursor CLI session {meta.ref.native_id}")
        return folder

    def _conversation(self, folder: store.Folder) -> tuple[bytes, dict[str, bytes]]:
        """The session's root and all of its blobs."""

        def look(db: sqlite3.Connection) -> tuple[bytes, dict[str, bytes]]:
            blobs = {}
            for row in db.execute("SELECT key, value FROM cursorDiskKV"):
                key, value = str(row["key"]), row["value"]
                if key.startswith("agentKv:blob:"):
                    blobs[key.removeprefix("agentKv:blob:")] = value.encode() if isinstance(value, str) else value
            return blobs.get(str(folder.meta.get("latestRootBlobIdHex")), b""), blobs

        if folder.meta.get("schemaVersion") != store.SCHEMA:
            raise ImportRefused("This session is in a version of the Cursor CLI's format that Tether.ai can't change.")
        return read_tables(folder.database, {"cursorDiskKV": ("key", "value")}, look)

    def plan_delete(self, *metas: SessionMeta) -> list[FileAction]:
        """The sessions and their sub-agents, as `agent sessions delete` removes them."""
        if not metas:
            return []
        root = self._profile(metas[0].ref).root
        children: dict[str, list[str]] = {}
        for child, parent in store.parents(root).items():
            children.setdefault(parent, []).append(child)
        mine = [m.ref.native_id for m in metas]
        for native in mine:  # grows as helpers of helpers are found
            mine.extend(c for c in children.get(native, []) if c not in mine)
        return writing.delete(root, mine)

    def plan_rename(self, meta: SessionMeta, title: str) -> list[FileAction]:
        return writing.rename(self._folder(meta), title)

    def plan_edit(self, meta: SessionMeta, message: str, text: str, block: int) -> tuple[list[FileAction], str]:
        folder = self._folder(meta)
        root, blobs = self._conversation(folder)
        name, new, role = history.edit(root, blobs, message, text, block)
        return writing.rewritten(folder, name, new, time.time_ns() // 1_000_000), role

    def plan_fork(
        self,
        meta: SessionMeta,
        new_id: str,
        remove: set[str],
        trim: set[str],
        title: str | None,
        rewrite: PathRewrite | None = None,
    ) -> ForkDraft:
        """A second session with blobs of its own. Its sub-agents and the CLI's copies of files stay with the
        original."""
        folder, now = self._folder(meta), time.time_ns() // 1_000_000
        root, blobs = self._conversation(folder)
        forked = history.fork(root, blobs, (meta.ref.native_id, new_id), remove, trim, rewrite)
        paths = folder.meta.get("workspacePaths")
        cwd = rewrite.new if rewrite is not None else str(paths[0]) if isinstance(paths, list) and paths else ""
        actions = writing.new_session(
            self._profile(meta.ref).root,
            new_id,
            forked.root,
            forked.blobs,
            cwd=cwd,
            title=title or meta.title,
            created=now,
            now=now,
        )
        return ForkDraft(
            new_id,
            actions,
            forked.removed_messages,
            forked.trimmed_outputs,
            forked.tokens_before,
            forked.tokens_after,
            forked.words,
        )

    def conversation_stamp(self, meta: SessionMeta) -> str | None:
        """The name of the root, which changes with every message."""
        folder = store.folder_of(self._profile(meta.ref).root, meta.ref.native_id)
        return None if folder is None else str(folder.meta.get("latestRootBlobIdHex") or "") or None

    def _rebuilt(self, session: UIRSession, now: int, cwd: str, closing_note: str | None) -> importer.Imported:
        try:
            return importer.rebuild(session, now, cwd, closing_note)
        except importer.CannotImport as error:
            raise ImportRefused(str(error)) from error

    def plan_import(
        self,
        session: UIRSession,
        profile: Profile,
        cwd: str,
        new_id: str,
        title: str | None,
        closing_note: str | None = None,
    ) -> ImportDraft:
        if not writing.daemon(profile.root).is_file():
            raise ImportRefused("The Cursor CLI has not run here yet. Start it once, then try again.")
        now = time.time_ns() // 1_000_000
        built = self._rebuilt(session, now, cwd, closing_note)
        created = int(session.created_at.timestamp() * 1000) if session.created_at else now
        actions = writing.new_session(
            profile.root,
            new_id,
            built.root,
            built.blobs,
            cwd=cwd,
            title=title or session.title,
            created=created,
            now=now,
        )
        return ImportDraft(new_id, actions, built.notes, built.root)

    def plan_reimport(
        self,
        session: UIRSession,
        profile: Profile,
        existing: SessionMeta,
        cwd: str,
        closing_note: str | None = None,
    ) -> ImportDraft:
        """The conversation written again into the same session."""
        folder, now = self._folder(existing), time.time_ns() // 1_000_000
        built = self._rebuilt(session, now, cwd, closing_note)
        actions = writing.rewritten(folder, built.root, built.blobs, now, only=True)
        return ImportDraft(existing.ref.native_id, actions, built.notes, built.root)

    def _env(self, profile: Profile) -> dict[str, Path | str]:
        return {} if profile.root == self.home / ".grok" else {"GROK_HOME": profile.root}

    def resume_command(self, ref: SessionRef) -> str:
        env = [f"{name}={shlex.quote(str(value))}" for name, value in self._env(self._profile(ref)).items()]
        return " ".join([*env, "agent", "--resume", shlex.quote(ref.native_id)])

    def start_command(
        self, profile: Profile, folder: str, *, session: str | None = None, prompt: str | None = None
    ) -> str | None:
        words = ["agent", *(("--resume", session) if session else ())]
        if prompt:
            words += ["--", prompt] if prompt.startswith("-") else [prompt]
        return command_line(folder, words, self._env(profile))

    mcp_transports = cursor_extensions.TRANSPORTS
    skill_fields = cursor_extensions.SKILL_FIELDS

    def skills_dir(self, profile: Profile, scope: str, project: Path | None) -> Path | None:
        return cursor_extensions.skills_dir(self.home, scope, project)

    def plan_mcp(self, profile: Profile, changes: list[McpChange]) -> list[FileAction]:
        """As the desktop app's, in the file both read. A name the CLI's own config has would win over it."""
        extensions.check_own(profile.root, changes)
        return cursor_extensions.plan_mcp(self.home, changes)

    def list_skills(self, profile: Profile) -> list[Skill]:
        return extensions.list_skills(profile, self.home, self.id)

    def read_mcp(self, profile: Profile) -> list[McpEntry]:
        return extensions.read_mcp(profile, self.home, self.id, self.mcp_key)

    def config_sources(self, profile: Profile) -> list[Path]:
        return extensions.config_sources(profile, self.home)
