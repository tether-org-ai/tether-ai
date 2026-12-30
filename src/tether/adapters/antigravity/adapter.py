"""The Antigravity adapter: the conversations of the desktop app, in `~/.gemini/antigravity`."""

from dataclasses import dataclass

from tether.adapters.sdk.antigravity import AntigravityAdapter
from tether.domain.identity import AgentId, Surface


@dataclass
class Adapter(AntigravityAdapter):
    id: AgentId = "antigravity"
    folder: str = "antigravity"
    surface: Surface = "desktop"
    tested_versions = ["2.39.0"]  # noqa: RUF012 - the protocol declares a plain list attribute
    capabilities = {"sessions.read", "sessions.write", "skills.read", "mcp.read", "skills.write", "mcp.write"}  # noqa: RUF012
