"""A small in-memory adapter, used to test the framework and the contract kit."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.session import SessionMeta, SessionSource
from tether.domain.uir import TextBlock, UIRMessage, UIRSession, UIRSource

NOW = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)


class FakeAdapter:
    id = "fake"

    def __init__(self, root: Path, version: str | None = "1.1.0") -> None:
        self.root = root
        self.version = version
        self.tested_versions = ["1.0.0", "1.1.0"]
        self.capabilities = {"sessions.read", "skills.read", "mcp.read", "accounts", "sessions.write"}

    def detect(self) -> list[Profile]:
        return [Profile(id="fake:main", agent=self.id, kind="config-dir", root=self.root)]

    def installed_version(self) -> str | None:
        return self.version

    def is_live(self, profile: Profile) -> bool:
        return False

    def account(self, profile: Profile) -> AccountInfo | None:
        return AccountInfo(email="user1@example.com")

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        ref = SessionRef(agent=self.id, profile_id=profile.id, native_id="s1")
        yield SessionMeta(
            ref=ref,
            title="Hello",
            created_at=NOW,
            updated_at=NOW,
            message_count=1,
            size_bytes=10,
            surfaces=["cli"],
            sources=[SessionSource(role="transcript", path=self.root / "s1.jsonl")],
            fingerprint="f",
        )

    def read_session(self, ref: SessionRef) -> UIRSession:
        return UIRSession(
            id=ref.key,
            source=UIRSource(agent=self.id, native_id=ref.native_id),
            created_at=NOW,
            updated_at=NOW,
            messages=[UIRMessage(id="m1", role="user", blocks=[TextBlock(text="hi")])],
        )

    def resume_command(self, ref: SessionRef) -> str:
        return f"fake resume {ref.native_id}"

    def list_skills(self, profile: Profile) -> list[Skill]:
        return []

    def read_mcp(self, profile: Profile) -> list[McpEntry]:
        return []

    def config_sources(self, profile: Profile) -> list[Path]:
        return [self.root / "config.json"]
