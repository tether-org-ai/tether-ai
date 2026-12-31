"""The CLI's skills and MCP servers, as `agent inspect` lists them: its own `config.toml` and skills, the shared
`.agents` and `.claude` folders, Cursor's `~/.cursor`, and Claude Code's `~/.claude.json`."""

from pathlib import Path

from tether.adapters.cursor_cli.profiles import host_of
from tether.adapters.sdk import cursor_extensions as shared
from tether.adapters.sdk import cursor_host
from tether.adapters.sdk.mcp_write import McpChange, UnsupportedChange
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AgentId, Profile

PROJECT_SKILLS = (".grok/skills", ".agents/skills", ".claude/skills", ".cursor/skills")
PROJECT_FILES = (".grok/config.toml", ".cursor/mcp.json", ".mcp.json")


def project_folders(root: Path) -> list[Path]:
    """The folders the CLI has had sessions in that are still there."""
    found: list[str | None] = []
    for folder in cursor_host.folders(host_of(root)):
        paths = folder.meta.get("workspacePaths")
        found += [p for p in paths if isinstance(p, str)] if isinstance(paths, list) else []
    return shared.existing(found)


def user_files(root: Path, home: Path) -> list[Path]:
    return [root / "config.toml", home / ".cursor" / "mcp.json", home / ".claude.json"]


def user_skills(root: Path, home: Path) -> list[Path]:
    return [root / "skills", *(home / name / "skills" for name in (".agents", ".claude", ".cursor"))]


def list_skills(profile: Profile, home: Path, agent: AgentId) -> list[Skill]:
    projects = [p for p in project_folders(profile.root) if p != home]
    return shared.list_skills(agent, profile, user_skills(profile.root, home), projects, PROJECT_SKILLS)


def read_mcp(profile: Profile, home: Path, agent: AgentId, key: bytes) -> list[McpEntry]:
    return shared.read_mcp(
        agent,
        profile,
        key,
        user_files(profile.root, home),
        project_folders(profile.root),
        PROJECT_FILES,
        shared.disabled_names(profile.root / "config.toml"),
    )


def config_sources(profile: Profile, home: Path) -> list[Path]:
    return [*user_files(profile.root, home), profile.root / "skills", home / ".cursor" / "skills"]


def check_own(root: Path, changes: list[McpChange]) -> None:
    """Refuse to set a server whose name the CLI's own `config.toml` has, or has switched off: the CLI goes by that
    file, so what was written would not be what runs."""
    for change in changes:
        if change.server is None:
            continue
        folder = change.project / ".grok" if change.project is not None else root
        own = shared.toml_of(folder / "config.toml").get("mcp_servers")
        if (isinstance(own, dict) and change.name in own) or change.name in shared.disabled_names(root / "config.toml"):
            raise UnsupportedChange(
                f"The Cursor CLI's config.toml has its own say on “{change.name}”. Change it there."
            )
