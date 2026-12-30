"""The Cursor adapter: the chats of the desktop app. It only reads for now (ADR-18)."""

import json
import os
import sqlite3
from collections.abc import Collection, Iterator, Mapping
from pathlib import Path
from typing import Any

from tether.adapters.cursor import database, extensions
from tether.adapters.cursor.profiles import AGENT, find_profiles
from tether.adapters.cursor.sessions import UNKNOWN_TIME, SessionList, conversation, folder_of
from tether.adapters.sdk import cursor_extensions
from tether.adapters.sdk.cursor_blobs import when
from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.mcp_write import McpChange
from tether.adapters.sdk.text import any_written_recently, clean_title
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.operations import FileAction, LiveStatus
from tether.domain.session import SessionMeta
from tether.domain.uir import UIRSession, UIRSource

PRODUCT_FILES = (
    Path("/usr/share/cursor/resources/app/product.json"),
    Path("/Applications/Cursor.app/Contents/Resources/app/product.json"),
)


class Adapter:
    id = AGENT
    tested_versions = ["3.35.11"]  # noqa: RUF012 - the protocol declares a plain list attribute
    capabilities = {  # noqa: RUF012
        "sessions.read", "skills.read", "mcp.read", "accounts", "skills.write", "mcp.write",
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
        """From the app's `product.json`, where the app can be seen."""
        for path in PRODUCT_FILES:
            try:
                version = json.loads(check_readable(path).read_text(encoding="utf-8")).get("version")
            except (OSError, ValueError, AttributeError):
                continue
            if version:
                return str(version)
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
        """Whether the database was written to a moment ago."""
        changed = [p for p in self.watched_files(profile) if p.is_file() and p not in ignore]
        reasons = []
        if (sessions is None or sessions) and any_written_recently(changed, window=window):
            reasons.append(f"Cursor's database changed in the last {window:g} seconds")
        return LiveStatus(live=bool(reasons), reasons=reasons, process_check=not in_container)

    def watched_files(self, profile: Profile) -> list[Path]:
        """The database and its write-ahead log. The folder also holds caches and logs."""
        path = database.file_of(profile.root)
        return [path, path.with_name(f"{path.name}-wal")]

    def _profile(self, ref: SessionRef) -> Profile:
        profile = next((p for p in self.detect() if p.id == ref.profile_id), None)
        if profile is None:
            raise KeyError(f"unknown profile {ref.profile_id}")
        return profile

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        yield from self._lists.setdefault(profile.root, SessionList(profile.root, self.home)).sessions(profile)

    def read_session(self, ref: SessionRef) -> UIRSession:
        root = self._profile(ref).root
        path = database.file_of(root)

        def look(db: sqlite3.Connection) -> UIRSession | None:
            found = next(((r, h) for r, h in database.headers(db) if r["composerId"] == ref.native_id), None)
            if found is None:
                return None
            row, header = found
            data = database.composer(db, ref.native_id)
            read, _size = conversation(db, ref.native_id, data, self.home)
            return self._session(ref, path, row, header, read.messages, read.others)

        session = database.read(path, look)
        if session is None:
            raise FileNotFoundError(f"no chat {ref.native_id} in Cursor's database")
        return session

    def _session(
        self,
        ref: SessionRef,
        path: Path,
        row: sqlite3.Row,
        header: dict[str, Any],
        messages: list[Any],
        others: list[Any],
    ) -> UIRSession:
        created = when(row["createdAt"]) or UNKNOWN_TIME
        name = header.get("name")
        return UIRSession(
            id=ref.key,
            source=UIRSource(
                agent=self.id, agent_version=self.installed_version(), native_id=ref.native_id, paths=[path]
            ),
            title=clean_title(name) if isinstance(name, str) and name else None,
            cwd=folder_of(path.parents[2], row["workspaceId"], header),
            created_at=created,
            updated_at=max(when(row["lastUpdatedAt"]) or created, created),
            messages=messages,
            passthrough=others,
        )

    def resume_command(self, ref: SessionRef) -> str:
        """None: a chat is opened in the app, and no command opens one."""
        self._profile(ref)
        return ""

    def start_command(
        self, profile: Profile, folder: str, *, session: str | None = None, prompt: str | None = None
    ) -> str | None:
        return None

    read_only_why = (
        "Tether.ai reads Cursor's chats and does not change them: writing into the app's database has not been tested. "
        "Use Send to another agent to go on elsewhere."
    )
    mcp_transports = cursor_extensions.TRANSPORTS
    skill_fields = cursor_extensions.SKILL_FIELDS

    def skills_dir(self, profile: Profile, scope: str, project: Path | None) -> Path | None:
        return cursor_extensions.skills_dir(self.home, scope, project)

    def plan_mcp(self, profile: Profile, changes: list[McpChange]) -> list[FileAction]:
        """The file changes that set or delete servers in Cursor's `mcp.json` (FR-MCP-04 to 08)."""
        return cursor_extensions.plan_mcp(self.home, changes)

    def list_skills(self, profile: Profile) -> list[Skill]:
        return extensions.list_skills(profile, self.home, self.id)

    def read_mcp(self, profile: Profile) -> list[McpEntry]:
        return extensions.read_mcp(profile, self.home, self.id, self.mcp_key)

    def config_sources(self, profile: Profile) -> list[Path]:
        return extensions.config_sources(self.home)
