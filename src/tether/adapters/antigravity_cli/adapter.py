"""The Antigravity CLI adapter: the conversations of `agy`, in `~/.gemini/antigravity-cli`."""

from dataclasses import dataclass

from tether.adapters.sdk import antigravity
from tether.domain.identity import AgentId, Profile, SessionRef, Surface


@dataclass
class Adapter(antigravity.AntigravityAdapter):
    id: AgentId = "antigravity-cli"
    folder: str = "antigravity-cli"
    surface: Surface = "cli"
    source: int = 17
    tested_versions = ["1.5.30", "1.6.6"]  # noqa: RUF012 - the protocol declares a plain list attribute
    capabilities = {"sessions.read", "sessions.write", "skills.read", "mcp.read", "skills.write", "mcp.write"}  # noqa: RUF012

    def resume_command(self, ref: SessionRef) -> str:
        self._profile(ref)
        return antigravity.resume(ref.native_id)

    def start_command(
        self, profile: Profile, folder: str, *, session: str | None = None, prompt: str | None = None
    ) -> str | None:
        return antigravity.start(folder, session, prompt)
