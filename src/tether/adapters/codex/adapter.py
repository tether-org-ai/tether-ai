"""The Codex adapter: sessions, accounts, skills and MCP servers of one or more Codex homes."""

import json
import os
import shlex
import sqlite3
from collections.abc import Collection, Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path

from tether.adapters.codex import extensions, importer
from tether.adapters.codex.fork import edit_text, fork_rollout
from tether.adapters.codex.profiles import AGENT, find_profiles
from tether.adapters.codex.rollout import (
    is_subagent,
    native_id,
    plain_form,
    present_forms,
    read_rollout,
    rollouts,
    scan_rollout,
    surface_of,
)
from tether.adapters.sdk.forking import ForkDraft, ImportDraft, ImportRefused, rewrite_lines
from tether.adapters.sdk.jsonl import DamagedFile, read_jsonl
from tether.adapters.sdk.live import pid_alive, processes_named, read_pid
from tether.adapters.sdk.mcp_write import McpChange
from tether.adapters.sdk.shell import command_line
from tether.adapters.sdk.text import any_written_recently, clean_title
from tether.adapters.versions import run_version_command
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.operations import FileAction, LiveStatus
from tether.domain.paths import PathRewrite
from tether.domain.session import FileStamp, SessionMeta, SessionSource, fingerprint
from tether.domain.uir import UIRSession
from tether.infra.fingerprint import state_of
from tether.infra.sqlite_read import read_database


def thread_names(root: Path) -> dict[str, str]:
    """The names in session_index.jsonl; the last line for a thread is its current name."""
    path = root / "session_index.jsonl"
    names: dict[str, str] = {}
    if path.is_file():
        for record in read_jsonl(path):
            data = record.data or {}
            thread, name = data.get("id"), data.get("thread_name")
            if isinstance(thread, str) and isinstance(name, str) and name.strip():
                names[thread] = name
    return names


def _rollout_of(meta: SessionMeta) -> Path:
    """The file that holds a session now: Codex may have compressed it, or unpacked it, since it was listed."""
    listed = next(s.path for s in meta.sources if s.role == "transcript")
    return next(iter(present_forms(listed)), listed)


def _write_rollout(rollout: Path, content: bytes) -> list[FileAction]:
    """New content for a rollout. A compressed one becomes the plain file again, which is what Codex does before it adds
    to such a session. The plain file comes first: when both are there it is the one that counts."""
    if rollout == plain_form(rollout):
        return [FileAction(kind="replace", path=rollout, content=content, expected_hash=state_of(rollout))]
    return [
        FileAction(kind="create", path=plain_form(rollout), content=content),
        FileAction(kind="delete", path=rollout, expected_hash=state_of(rollout)),
    ]


def _thread_named(line: bytes) -> object:
    """The thread a line of `session_index.jsonl` names, or None."""
    try:
        data = json.loads(line)
    except ValueError:
        return None
    return data.get("id") if isinstance(data, dict) else None


def _thread_has_name(database: Path, native: str) -> bool:
    """Whether the thread's row has a `name` column to set (read only; anything unexpected says no)."""
    if not database.is_file():
        return False

    def look(conn: sqlite3.Connection) -> bool:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(threads)")}
        return "name" in columns and _is_there(conn, THREAD_ROW, native)

    try:
        return read_database(database, look)
    except sqlite3.Error:
        return False


def _thread_row_actions(database: Path, native: str, row: dict[str, object], *, update: bool) -> list[FileAction]:
    """The statements that give a session its `threads` row in Codex's database, when the database is there and has the
    table the row needs (nothing otherwise: a Codex without a database builds it from the rollouts when it starts).
    An existing row is kept; for an update only what the conversation decides is rewritten (read only, then one
    transaction of the engine)."""
    if not database.is_file():
        return []
    try:
        info = read_database(database, lambda conn: conn.execute("PRAGMA table_info(threads)").fetchall())
    except sqlite3.Error:
        return []
    columns = {str(r[1]) for r in info}
    required = {str(r[1]) for r in info if r[3] and r[4] is None and not r[5]}
    if "id" not in columns or not required <= set(row):
        return []  # a table this version of Tether.ai does not know how to fill: Codex adds the row at `codex resume`
    values = {k: v for k, v in row.items() if k in columns}
    names = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    statements: list[tuple[str, tuple[object, ...]]] = [
        (f"INSERT OR IGNORE INTO threads ({names}) VALUES ({marks})", tuple(values.values()))  # noqa: S608 - the column names are the table's own, from the set above
    ]
    if update:
        decided = [
            k
            for k in (
                "cwd",
                "title",
                "first_user_message",
                "preview",
                "updated_at",
                "updated_at_ms",
                "recency_at",
                "recency_at_ms",
                "cli_version",
            )
            if k in values
        ]
        statements.append(
            (
                f"UPDATE threads SET {', '.join(f'{k} = ?' for k in decided)} WHERE id = ?",  # noqa: S608 - as above
                (*(values[k] for k in decided), native),
            )
        )
    return [FileAction(kind="sqlite", path=database, sql=statements)]


def _unreadable(profile: Profile, path: Path, stat: os.stat_result, name: str | None, *, archived: bool) -> SessionMeta:
    """What is known of a session whose file cannot be read: its name, and what the file system says."""
    stamp = datetime.fromtimestamp(stat.st_mtime, tz=UTC)
    return SessionMeta(
        ref=SessionRef(agent=AGENT, profile_id=profile.id, native_id=native_id(path)),
        title=clean_title(name) if name else None,
        created_at=stamp,
        updated_at=stamp,
        message_count=0,
        size_bytes=stat.st_size,
        archived=archived,
        sources=[SessionSource(role="transcript", path=path)],
        fingerprint=fingerprint([FileStamp(path=path, size=stat.st_size, mtime_ns=stat.st_mtime_ns)], name),
    )


THREAD_ROW = "FROM threads WHERE id = ?"
CATALOG_ROW = "FROM local_thread_catalog WHERE host_id = 'local' AND thread_id = ?"
"""The ChatGPT desktop app's own list of sessions, in `sqlite/codex.db`. It is compared with the sessions on disk only
now and then, so a session deleted elsewhere stays in it; the app itself deletes this row when it deletes one."""


def _is_there(conn: sqlite3.Connection, row: str, native: str) -> bool:
    return conn.execute(f"SELECT 1 {row}", (native,)).fetchone() is not None


def _has_row(database: Path, row: str, native: str) -> bool:
    """Whether one of Codex's databases has this row for a session (read only; a missing or odd database says no)."""
    if not database.is_file():
        return False
    try:
        return read_database(database, lambda conn: _is_there(conn, row, native))
    except sqlite3.Error:
        return False


class Adapter:
    id = AGENT
    tested_versions = ["0.177.4", "0.178.0", "0.179.0", "0.180.0"]  # noqa: RUF012 - the protocol declares a plain list attribute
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

    def detect(self) -> list[Profile]:
        return find_profiles(self.home, self.env, self.extra_profiles)

    def account(self, profile: Profile) -> AccountInfo | None:
        return profile.account

    def installed_version(self) -> str | None:
        return run_version_command(("codex", "--version"))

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
        """The CLI and the desktop app share ~/.codex: the app's daemon writes its pid, and either may be running.
        For a change to the files Codex rewrites for every session (`sessions` is None) any use stops it. For changes to
        particular sessions, or only new ones, just a rollout of theirs that changed a moment ago does, and a running
        Codex is a warning: it may write over what Tether.ai wrote."""
        if sessions is not None:
            return self._session_status(profile, set(sessions), in_container, window, ignore)
        root = profile.root
        reasons: list[str] = []
        daemon = read_pid(root / "app-server-daemon" / "daemon.pid")
        if daemon is not None and (in_container or pid_alive(daemon)):
            reasons.append(
                f"the Codex app server is running (pid {daemon})"
                if not in_container
                else (f"the Codex app server's pid file names pid {daemon}")
            )
        running = None if in_container else processes_named("codex")
        reasons += [f"Codex is running (pid {pid})" for pid in running or []]
        recent = [
            *(path for path, archived in rollouts(root) if not archived),
            *(path for path in (root / "history.jsonl",) if path.is_file()),
            *sorted(root.glob("*.sqlite-wal")),
        ]
        if any_written_recently([p for p in recent if p not in ignore], window=window):
            reasons.append(f"a Codex file changed in the last {window:g} seconds")
        return LiveStatus(live=bool(reasons), reasons=reasons, process_check=running is not None)

    def _session_status(
        self, profile: Profile, sessions: set[str], in_container: bool, window: float, ignore: Collection[Path]
    ) -> LiveStatus:
        root = profile.root
        mine = [path for path, _ in rollouts(root) if native_id(path) in sessions and path not in ignore]
        reasons = (
            [f"the session's rollout changed in the last {window:g} seconds"]
            if any_written_recently(mine, window=window)
            else []
        )
        daemon = read_pid(root / "app-server-daemon" / "daemon.pid")
        running = None if in_container else processes_named("codex")
        warnings = []
        if (daemon is not None and (in_container or pid_alive(daemon))) or running:
            warnings.append(
                "Codex is running. Restart it to see this change. It may write over it; if it does, close Codex and "
                "make the change again."
            )
        return LiveStatus(live=bool(reasons), reasons=reasons, warnings=warnings, process_check=running is not None)

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        names = thread_names(profile.root)
        for found, archived in rollouts(profile.root):
            path = next(iter(present_forms(found)), None)
            if path is None:  # deleted since the folder was read
                continue
            stat = path.stat()
            try:
                scan = scan_rollout(path)
            except DamagedFile:  # listed by its name, so that reading it says what is wrong with it
                yield _unreadable(profile, path, stat, names.get(native_id(path)), archived=archived)
                continue
            if scan.meta is None or scan.records == 0 or is_subagent(scan.meta):
                continue
            stamp = datetime.fromtimestamp(stat.st_mtime, tz=UTC)
            created = scan.created or stamp
            name = names.get(native_id(path))
            title = name or scan.first_prompt
            cwd, account = scan.meta.get("cwd"), scan.meta.get("creator_account_id")
            yield SessionMeta(
                ref=SessionRef(agent=self.id, profile_id=profile.id, native_id=native_id(path)),
                title=clean_title(title) if title else None,
                cwd=Path(cwd) if isinstance(cwd, str) and cwd else None,
                created_at=created,
                updated_at=max(scan.updated or stamp, created),
                message_count=scan.messages,
                size_bytes=stat.st_size,
                models=scan.models,
                surfaces=[surface_of(scan.meta)],
                account_uuid=account if isinstance(account, str) and account else None,
                archived=archived,
                sources=[SessionSource(role="transcript", path=path)],
                # the name is kept outside the rollout, so a rename must count as a change of the session
                fingerprint=fingerprint([FileStamp(path=path, size=stat.st_size, mtime_ns=stat.st_mtime_ns)], name),
            )

    def plan_delete(self, *metas: SessionMeta) -> list[FileAction]:
        """The rollout, the thread's name in session_index.jsonl, its row in Codex's `state_5.sqlite` and its row in the
        desktop app's list, `sqlite/codex.db` (FR-SES-08).

        Other sessions' lines in the index are kept byte for byte. The database row is only removed when the table and
        the row are there; Codex rebuilds that index from the rollouts, which is why it is safe to touch.
        """
        actions = [  # both files when Codex left both: the session would come back from the other one
            FileAction(kind="delete", path=path, expected_hash=state_of(path))
            for rollout in map(_rollout_of, metas)
            for path in present_forms(rollout) or [rollout]
        ]
        root = next((p.root for p in self.detect() if metas and p.id == metas[0].ref.profile_id), None)
        if root is None:
            return actions
        threads = [meta.ref.native_id for meta in metas]
        index = root / "session_index.jsonl"
        if index.is_file():
            lines = index.read_bytes().splitlines(keepends=True)
            kept = [line for line in lines if _thread_named(line) not in threads]
            if len(kept) < len(lines):
                actions.append(
                    FileAction(
                        kind="replace", path=index, content=b"".join(kept), expected_hash=state_of(index), log=True
                    )
                )
        for database, row in ((root / "state_5.sqlite", THREAD_ROW), (root / "sqlite" / "codex.db", CATALOG_ROW)):
            if found := [thread for thread in threads if _has_row(database, row, thread)]:
                actions.append(
                    FileAction(kind="sqlite", path=database, sql=[(f"DELETE {row}", (thread,)) for thread in found])
                )
        return actions

    def plan_rename(self, meta: SessionMeta, title: str) -> list[FileAction]:
        """Append the new name to session_index.jsonl (the last line is the name) and set it in Codex's database too,
        when the thread's row has a `name` (FR-SES-15)."""
        root = next((p.root for p in self.detect() if p.id == meta.ref.profile_id), None)
        if root is None:
            raise KeyError(f"unknown profile {meta.ref.profile_id}")
        index = root / "session_index.jsonl"
        stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        record = {"id": meta.ref.native_id, "thread_name": title, "updated_at": stamp}
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
        if index.is_file():
            body = index.read_bytes()
            if body and not body.endswith(b"\n"):
                body += b"\n"
            actions = [
                FileAction(kind="replace", path=index, content=body + line, expected_hash=state_of(index), log=True)
            ]
        else:
            actions = [FileAction(kind="create", path=index, content=line, log=True)]
        database = root / "state_5.sqlite"
        if _thread_has_name(database, meta.ref.native_id):
            actions.append(
                FileAction(
                    kind="sqlite",
                    path=database,
                    sql=[("UPDATE threads SET name = ? WHERE id = ?", (title, meta.ref.native_id))],
                )
            )
        return actions

    def plan_edit(self, meta: SessionMeta, message: str, text: str, block: int) -> tuple[list[FileAction], str]:
        rollout = _rollout_of(meta)
        content, role = edit_text(rollout, message, text, block)
        return _write_rollout(rollout, content), role

    def plan_import(
        self,
        session: UIRSession,
        profile: Profile,
        cwd: str,
        new_id: str,
        title: str | None,
        closing_note: str | None = None,
    ) -> ImportDraft:
        """A new rollout for a session from a package or from another agent, under a new id of the kind Codex uses, and
        a line in `session_index.jsonl` so it has a name (FR-SHR-04, FR-SES-11)."""
        native = importer.uuid7()
        try:
            built = importer.rebuild(
                session, native, cwd=cwd, version=self.installed_version() or "0.177.4", closing_note=closing_note
            )
        except importer.CannotImport as error:
            raise ImportRefused(str(error)) from error
        path = importer.rollout_path(profile.root, native, datetime.now(UTC))
        actions = [FileAction(kind="create", path=path, content=built.content)]
        actions += _thread_row_actions(
            profile.root / "state_5.sqlite", native, importer.thread_row(built.content, path, title), update=False
        )
        if title:
            index = profile.root / "session_index.jsonl"
            stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            record = {"id": native, "thread_name": title, "updated_at": stamp}
            line = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
            if index.is_file():
                body = index.read_bytes()
                if body and not body.endswith(b"\n"):
                    body += b"\n"
                actions.append(
                    FileAction(kind="replace", path=index, content=body + line, expected_hash=state_of(index), log=True)
                )
            else:
                actions.append(FileAction(kind="create", path=index, content=line, log=True))
        return ImportDraft(
            native_id=native,
            actions=actions,
            notes=[
                *built.notes,
                "It is added to Codex's own list. If Codex is open, restart it to see it, or run "
                f"`codex resume {native}`; a window that already has the session open keeps its own copy.",
            ],
        )

    def plan_reimport(
        self,
        session: UIRSession,
        profile: Profile,
        existing: SessionMeta,
        cwd: str,
        closing_note: str | None = None,
    ) -> ImportDraft:
        """The rollout of a session made earlier from `session`, written again under the same id: Codex lists one
        session and not two, and the name in `session_index.jsonl` stays as it is (FR-SES-11)."""
        native = existing.ref.native_id
        path = _rollout_of(existing)
        if not path.is_file():
            raise ImportRefused("The Codex session made earlier has no rollout file left to update.")
        try:
            built = importer.rebuild(
                session, native, cwd=cwd, version=self.installed_version() or "0.177.4", closing_note=closing_note
            )
        except importer.CannotImport as error:
            raise ImportRefused(str(error)) from error
        return ImportDraft(
            native_id=native,
            actions=[
                *_write_rollout(path, built.content),
                *_thread_row_actions(
                    profile.root / "state_5.sqlite",
                    native,
                    importer.thread_row(built.content, plain_form(path), existing.title or session.title),
                    update=True,
                ),
            ],
            notes=[
                *built.notes,
                "If Codex is open, restart it to see the update, or run "
                f"`codex resume {native}`; a window that already has the session open keeps its own copy.",
            ],
        )

    def plan_fork(
        self,
        meta: SessionMeta,
        new_id: str,
        remove: set[str],
        trim: set[str],
        title: str | None,
        rewrite: PathRewrite | None = None,
    ) -> ForkDraft:
        """A new rollout next to the original, named for `new_id`, a row for it in Codex's database, which is what
        Codex lists sessions from, and a line in session_index.jsonl (FR-SES-09, FR-SES-10)."""
        root = next((p.root for p in self.detect() if p.id == meta.ref.profile_id), None)
        rollout = _rollout_of(meta)
        if root is None:
            raise KeyError(f"unknown profile {meta.ref.profile_id}")
        forked = fork_rollout(rollout, new_id, remove, trim)
        name = plain_form(rollout).name.replace(meta.ref.native_id, new_id)
        path = rollout.with_name(name)
        content = forked.content if rewrite is None else rewrite_lines(forked.content, rewrite)
        actions = [FileAction(kind="create", path=path, content=content)]
        now = int(datetime.now(UTC).timestamp() * 1000)
        row = importer.thread_row(content, path, title)
        row |= {
            "name": title,
            "archived": int(meta.archived),
            "updated_at": now // 1000,
            "updated_at_ms": now,
            "recency_at": now // 1000,
            "recency_at_ms": now,
        }
        actions += _thread_row_actions(root / "state_5.sqlite", new_id, row, update=False)
        if title:
            index = root / "session_index.jsonl"
            stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            line = json.dumps(
                {"id": new_id, "thread_name": title, "updated_at": stamp}, ensure_ascii=False, separators=(",", ":")
            )
            if index.is_file():
                body = index.read_bytes()
                body += b"" if not body or body.endswith(b"\n") else b"\n"
                actions.append(
                    FileAction(
                        kind="replace",
                        path=index,
                        content=body + line.encode() + b"\n",
                        expected_hash=state_of(index),
                        log=True,
                    )
                )
            else:
                actions.append(FileAction(kind="create", path=index, content=line.encode() + b"\n", log=True))
        return ForkDraft(
            native_id=new_id,
            actions=actions,
            removed_messages=forked.removed_messages,
            trimmed_outputs=forked.trimmed_outputs,
            tokens_before=forked.tokens_before,
            tokens_after=forked.tokens_after,
            words=forked.words,
            notes=[
                "It is added to Codex's own list. If Codex is open, restart it to see it, or run "
                f"`codex resume {new_id}`."
            ],
        )

    def _locate(self, ref: SessionRef) -> tuple[Profile, Path]:
        owner = next((p for p in self.detect() if p.id == ref.profile_id), None)
        if owner is None:
            raise KeyError(f"unknown profile {ref.profile_id}")
        for path, _ in rollouts(owner.root):
            if native_id(path) == ref.native_id:
                return owner, path
        raise FileNotFoundError(f"no rollout for session {ref.native_id}")

    def read_session(self, ref: SessionRef) -> UIRSession:
        profile, path = self._locate(ref)
        name = thread_names(profile.root).get(ref.native_id)
        return read_rollout(path, ref.key, clean_title(name) if name else None)

    def read_listed(self, profile: Profile, meta: SessionMeta) -> UIRSession:
        path = meta.sources[0].path
        if not path.is_file():  # archived, or compressed, since it was listed
            return self.read_session(meta.ref)
        return read_rollout(path, meta.key, meta.title)

    def resume_command(self, ref: SessionRef) -> str:
        profile, _ = self._locate(ref)
        base = f"codex resume {ref.native_id}"
        if profile.root != self.home / ".codex":
            return f"CODEX_HOME={shlex.quote(str(profile.root))} {base}"
        return base

    def start_command(
        self, profile: Profile, folder: str, *, session: str | None = None, prompt: str | None = None
    ) -> str | None:
        env = {} if profile.root == self.home / ".codex" else {"CODEX_HOME": profile.root}
        return command_line(folder, ["codex", *(("resume", session) if session else ()), prompt], env)

    def list_skills(self, profile: Profile) -> list[Skill]:
        return extensions.list_skills(profile, self.id)

    def read_mcp(self, profile: Profile) -> list[McpEntry]:
        return extensions.read_mcp(profile, self.id, self.mcp_key)

    mcp_transports = extensions.TRANSPORTS
    skill_fields = extensions.SKILL_FIELDS

    def skills_dir(self, profile: Profile, scope: str, project: Path | None) -> Path | None:
        return extensions.skills_dir(profile, scope, project)

    def plan_mcp(self, profile: Profile, changes: list[McpChange]) -> list[FileAction]:
        """The file changes that set or delete servers in this profile's config (FR-MCP-04 to 08)."""
        return extensions.plan_mcp(profile, changes)

    def config_sources(self, profile: Profile) -> list[Path]:
        return extensions.config_sources(profile)
