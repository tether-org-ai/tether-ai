"""The Claude adapter: Claude Code and Claude Desktop sessions, accounts, skills and MCP servers."""

import json
import os
import shlex
import uuid
from collections.abc import Collection, Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tether.adapters.claude import accounts, extensions, history, importer
from tether.adapters.claude.accounts import CopyDraft
from tether.adapters.claude.desktop import Pointer, earlier_parts, read_pointers
from tether.adapters.claude.fork import edit_text, fork_transcript
from tether.adapters.claude.profiles import AGENT, data_dir_of, find_profiles, linked_history
from tether.adapters.claude.reader import read_transcript
from tether.adapters.claude.sessions import (
    claimed_pids,
    claimed_sessions,
    meta_for,
    recently_written,
    transcripts,
)
from tether.adapters.sdk.forking import ForkDraft, ImportDraft, ImportRefused, rewrite_lines
from tether.adapters.sdk.history import HistoryDraft
from tether.adapters.sdk.live import pid_alive
from tether.adapters.sdk.mcp_write import McpChange
from tether.adapters.sdk.shell import command_line
from tether.adapters.sdk.surgical import SurgeryError, json_set
from tether.adapters.versions import run_version_command
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.operations import FileAction, LiveStatus
from tether.domain.paths import PathRewrite
from tether.domain.session import SessionMeta
from tether.domain.uir import UIRSession
from tether.infra.fingerprint import state_of


def _latest(pointer: Pointer) -> float:
    when = pointer.last_activity or pointer.created
    return when.timestamp() if when else 0.0


class Adapter:
    id = AGENT
    tested_versions = ["2.1.339", "2.1.354", "2.1.358"]  # noqa: RUF012 - the protocol declares a plain list attribute
    capabilities = {  # noqa: RUF012
        "sessions.read", "skills.read", "mcp.read", "accounts", "sessions.write", "skills.write", "mcp.write",
    }  # fmt: skip

    def __init__(
        self,
        home: Path | None = None,
        env: Mapping[str, str] | None = None,
        extra_profiles: list[Path] | None = None,
        platform: str | None = None,
        mcp_key: bytes = b"",
    ) -> None:
        self.home = home or Path.home()
        self.env = os.environ if env is None else env
        self.extra_profiles = extra_profiles or []
        self.platform = platform
        self.mcp_key = mcp_key
        """Key for MCP spec hashes. The MCP service recomputes them with the install key (SDD 10.2)."""

    def detect(self) -> list[Profile]:
        return find_profiles(self.home, self.env, self.extra_profiles, self.platform)

    def account(self, profile: Profile) -> AccountInfo | None:
        return profile.account

    def installed_version(self) -> str | None:
        return run_version_command(("claude", "--version"))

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
        if profile.kind != "config-dir":
            # Desktop accounts share the transcript store of the config folder. The Desktop app leaves no lock file,
            # so a container cannot see its process (ADR-16). Nothing there is a reason to stop, since a stale answer
            # would be wrong either way: the change goes ahead and says what to do if Desktop is open.
            if not in_container:
                return LiveStatus(live=False)
            if sessions is not None:
                note = (
                    "Claude Desktop cannot be checked from a container. If it is open, restart it to see this change."
                )
            else:
                note = (
                    "Claude Desktop cannot be checked from a container. If it is open, close it first and open it "
                    "again after: it may write its own settings over this change when it closes."
                )
            return LiveStatus(live=False, warnings=[note], process_check=False)
        if sessions is not None:
            return self._session_status(profile, set(sessions), in_container, window, ignore)
        reasons = [
            f"Claude Code is running (pid {pid})" if not in_container else f"a session file names pid {pid}"
            for pid in claimed_pids(profile.root)
            if in_container or pid_alive(pid)
        ]
        if recently_written(profile.root, window=window, ignore=ignore):
            reasons.append(f"a transcript changed in the last {window:g} seconds")
        return LiveStatus(live=bool(reasons), reasons=reasons, process_check=not in_container)

    def _session_status(
        self, profile: Profile, sessions: set[str], in_container: bool, window: float, ignore: Collection[Path]
    ) -> LiveStatus:
        """A change to these sessions is stopped only by a transcript of theirs that changed a moment ago, the one sign
        of use that is also true in a container. A Claude Code that names one of them in `sessions/<pid>.json` is a
        warning, since the file may be stale and the session idle. No sessions: the change only makes new ones."""
        reasons: list[str] = []
        if sessions and recently_written(profile.root, window=window, ignore=ignore, only=sessions):
            reasons.append(f"the transcript changed in the last {window:g} seconds")
        warnings: list[str] = []
        if any(
            session in sessions and (in_container or pid_alive(pid))
            for session, pid in claimed_sessions(profile.root).items()
        ):
            warnings.append("Claude Code may have this session open. If you are unsure, close it before you go on.")
        return LiveStatus(live=bool(reasons), reasons=reasons, warnings=warnings, process_check=not in_container)

    def _pointers(self, profiles: list[Profile] | None = None) -> list[Pointer]:
        found: list[Pointer] = []
        for profile in profiles if profiles is not None else self.detect():
            if profile.kind == "desktop-account":
                found.extend(read_pointers(profile.root, profile.id))
        return found

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        """A config folder lists its transcripts; a Desktop account lists the sessions its pointers name.

        Both read the same transcript store (ADR-10), so a session started in Desktop shows up in each, and a
        config folder's entry says which Desktop accounts list it. A Desktop session that went on in a new transcript
        is one session, as it is in Desktop: the transcripts it left are files of it, not entries of their own.
        """
        profiles = self.detect()
        pointers = self._pointers(profiles)
        shared_by = history.sharing(profile, profiles)
        if shared_by and shared_by[0] != profile.id:
            return  # a shared session is listed once, by the first profile that shares it
        if profile.kind == "config-dir":
            paths = list(transcripts(profile.root))
        else:
            stores = [p.root for p in profiles if p.kind == "config-dir"]
            paths = [path for root in reversed(stores) for path in transcripts(root)]
        files = {path.stem: path for path in paths}
        left = earlier_parts(pointers, files)
        parts: dict[str, list[Path]] = {}
        for prior, sessions in sorted(left.items()):
            if len(sessions) == 1:  # one that several sessions came from stays when one of them is deleted
                parts.setdefault(next(iter(sessions)), []).append(files[prior])
        if profile.kind == "config-dir":
            by_transcript: dict[str, list[Pointer]] = {}
            for pointer in pointers:
                by_transcript.setdefault(pointer.current(files) or "", []).append(pointer)
            shown: set[str] = set()
            for path in sorted(paths, key=lambda p: p.stem in left):  # the active ones first
                if left.get(path.stem, set()) & shown:
                    continue
                meta = meta_for(
                    path,
                    profile.id,
                    self.id,
                    pointers=by_transcript.get(path.stem, ()),
                    earlier=parts.get(path.stem, ()),
                    history_profiles=shared_by,
                )
                if meta is not None:
                    shown.add(path.stem)
                    yield meta
            return
        account_uuid = profile.account.account_uuid if profile.account else None
        for pointer in pointers:
            transcript = files.get(pointer.current(files) or "")
            if pointer.profile_id != profile.id or transcript is None:
                continue  # another account's, or its transcript is gone: nothing to show, read or transfer
            meta = meta_for(
                transcript,
                profile.id,
                self.id,
                pointers=[pointer],
                earlier=parts.get(transcript.stem, ()),
                account_uuid=account_uuid,
            )
            if meta is not None:
                yield meta

    def _locate(self, ref: SessionRef) -> tuple[Profile, Path]:
        """The profile and transcript for a reference. A Desktop account's sessions live in a config folder's store."""
        profiles = self.detect()
        owner = next((p for p in profiles if p.id == ref.profile_id), None)
        if owner is None:
            raise KeyError(f"unknown profile {ref.profile_id}")
        stores = [owner] if owner.kind == "config-dir" else [p for p in profiles if p.kind == "config-dir"]
        for store in stores:
            for path in transcripts(store.root):
                if path.stem == ref.native_id:
                    return owner, path
        raise FileNotFoundError(f"no transcript for session {ref.native_id}")

    def read_session(self, ref: SessionRef) -> UIRSession:
        profile, path = self._locate(ref)
        return read_transcript(path, ref.key, ref.native_id, profile.account)

    def read_listed(self, profile: Profile, meta: SessionMeta) -> UIRSession:
        path = next(source.path for source in meta.sources if source.role == "transcript")
        if not path.is_file():
            return self.read_session(meta.ref)
        return read_transcript(path, meta.key, meta.ref.native_id, profile.account)

    def plan_delete(self, *metas: SessionMeta) -> list[FileAction]:
        """The transcript, the earlier ones of the same Desktop session, the sub-agent folder beside each, and the
        Desktop pointers (FR-SES-08)."""
        paths: dict[Path, None] = {}
        for meta in metas:
            paths.update(dict.fromkeys(source.path for source in meta.sources))
            for source in meta.sources:
                if source.role in ("transcript", "earlier") and (sidecar := source.path.with_suffix("")).is_dir():
                    paths[sidecar] = None
        return [FileAction(kind="delete", path=path, expected_hash=state_of(path)) for path in paths]

    def plan_rename(self, meta: SessionMeta, title: str) -> list[FileAction]:
        """Append a `custom-title` record to the transcript, as Claude Code does; the latest is the title (FR-SES-15).

        Every original byte stays. Claude Desktop lists a session by the title in its pointer file, so each pointer gets
        the new `title` too, changing nothing else in the file.
        """
        transcript = next(s.path for s in meta.sources if s.role == "transcript")
        body = transcript.read_bytes()
        if body and not body.endswith(b"\n"):
            body += b"\n"
        record = {"type": "custom-title", "customTitle": title, "sessionId": meta.ref.native_id}
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
        actions = [FileAction(kind="replace", path=transcript, content=body + line, expected_hash=state_of(transcript))]
        for source in meta.sources:
            if source.role != "pointer":
                continue
            text = source.path.read_text(encoding="utf-8")
            try:
                changed = json_set(text, ["title"], title)
            except SurgeryError:
                continue  # a pointer this version cannot edit in place keeps its name; the transcript has the new one
            if changed != text:
                actions.append(
                    FileAction(
                        kind="replace",
                        path=source.path,
                        content=changed.encode(),
                        expected_hash=state_of(source.path),
                    )
                )
        return actions

    def plan_edit(self, meta: SessionMeta, message: str, text: str, block: int) -> tuple[list[FileAction], str]:
        transcript = next(s.path for s in meta.sources if s.role == "transcript")
        content, role = edit_text(transcript, message, text, block)
        return [FileAction(kind="replace", path=transcript, content=content, expected_hash=state_of(transcript))], role

    def plan_fork(
        self,
        meta: SessionMeta,
        new_id: str,
        remove: set[str],
        trim: set[str],
        title: str | None,
        rewrite: PathRewrite | None = None,
    ) -> ForkDraft:
        """A new transcript next to the original, under `new_id` (FR-SES-09, FR-SES-10). Side folders (sub-agent notes,
        saved tool outputs) are not copied. Every Desktop account that lists the original gets a pointer for the fork,
        so Claude Desktop lists it too. Claude Code keeps a transcript under the name of its folder, so a fork into
        another one goes there."""
        transcript = next(s.path for s in meta.sources if s.role == "transcript")
        forked = fork_transcript(transcript, new_id, remove, trim, title)
        content, path = forked.content, transcript.with_name(f"{new_id}.jsonl")
        if rewrite is not None:
            content = rewrite_lines(content, rewrite)
            path = importer.transcript_path(transcript.parents[2], rewrite.new, new_id)
        listed = self._fork_pointers(meta, new_id, title or meta.title or "", rewrite.new if rewrite else None)
        notes = ["Sub-agent notes and saved tool outputs of the original are not copied."]
        if listed:
            notes.append("If Claude Desktop is open, restart it to see the fork.")
        return ForkDraft(
            native_id=new_id,
            actions=[
                FileAction(kind="create", path=path, content=content),
                *listed,
            ],
            removed_messages=forked.removed_messages,
            trimmed_outputs=forked.trimmed_outputs,
            tokens_before=forked.tokens_before,
            tokens_after=forked.tokens_after,
            words=forked.words,
            notes=notes,
        )

    def _fork_pointers(self, meta: SessionMeta, new_id: str, title: str, folder: str | None) -> list[FileAction]:
        """A pointer for a fork in each Desktop account that lists the original. It opens in `folder`, or in the
        original's when that is None, with its model and effort."""
        actions: list[FileAction] = []
        for account, path in {s.path.parent: s.path for s in meta.sources if s.role == "pointer"}.items():
            try:
                original = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue  # Desktop cannot list the original by it either
            if not isinstance(original, dict):
                continue
            cwd = folder or original.get("cwd")
            local_id = f"local_{uuid.uuid4()}"
            pointer = accounts.new_pointer(
                original,
                local_id=local_id,
                cli_id=new_id,
                cwd=cwd if isinstance(cwd, str) and cwd else str(meta.cwd or self.home),
                title=title,
                now=datetime.now(UTC),
            )
            actions.append(FileAction(kind="create", path=account / f"{local_id}.json", content=pointer))
        return actions

    def plan_import(
        self,
        session: UIRSession,
        profile: Profile,
        cwd: str,
        new_id: str,
        title: str | None,
        closing_note: str | None = None,
    ) -> ImportDraft:
        """A new transcript for a session from a package or another agent, under `new_id` in the project folder of `cwd`
        (FR-SHR-04, FR-SES-11). Claude Code lists it for that folder. In a Claude Code folder Claude Desktop gets no
        pointer, as with a fork; sent to a Desktop account it gets one, in that account's folder, so the account lists
        it."""
        try:
            built = importer.rebuild(
                session,
                new_id,
                title,
                cwd=cwd,
                version=self.installed_version() or "2.1.339",
                closing_note=closing_note,
            )
        except importer.CannotImport as error:
            raise ImportRefused(str(error)) from error
        notes = [*built.notes, "Sub-agent notes and saved tool outputs of the original are not part of a package."]
        if profile.kind != "desktop-account":
            path = importer.transcript_path(profile.root, cwd, new_id)
            return ImportDraft(
                native_id=new_id, actions=[FileAction(kind="create", path=path, content=built.content)], notes=notes
            )
        # Desktop keeps the transcript where Claude Code does and lists it by a pointer in the account's folder.
        path = importer.transcript_path(self.home / ".claude", cwd, new_id)
        local_id = f"local_{uuid.uuid4()}"
        pointer = accounts.new_pointer(
            self._pointer_template(profile),
            local_id=local_id,
            cli_id=new_id,
            cwd=cwd,
            title=title or "",
            now=datetime.now(UTC),
        )
        return ImportDraft(
            native_id=new_id,
            actions=[
                FileAction(kind="create", path=path, content=built.content),
                FileAction(kind="create", path=profile.root / f"{local_id}.json", content=pointer),
            ],
            notes=notes,
        )

    def _pointer_template(self, account: Profile) -> dict[str, Any] | None:
        """A pointer the account already has (the latest), else one of another Desktop account: what a new pointer
        takes its settings from."""
        accounts_first = sorted(
            (p for p in self.detect() if p.kind == "desktop-account"), key=lambda p: p.id != account.id
        )
        for candidate in accounts_first:
            pointers = sorted(read_pointers(candidate.root, candidate.id), key=_latest, reverse=True)
            for pointer in pointers:
                try:
                    data = json.loads(pointer.path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if isinstance(data, dict):
                    return data
        return None

    def _pointer_in(self, meta: SessionMeta, account: Profile) -> Path:
        """The pointer file of this session in a Desktop account's folder."""
        for source in meta.sources:
            if source.role == "pointer" and source.path.parent == account.root:
                return source.path
        raise FileNotFoundError(f"{account.id} does not list this session")

    def plan_account_move(self, meta: SessionMeta, source: Profile, target: Profile) -> list[FileAction]:
        """Take the session's pointer from one Desktop account to another. The transcript is not changed (FR-ACC-04)."""
        return accounts.move_actions(self._pointer_in(meta, source), target.root)

    def plan_account_copy(self, meta: SessionMeta, source: Profile, target: Profile) -> CopyDraft:
        """A second, independent copy of the session in another Desktop account (FR-ACC-07)."""
        pointer = self._pointer_in(meta, source)
        names = read_pointers(source.root, source.id)
        named = next(p for p in names if p.path == pointer)
        stores = [p for p in self.detect() if p.kind == "config-dir"]
        wanted = set(named.transcript_ids)
        found: dict[str, Path] = {}
        for store in stores:
            for path in transcripts(store.root):
                if path.stem in wanted and path.stem not in found:
                    found[path.stem] = path
        missing = wanted - set(found)
        if named.cli_session_id in missing:
            raise FileNotFoundError("the session's transcript is not on disk")
        draft = accounts.copy_actions(pointer, target.root, found)
        if missing:
            draft.notes.append(
                f"{len(missing)} earlier transcript(s) of this session are gone, so they were not copied."
            )
        return draft

    def resume_command(self, ref: SessionRef) -> str:
        profile, _ = self._locate(ref)
        base = f"claude --resume {ref.native_id}"
        if profile.kind == "config-dir" and profile.root != self.home / ".claude":
            return f"CLAUDE_CONFIG_DIR={shlex.quote(str(profile.root))} {base}"
        return base

    def start_command(
        self, profile: Profile, folder: str, *, session: str | None = None, prompt: str | None = None
    ) -> str | None:
        if profile.kind == "desktop-account":
            return None
        env = {} if profile.root == self.home / ".claude" else {"CLAUDE_CONFIG_DIR": profile.root}
        return command_line(folder, ["claude", *(("--resume", session) if session else ()), prompt], env)

    def list_skills(self, profile: Profile) -> list[Skill]:
        return extensions.list_skills(profile, self.home, self.id)

    def read_mcp(self, profile: Profile) -> list[McpEntry]:
        data_dir = data_dir_of(profile, self.home, self.platform)
        return extensions.read_mcp(profile, self.home, data_dir, self.id, self.mcp_key)

    mcp_transports = extensions.TRANSPORTS
    skill_fields = extensions.SKILL_FIELDS

    def skills_dir(self, profile: Profile, scope: str, project: Path | None) -> Path | None:
        return extensions.skills_dir(profile, scope, project)

    def plan_mcp(self, profile: Profile, changes: list[McpChange]) -> list[FileAction]:
        """The file changes that set or delete servers in this profile's config (FR-MCP-04 to 08)."""
        return extensions.plan_mcp(profile, self.home, data_dir_of(profile, self.home, self.platform), changes)

    def plan_share_history(self, profiles: list[Profile], shared: str | None) -> HistoryDraft:
        return history.draft(profiles, history.shared_folder(self.home, shared), self.detect())

    def linked_folders(self, profile: Profile) -> list[Path]:
        shared = linked_history(profile.root) if profile.kind == "config-dir" else None
        return [] if shared is None else [shared]

    def config_sources(self, profile: Profile) -> list[Path]:
        return extensions.config_sources(profile, self.home, data_dir_of(profile, self.home, self.platform))
