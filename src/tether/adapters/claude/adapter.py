"""The Claude adapter: Claude Code and Claude Desktop sessions, accounts, skills and MCP servers."""

import os
from collections.abc import Iterator, Mapping
from pathlib import Path

from tether.adapters.claude.profiles import AGENT, find_profiles
from tether.adapters.claude.sessions import live_session_ids, meta_for, recently_written, transcripts
from tether.adapters.versions import run_version_command
from tether.domain.identity import AccountInfo, Profile
from tether.domain.session import SessionMeta


class Adapter:
    id = AGENT
    tested_versions = ["2.1.339"]  # noqa: RUF012 - the protocol declares a plain list attribute
    capabilities = {"sessions.read", "skills.read", "mcp.read", "accounts"}  # noqa: RUF012

    def __init__(
        self,
        home: Path | None = None,
        env: Mapping[str, str] | None = None,
        extra_profiles: list[tuple[Path, str | None]] | None = None,
        platform: str | None = None,
    ) -> None:
        self.home = home or Path.home()
        self.env = os.environ if env is None else env
        self.extra_profiles = extra_profiles or []
        self.platform = platform

    def detect(self) -> list[Profile]:
        return find_profiles(self.home, self.env, self.extra_profiles, self.platform)

    def account(self, profile: Profile) -> AccountInfo | None:
        return profile.account

    def installed_version(self) -> str | None:
        return run_version_command(("claude", "--version"))

    def is_live(self, profile: Profile) -> bool:
        if profile.kind != "config-dir":
            return False  # Desktop accounts share the transcript store of the config folder
        return bool(live_session_ids(profile.root)) or recently_written(profile.root)

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        """Sessions of a config folder, from its transcripts. Desktop account folders list their pointers (4.2.4)."""
        if profile.kind != "config-dir":
            return
        live = live_session_ids(profile.root)
        for path in transcripts(profile.root):
            meta = meta_for(path, profile.id, self.id, live=path.stem in live)
            if meta is not None:
                yield meta
