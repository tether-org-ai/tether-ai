"""The OpenCode adapter: sessions, accounts, skills and MCP servers of OpenCode's CLI and desktop app."""

import os
import shlex
import sqlite3
import time
from collections.abc import Collection, Iterator, Mapping
from dataclasses import replace
from pathlib import Path

from tether.adapters.opencode import database, extensions, importer, writing
from tether.adapters.opencode.fork import fork_messages
from tether.adapters.opencode.messages import conversation, message_rows, when
from tether.adapters.opencode.profiles import AGENT, Folders, find_profiles, folders_of
from tether.adapters.opencode.sessions import SessionList, descendants
from tether.adapters.sdk.forking import ForkDraft, ImportDraft, ImportRefused
from tether.adapters.sdk.live import pid_alive, processes_named, read_pid
from tether.adapters.sdk.mcp_write import McpChange
from tether.adapters.sdk.shell import command_line
from tether.adapters.sdk.sqlite import Statement
from tether.adapters.sdk.text import any_written_recently, clean_title
from tether.adapters.versions import run_version_command
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.operations import FileAction, LiveStatus
from tether.domain.paths import PathRewrite
from tether.domain.session import SessionMeta
from tether.domain.uir import UIRSession, UIRSource


class Adapter:
    id = AGENT
    tested_versions = ["2.5.1"]  # noqa: RUF012 - the protocol declares a plain list attribute
    capabilities = {  # noqa: RUF012
        "sessions.read", "skills.read", "mcp.read", "accounts", "sessions.write", "skills.write", "mcp.write",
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
        return run_version_command(("opencode", "--version"))

    def folders(self, profile: Profile) -> Folders:
        return folders_of(profile.root, self.home, self.env)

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
        """Whether one of the sessions was written to a moment ago, or, for a change of the settings, whether those
        were. A running OpenCode is only a warning: its service stays on after the last window is closed, it reads the
        database again for each request, and it never rewrites the settings by itself."""
        pid = read_pid(self.folders(profile).state / "service.json")  # the pid is all that is kept of this file
        running = None if in_container else processes_named("opencode")
        warnings = []
        if (pid is not None and (in_container or pid_alive(pid))) or running:
            warnings.append(
                "OpenCode is running. Open the session again to see this change."
                if sessions is not None
                else "OpenCode is running. Run `opencode reload` or restart it to use this change."
            )
        reasons = []
        if sessions is None:
            changed = [p for p in self.config_sources(profile) if p.is_file() and p not in ignore]
            if any_written_recently(changed, window=window):
                reasons.append(f"OpenCode's settings changed in the last {window:g} seconds")
        elif self._written_recently(profile, sessions, window, ignore):
            reasons.append(f"the session changed in the last {window:g} seconds")
        return LiveStatus(live=bool(reasons), reasons=reasons, warnings=warnings, process_check=running is not None)

    def watched_files(self, profile: Profile) -> list[Path]:
        """The database and its write-ahead log. The folder also holds OpenCode's logs, snapshots and repositories."""
        return [profile.root / database.NAME, profile.root / f"{database.NAME}-wal"]

    def _written_recently(
        self, profile: Profile, sessions: Collection[str], window: float, ignore: Collection[Path]
    ) -> bool:
        path = profile.root / database.NAME
        if not sessions or path in ignore or not path.is_file():
            return False

        def newest(db: sqlite3.Connection) -> int:
            mine = [i for native in sessions for i in (native, *descendants(db, native))]
            marks = ", ".join("?" for _ in mine)
            row = db.execute(f"SELECT max(time_updated) FROM session_v2 WHERE id IN ({marks})", mine).fetchone()  # noqa: S608 - only question marks
            return row[0] or 0

        return time.time() - database.read(path, newest) / 1000 < window

    def _database(self, ref: SessionRef) -> Path:
        profile = next((p for p in self.detect() if p.id == ref.profile_id), None)
        if profile is None:
            raise KeyError(f"unknown profile {ref.profile_id}")
        return profile.root / database.NAME

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        path = profile.root / database.NAME
        if path.is_file():
            yield from self._lists.setdefault(path, SessionList(path)).sessions(profile)

    def read_session(self, ref: SessionRef) -> UIRSession:
        path = self._database(ref)
        session, rows = database.read(
            path,
            lambda db: (
                db.execute("SELECT * FROM session_v2 WHERE id = ?", (ref.native_id,)).fetchone(),
                message_rows(db, ref.native_id),
            ),
        )
        if session is None:
            raise FileNotFoundError(f"no session {ref.native_id} in OpenCode's database")
        messages, others = conversation(rows)
        return UIRSession(
            id=ref.key,
            source=UIRSource(agent=self.id, agent_version=session["version"], native_id=ref.native_id, paths=[path]),
            title=clean_title(session["title"]) if session["title"] else None,
            cwd=session["directory"] or None,
            created_at=when(session["time_created"]),
            updated_at=when(max(session["time_updated"], session["time_created"])),
            messages=messages,
            passthrough=others,
        )

    # --- changes: rows of the database, and never a copy of it ----------------------------------

    def _change(self, path: Path, statements: list[Statement]) -> list[FileAction]:
        return [FileAction(kind="sqlite", path=path, sql=statements, private=True)]

    def plan_delete(self, *metas: SessionMeta) -> list[FileAction]:
        """The sessions and their sub-agents, as `opencode session delete` removes them."""
        if not metas:
            return []
        path = self._database(metas[0].ref)

        def look(db: sqlite3.Connection) -> list[Statement]:
            mine = dict.fromkeys(i for m in metas for i in (m.ref.native_id, *descendants(db, m.ref.native_id)))
            return writing.delete_sessions(db, list(mine))

        return self._change(path, database.read(path, look))

    def plan_rename(self, meta: SessionMeta, title: str) -> list[FileAction]:
        statement = ("UPDATE session_v2 SET title = ? WHERE id = ?", (title, meta.ref.native_id))
        return self._change(self._database(meta.ref), [statement])

    def plan_edit(self, meta: SessionMeta, message: str, text: str, block: int) -> tuple[list[FileAction], str]:
        path = self._database(meta.ref)
        rows = database.read(path, lambda db: message_rows(db, meta.ref.native_id))
        statements, role = writing.edit_message(rows, message, text, block, time.time_ns() // 1_000_000)
        return self._change(path, statements), role

    def plan_fork(
        self,
        meta: SessionMeta,
        new_id: str,
        remove: set[str],
        trim: set[str],
        title: str | None,
        rewrite: PathRewrite | None = None,
    ) -> ForkDraft:
        """A new session with messages of its own, as OpenCode's own fork has. Its sub-agents stay with the original,
        and so do the permissions the person gave there."""
        path, now = self._database(meta.ref), time.time_ns() // 1_000_000
        native = writing.session_id(now)

        def look(db: sqlite3.Connection) -> ForkDraft:
            session = db.execute("SELECT * FROM session_v2 WHERE id = ?", (meta.ref.native_id,)).fetchone()
            if session is None:
                raise FileNotFoundError(f"no session {meta.ref.native_id} in OpenCode's database")
            forked = fork_messages(message_rows(db, meta.ref.native_id), remove, trim, rewrite)
            statements, _stamp = writing.new_session(
                db,
                native,
                forked.messages,
                forked.ids,
                cwd=session["directory"] if rewrite is None else rewrite.new,
                title=title,
                version=session["version"],
                created=now,
                now=now,
                also={"agent": session["agent"], "model": session["model"], "time_archived": session["time_archived"]},
            )
            return ForkDraft(
                native,
                self._change(path, statements),
                forked.removed_messages,
                forked.trimmed_outputs,
                forked.tokens_before,
                forked.tokens_after,
                forked.words,
            )

        return database.read(path, look)

    def conversation_stamp(self, meta: SessionMeta) -> str | None:
        path = self._database(meta.ref)
        return database.read(path, lambda db: writing.stored_stamp(db, meta.ref.native_id))

    def _added(
        self,
        session: UIRSession,
        path: Path,
        native: str,
        cwd: str,
        title: str | None,
        closing_note: str | None,
    ) -> tuple[list[Statement], ImportDraft]:
        """The statements that write `session` as `native`, and a draft without them."""
        now = time.time_ns() // 1_000_000
        try:
            built = importer.rebuild(session, now, closing_note)
        except importer.CannotImport as error:
            raise ImportRefused(str(error)) from error
        ours = session.source.agent_version if session.source.agent == self.id else None
        version = ours or self.installed_version() or self.tested_versions[0]
        created = int(session.created_at.timestamp() * 1000) if session.created_at else now

        def look(db: sqlite3.Connection) -> tuple[list[Statement], str]:
            if missing := writing.missing_for_writing(db):
                raise ImportRefused(f"This version of OpenCode keeps sessions differently: no {', '.join(missing)}.")
            return writing.new_session(
                db,
                native,
                built.messages,
                built.ids,
                cwd=cwd,
                title=title,
                version=version,
                created=created,
                now=now,
            )

        statements, stamp = database.read(path, look)
        return statements, ImportDraft(native, [], built.notes, stamp)

    def plan_import(
        self,
        session: UIRSession,
        profile: Profile,
        cwd: str,
        new_id: str,
        title: str | None,
        closing_note: str | None = None,
    ) -> ImportDraft:
        """The rows `opencode session import` would write (ADR-17), under an id of OpenCode's kind."""
        path = profile.root / database.NAME
        if not path.is_file():
            raise ImportRefused("OpenCode has no database yet. Start OpenCode once, then try again.")
        native = writing.session_id(time.time_ns() // 1_000_000)
        statements, draft = self._added(session, path, native, cwd, title, closing_note)
        return replace(draft, actions=self._change(path, statements))

    def plan_reimport(
        self,
        session: UIRSession,
        profile: Profile,
        existing: SessionMeta,
        cwd: str,
        closing_note: str | None = None,
    ) -> ImportDraft:
        """The conversation written again under the same id, so OpenCode lists one session and not two."""
        path = profile.root / database.NAME
        statements, draft = self._added(session, path, existing.ref.native_id, cwd, existing.title, closing_note)
        (delete,) = self.plan_delete(existing)
        return replace(draft, actions=self._change(path, [*(delete.sql or []), *statements]))

    def _env(self, profile: Profile) -> dict[str, Path | str]:
        """What a command needs to use this profile's data folder."""
        usual = self.home / ".local" / "share" / "opencode"
        return {} if profile.root == usual else {"XDG_DATA_HOME": profile.root.parent}

    def resume_command(self, ref: SessionRef) -> str:
        profile = next((p for p in self.detect() if p.id == ref.profile_id), None)
        if profile is None:
            raise KeyError(f"unknown profile {ref.profile_id}")
        env = [f"{name}={shlex.quote(str(value))}" for name, value in self._env(profile).items()]
        return " ".join([*env, "opencode", "--session", shlex.quote(ref.native_id)])

    def start_command(
        self, profile: Profile, folder: str, *, session: str | None = None, prompt: str | None = None
    ) -> str | None:
        words = ["opencode", *(("--session", session) if session else ()), *(("--prompt", prompt) if prompt else ())]
        return command_line(folder, words, self._env(profile))

    def list_skills(self, profile: Profile) -> list[Skill]:
        return extensions.list_skills(profile, self.folders(profile), self.id)

    def read_mcp(self, profile: Profile) -> list[McpEntry]:
        return extensions.read_mcp(profile, self.folders(profile), self.id, self.mcp_key)

    mcp_transports = extensions.TRANSPORTS
    skill_fields = extensions.SKILL_FIELDS

    def skills_dir(self, profile: Profile, scope: str, project: Path | None) -> Path | None:
        return extensions.skills_dir(self.folders(profile), scope, project)

    def plan_mcp(self, profile: Profile, changes: list[McpChange]) -> list[FileAction]:
        """The file changes that set or delete servers in this profile's settings (FR-MCP-04 to 08)."""
        return extensions.plan_mcp(self.folders(profile), changes)

    def config_sources(self, profile: Profile) -> list[Path]:
        return extensions.config_sources(self.folders(profile))
