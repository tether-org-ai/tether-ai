"""The Claude adapter: Claude Code and Claude Desktop sessions, accounts, skills and MCP servers."""

import os
from collections.abc import Mapping
from pathlib import Path

from tether.adapters.claude.profiles import AGENT, find_profiles
from tether.domain.identity import AccountInfo, Profile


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
