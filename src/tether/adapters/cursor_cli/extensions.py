"""The CLI's skills and MCP servers, as `agent inspect` lists them: its own `config.toml` and skills, the shared
`.agents` and `.claude` folders, Cursor's `~/.cursor`, and Claude Code's `~/.claude.json`."""

from pathlib import Path

from tether.adapters.cursor_cli import store
from tether.adapters.sdk import cursor_extensions as shared
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AgentId, Profile

PROJECT_SKILLS = (".grok/skills", ".agents/skills", ".claude/skills", ".cursor/skills")
PROJECT_FILES = (".grok/config.toml", ".cursor/mcp.json", ".mcp.json")


def project_folders(root: Path) -> list[Path]:
    """The folders the CLI has had sessions in that are still there."""
    found: list[str | None] = []
    for folder in store.folders(root):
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
