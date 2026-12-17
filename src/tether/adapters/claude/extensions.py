"""Claude skills and MCP servers (SDD 5.4, 5.5 and 10; SRS FR-SKL and FR-MCP).

Claude Code keeps MCP servers in `.claude.json` (user scope at the top, local scope per project) and in a project's
`.mcp.json` (shared scope). Claude Desktop keeps its own in `claude_desktop_config.json`. Skills are folders with a
SKILL.md under `<config>/skills/` (global) and `<project>/.claude/skills/` (project).
"""

import json
from functools import partial
from pathlib import Path
from typing import Any, Literal

from tether.adapters.claude.profiles import claude_json_path
from tether.adapters.sdk.mcp import entries, secrets
from tether.adapters.sdk.skills import skills_in
from tether.domain.extensions import McpEntry, McpServer, Skill
from tether.domain.identity import AgentId, Profile

DESKTOP_CONFIG = "claude_desktop_config.json"
KNOWN_KEYS = {"type", "command", "args", "env", "url", "headers"}


def load_json(path: Path) -> dict[str, Any] | None:
    """A JSON object from a file that another program may be rewriting: one retry, then None."""
    for _ in range(2):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        return data if isinstance(data, dict) else None
    return None


def project_folders(profile: Profile, home: Path) -> list[Path]:
    """Project folders Claude Code knows (the keys of `projects` in `.claude.json`) that still exist."""
    data = load_json(claude_json_path(profile.root, home)) or {}
    projects = data.get("projects")
    if not isinstance(projects, dict):
        return []
    return [Path(key) for key in projects if isinstance(key, str) and Path(key).is_absolute() and Path(key).is_dir()]


# --- MCP -----------------------------------------------------------------------------------------


def parse_server(name: str, raw: object, *, enabled: bool = True) -> McpServer | None:
    """One native server definition as the neutral model, or None when it is not a recognisable server."""
    if not isinstance(raw, dict):
        return None
    kind = raw.get("type")
    transport: Literal["stdio", "http", "sse"]
    if kind in {"http", "streamable-http", "streamableHttp"}:
        transport = "http"
    elif kind == "sse":
        transport = "sse"
    elif kind in {None, "stdio"} and isinstance(raw.get("command"), str):
        transport = "stdio"
    elif kind is None and isinstance(raw.get("url"), str):
        transport = "http"
    else:
        return None
    args = raw.get("args")
    return McpServer(
        name=name,
        transport=transport,
        command=raw["command"] if isinstance(raw.get("command"), str) else None,
        args=[str(a) for a in args] if isinstance(args, list) else [],
        env=secrets(raw.get("env")),
        url=raw["url"] if isinstance(raw.get("url"), str) else None,
        headers=secrets(raw.get("headers")),
        enabled=enabled,
        extra={k: v for k, v in raw.items() if k not in KNOWN_KEYS},
    )


def _parse_shared(name: str, raw: object, *, disabled: frozenset[str]) -> McpServer | None:
    """A server of a shared .mcp.json, switched off when the user turned it down."""
    return parse_server(name, raw, enabled=name not in disabled)


def _name_list(value: object) -> frozenset[str]:
    return frozenset(v for v in value if isinstance(v, str)) if isinstance(value, list) else frozenset()


def read_mcp(profile: Profile, home: Path, desktop_data: Path, agent: AgentId, key: bytes) -> list[McpEntry]:
    """Every MCP server defined in the config files this profile reads."""
    if profile.kind == "desktop-account":
        source = desktop_data / DESKTOP_CONFIG
        data = load_json(source) or {}
        return entries(agent, profile.id, "user", source, data.get("mcpServers"), key, parse_server)
    source = claude_json_path(profile.root, home)
    data = load_json(source) or {}
    found = entries(agent, profile.id, "user", source, data.get("mcpServers"), key, parse_server)
    raw_projects = data.get("projects")
    projects: dict[str, Any] = raw_projects if isinstance(raw_projects, dict) else {}
    for folder in project_folders(profile, home):
        state = projects.get(str(folder))
        if not isinstance(state, dict):
            continue
        local = state.get("mcpServers")
        found += entries(agent, profile.id, "local", source, local, key, parse_server, project=folder)
        shared = folder / ".mcp.json"
        if shared.is_file():
            disabled = _name_list(state.get("disabledMcpjsonServers"))
            servers = (load_json(shared) or {}).get("mcpServers")
            parse_shared = partial(_parse_shared, disabled=disabled)
            found += entries(agent, profile.id, "project", shared, servers, key, parse_shared, project=folder)
    return found


# --- skills --------------------------------------------------------------------------------------


def list_skills(profile: Profile, home: Path, agent: AgentId) -> list[Skill]:
    """Global skills of a config folder and the project skills of every project it knows."""
    if profile.kind != "config-dir":
        return []  # Desktop's Code tab uses the config folder's skills
    found = skills_in(profile.root / "skills", agent, profile.id, "global")
    for folder in project_folders(profile, home):
        found += skills_in(folder / ".claude" / "skills", agent, profile.id, "project", folder)
    return found


def config_sources(profile: Profile, home: Path, desktop_data: Path) -> list[Path]:
    """Files whose contents feed this profile's skills and MCP view, so agents that share one share a column."""
    if profile.kind == "desktop-account":
        return [desktop_data / DESKTOP_CONFIG]
    return [claude_json_path(profile.root, home), profile.root / "skills"]
