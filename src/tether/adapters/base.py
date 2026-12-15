"""The adapter contract (SRS 9.2, SDD 5.1), read side.

Adapters read native files into domain models. They never write: from v0.2 they also return write plans
for the safe-write engine, which is the only code that changes an agent's files.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Literal, Protocol, runtime_checkable

from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.session import SessionMeta
from tether.domain.uir import UIRSession

Capability = Literal[
    "sessions.read",
    "sessions.write",
    "sessions.import-native",
    "skills.read",
    "skills.write",
    "mcp.read",
    "mcp.write",
    "accounts",
]
Scope = Literal["user", "project", "local"]

WRITE_CAPABILITIES: frozenset[str] = frozenset(
    {"sessions.write", "sessions.import-native", "skills.write", "mcp.write"}
)


@runtime_checkable
class AgentAdapter(Protocol):
    """What every adapter provides. Methods for a capability the adapter lacks may raise NotImplementedError."""

    id: str
    """The agent id this adapter serves (domain.identity.AgentId), e.g. "claude"."""
    tested_versions: list[str]
    """Agent versions this adapter was tested on (NFR-COMP-01). Newer ones become read-only."""
    capabilities: set[str]

    def detect(self) -> list[Profile]:
        """Find the profiles of this agent on this machine (folders and desktop accounts)."""
        ...

    def installed_version(self) -> str | None:
        """The agent's version, from `--version` or a version file, or None when it can't be told."""
        ...

    def is_live(self, profile: Profile) -> bool:
        """Whether the agent is running on this profile (FR-SAFE-03)."""
        ...

    def account(self, profile: Profile) -> AccountInfo | None:
        """Who owns the profile, from non-secret metadata only."""
        ...

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        """Sessions without parsing whole transcripts: first and last records, counts, file stamps."""
        ...

    def read_session(self, ref: SessionRef) -> UIRSession:
        """One session as UIR, keeping every native record it can't map."""
        ...

    def resume_command(self, ref: SessionRef) -> str:
        """A copyable shell command that resumes the session in its agent (FR-SES-06)."""
        ...

    def list_skills(self, profile: Profile) -> list[Skill]: ...

    def read_mcp(self, profile: Profile) -> list[McpEntry]:
        """Every MCP server the profile's config files define, secrets as SecretStr."""
        ...

    def config_sources(self, profile: Profile) -> list[Path]:
        """Config files this profile reads for skills and MCP servers. Agents that share a file share a column."""
        ...
