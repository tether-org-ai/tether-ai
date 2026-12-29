"""OpenCode's skills and MCP servers (docs/formats/opencode.md).

MCP servers are in `opencode.json` or `opencode.jsonc`, the user's in the config folder and a project's in its own
folder: under `mcp.servers`, or directly under `mcp` in the older shape. Skills are folders with a SKILL.md, which may
be nested. OpenCode reads its own folders and also Claude Code's and the shared `.agents` ones.
"""

import sqlite3
from pathlib import Path
from typing import Any

from tether.adapters.opencode import database
from tether.adapters.opencode.profiles import Folders
from tether.adapters.sdk import jsonc
from tether.adapters.sdk.mcp import entries, secrets
from tether.adapters.sdk.skills import read_skill, skills_in
from tether.domain.extensions import McpEntry, McpServer, Skill, SkillScope
from tether.domain.identity import AgentId, Profile

CONFIG_NAMES = ("opencode.json", "opencode.jsonc")
KNOWN_KEYS = {"type", "command", "environment", "url", "headers", "enabled", "disabled"}


def project_folders(root: Path) -> list[Path]:
    """The folders OpenCode has worked in that are still there."""
    path = root / database.NAME
    if not path.is_file():
        return []
    try:
        found = database.read(
            path, lambda db: [r["worktree"] for r in db.execute("SELECT worktree FROM project ORDER BY worktree")]
        )
    except sqlite3.Error:
        return []
    return [folder for name in found if (folder := Path(name)).is_absolute() and folder.is_dir()]


def config_files(folder: Path) -> list[Path]:
    return [path for name in CONFIG_NAMES if (path := folder / name).is_file()]


def _is_server(raw: object) -> bool:
    return isinstance(raw, dict) and raw.get("type") in ("local", "remote")


def servers_of(config: dict[str, Any]) -> dict[str, Any]:
    """The server definitions of a config, in either shape."""
    mcp = config.get("mcp")
    if not isinstance(mcp, dict):
        return {}
    older = {name: raw for name, raw in mcp.items() if _is_server(raw)}
    nested = mcp.get("servers")
    if not isinstance(nested, dict) or _is_server(nested):
        return older
    # only the older shape has `enabled`
    return older | {
        name: {k: v for k, v in raw.items() if k != "enabled"} for name, raw in nested.items() if _is_server(raw)
    }


def parse_server(name: str, raw: object) -> McpServer | None:
    if not isinstance(raw, dict):
        return None
    command, url = raw.get("command"), raw.get("url")
    words = [str(word) for word in command] if isinstance(command, list) else []
    local = raw.get("type") == "local"
    if not (words if local else isinstance(url, str)):
        return None
    return McpServer(
        name=name,
        transport="stdio" if local else "http",
        command=words[0] if local else None,
        args=words[1:] if local else [],
        env=secrets(raw.get("environment")),
        url=url if not local and isinstance(url, str) else None,
        headers=secrets(raw.get("headers")),
        enabled=raw.get("disabled") is not True and raw.get("enabled") is not False,
        extra={k: v for k, v in raw.items() if k not in KNOWN_KEYS},
    )


def read_mcp(profile: Profile, folders: Folders, agent: AgentId, key: bytes) -> list[McpEntry]:
    found: list[McpEntry] = []
    for path in config_files(folders.config):
        found += entries(agent, profile.id, "user", path, servers_of(jsonc.load(path)), key, parse_server)
    for project in project_folders(profile.root):
        for path in config_files(project):
            servers = servers_of(jsonc.load(path))
            found += entries(agent, profile.id, "project", path, servers, key, parse_server, project=project)
    # a name in both files of a folder is one server, and the later file has the last word
    return list({(e.scope, e.project, e.server.name): e for e in found}.values())


def _skills(
    bases: list[Path], profile: Profile, agent: AgentId, scope: SkillScope, project: Path | None
) -> list[Skill]:
    found: list[Skill] = []
    for base in bases:
        found += skills_in(base, agent, profile.id, scope, project)
        nested = sorted(path.parent for path in base.rglob("SKILL.md")) if base.is_dir() else []
        for folder in nested:
            if folder.parent != base and folder != base:
                skill = read_skill(folder, agent, profile.id, scope, project)
                found += [skill] if skill is not None else []
    return found


def list_skills(profile: Profile, folders: Folders, agent: AgentId) -> list[Skill]:
    """Every skill OpenCode finds. One with the same name in two folders is listed from OpenCode's own."""
    shared = [folders.home / ".agents" / "skills", folders.home / ".claude" / "skills"]
    own = [folders.config / "skills", folders.config / "skill"]
    found = _skills([*own, *shared], profile, agent, "global", None)
    for project in project_folders(profile.root):
        bases = [project / ".opencode" / "skills", project / ".opencode" / "skill"]
        bases += [project / ".agents" / "skills", project / ".claude" / "skills"]
        if project != folders.home:  # its shared folders are the user's own, listed above
            found += _skills(bases, profile, agent, "project", project)
    first: dict[tuple[str, str, str], Skill] = {}
    for skill in found:
        first.setdefault((skill.scope, skill.name, str(skill.project)), skill)
    return list(first.values())


def config_sources(folders: Folders) -> list[Path]:
    return [*(folders.config / name for name in CONFIG_NAMES), folders.config / "skills", folders.config / "skill"]
