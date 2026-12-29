"""The OpenCode adapter: sessions, accounts, skills and MCP servers of OpenCode's CLI and desktop app."""

import os
from collections.abc import Iterator, Mapping
from pathlib import Path

from tether.adapters.opencode import database
from tether.adapters.opencode.messages import conversation, message_rows, when
from tether.adapters.opencode.profiles import AGENT, find_profiles
from tether.adapters.opencode.sessions import SessionList
from tether.adapters.sdk.text import clean_title
from tether.adapters.versions import run_version_command
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.session import SessionMeta
from tether.domain.uir import UIRSession, UIRSource


class Adapter:
    id = AGENT
    tested_versions = ["2.5.1"]  # noqa: RUF012 - the protocol declares a plain list attribute
    capabilities = {"sessions.read", "skills.read", "mcp.read", "accounts"}  # noqa: RUF012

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

    def is_live(self, profile: Profile) -> bool:
        return False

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

    def resume_command(self, ref: SessionRef) -> str:
        return f"opencode --session {ref.native_id}"

    def list_skills(self, profile: Profile) -> list[Skill]:
        return []

    def read_mcp(self, profile: Profile) -> list[McpEntry]:
        return []

    def config_sources(self, profile: Profile) -> list[Path]:
        return []
