"""The desktop app's skills and MCP servers: the user's under `~/.cursor`, and each project's `.cursor` folder. It also
reads Claude Code's skills; its built-in ones are in `skills-cursor`."""

import json
from pathlib import Path

from tether.adapters.sdk import cursor_extensions as shared
from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.text import file_uri_path
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AgentId, Profile


def project_folders(root: Path) -> list[Path]:
    """The folders the app has opened that are still there."""
    found: list[str | None] = []
    for path in sorted((root / "User" / "workspaceStorage").glob("*/workspace.json")):
        found.append(workspace_folder(path))
    return shared.existing(found)


def workspace_folder(path: Path) -> str | None:
    """The folder a window's `workspace.json` names, when it is one of this machine."""
    try:
        uri = json.loads(check_readable(path).read_text(encoding="utf-8")).get("folder")
    except (OSError, ValueError, AttributeError):
        return None
    return file_uri_path(uri)


def user_files(home: Path) -> list[Path]:
    return [home / ".cursor" / "mcp.json"]


def user_skills(home: Path) -> list[Path]:
    return [home / ".cursor" / "skills", home / ".claude" / "skills"]


def list_skills(profile: Profile, home: Path, agent: AgentId) -> list[Skill]:
    projects = [p for p in project_folders(profile.root) if p != home]
    system = [home / ".cursor" / "skills-cursor"]
    return shared.list_skills(agent, profile, user_skills(home), projects, (".cursor/skills", ".claude/skills"), system)


def read_mcp(profile: Profile, home: Path, agent: AgentId, key: bytes) -> list[McpEntry]:
    return shared.read_mcp(agent, profile, key, user_files(home), project_folders(profile.root), [".cursor/mcp.json"])


def config_sources(home: Path) -> list[Path]:
    return [*user_files(home), home / ".cursor" / "skills"]
