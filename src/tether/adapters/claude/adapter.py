"""The Claude adapter: Claude Code and Claude Desktop sessions, accounts, skills and MCP servers."""

import os
import shlex
from collections.abc import Iterator, Mapping
from pathlib import Path

from tether.adapters.claude.profiles import AGENT, find_profiles
from tether.adapters.claude.reader import read_transcript
from tether.adapters.claude.sessions import live_session_ids, meta_for, recently_written, transcripts
from tether.adapters.versions import run_version_command
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.session import SessionMeta
from tether.domain.uir import UIRSession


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

    def resume_command(self, ref: SessionRef) -> str:
        profile, _ = self._locate(ref)
        base = f"claude --resume {ref.native_id}"
        if profile.kind == "config-dir" and profile.root != self.home / ".claude":
            return f"CLAUDE_CONFIG_DIR={shlex.quote(str(profile.root))} {base}"
        return base
