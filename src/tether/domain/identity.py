"""Agents, surfaces, accounts, profiles and session identity (SDD 4.1 and 4.2)."""

import hashlib
from pathlib import Path
from typing import Literal

from tether.domain.base import Model

KnownAgent = Literal[
    "claude",
    "codex",
    "opencode",
    "cursor",
    "cursor-cli",
    "antigravity",
    "antigravity-cli",
    "copilot-cli",
    "copilot",
    "gemini-cli",
]
AgentId = KnownAgent | str
"""An agent's id. The nine built-in agents are listed; plug-in adapters may add their own."""

KnownSurface = Literal["desktop", "cli", "vscode", "unknown"]
Surface = KnownSurface | str
"""Where a session ran inside one agent, shown as a label on the session (FR-SES-18)."""

AGENT_NAMES: dict[str, str] = {
    "claude": "Claude",
    "codex": "Codex",
    "opencode": "OpenCode",
    "cursor": "Cursor",
    "cursor-cli": "Cursor CLI",
    "antigravity": "Antigravity",
    "antigravity-cli": "Antigravity CLI",
    "copilot-cli": "Copilot CLI",
    "copilot": "Copilot",
    "gemini-cli": "Gemini CLI",
}


class AccountInfo(Model):
    """Who owns a profile. Only these fields are ever copied from an agent's account or login files: a token, a key or
    any other secret in them is read past and never kept, shown or logged."""

    account_uuid: str | None = None
    org_uuid: str | None = None
    email: str | None = None
    display_name: str | None = None
    org_name: str | None = None
    """The name of the organization the profile signs in to, where the agent records it."""


class Profile(Model):
    """One agent identity on disk: a config folder (~/.claude-work) or a desktop account folder."""

    id: str
    agent: AgentId
    kind: Literal["config-dir", "desktop-account"]
    root: Path
    label: str | None = None  # user-given (FR-ACC-02)
    account: AccountInfo | None = None


def session_key(agent: str, profile_id: str, native_id: str) -> str:
    """Stable session key: the first 16 hex characters of sha256("agent:profile_id:native_id")."""
    return hashlib.sha256(f"{agent}:{profile_id}:{native_id}".encode()).hexdigest()[:16]


class SessionRef(Model):
    """Points at one session of one profile."""

    agent: AgentId
    profile_id: str
    native_id: str

    @property
    def key(self) -> str:
        return session_key(self.agent, self.profile_id, self.native_id)
