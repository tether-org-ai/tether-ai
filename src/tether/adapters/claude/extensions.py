"""Claude skills and MCP servers (SDD 5.4, 5.5 and 10; SRS FR-SKL and FR-MCP).

Claude Code keeps MCP servers in `.claude.json` (user scope at the top, local scope per project) and in a project's
`.mcp.json` (shared scope). Claude Desktop keeps its own in `claude_desktop_config.json`. Skills are folders with a
SKILL.md under `<config>/skills/` (global) and `<project>/.claude/skills/` (project). Plugins bring servers and skills
of their own (`plugins.py`).
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any, Literal

from tether.adapters.claude.plugins import read_plugin_mcp, read_plugin_skills, synced_dirs
from tether.adapters.claude.profiles import claude_json_path
from tether.adapters.sdk.mcp import entries, secrets
from tether.adapters.sdk.mcp_write import McpChange, Place, UnsupportedChange, plan_changes, secret_values
from tether.adapters.sdk.plugins import load_json
from tether.adapters.sdk.skills import skills_in
from tether.domain.extensions import McpEntry, McpServer, Skill
from tether.domain.identity import AgentId, Profile
from tether.domain.operations import FileAction

DESKTOP_CONFIG = "claude_desktop_config.json"
KNOWN_KEYS = {"type", "command", "args", "env", "url", "headers"}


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
    """Every MCP server defined in the config files this profile reads, and those of its plugins."""
    plugins = read_plugin_mcp(profile, home, agent, key, parse_server)
    if profile.kind == "desktop-account":
        source = desktop_data / DESKTOP_CONFIG
        data = load_json(source) or {}
        return entries(agent, profile.id, "user", source, data.get("mcpServers"), key, parse_server) + plugins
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
    return found + plugins


# --- skills --------------------------------------------------------------------------------------


def list_skills(profile: Profile, home: Path, agent: AgentId) -> list[Skill]:
    """Global skills of a config folder, the project skills of every project it knows, and those of its plugins."""
    plugins = read_plugin_skills(profile, home, agent)
    if profile.kind != "config-dir":
        return plugins  # Desktop's Code tab uses the config folder's own skills
    found = skills_in(profile.root / "skills", agent, profile.id, "global")
    for folder in project_folders(profile, home):
        found += skills_in(folder / ".claude" / "skills", agent, profile.id, "project", folder)
    return found + plugins


def config_sources(profile: Profile, home: Path, desktop_data: Path) -> list[Path]:
    """Files whose contents feed this profile's skills and MCP view, so agents that share one share a column."""
    if profile.kind == "desktop-account":
        return [desktop_data / DESKTOP_CONFIG, *synced_dirs(profile, home)]
    return [claude_json_path(profile.root, home), profile.root / "skills"]


# --- writing skills ------------------------------------------------------------------------------

SKILL_FIELDS = frozenset(
    {
        "name",
        "description",
        "allowed-tools",
        "model",
        "license",
        "metadata",
        "version",
        "argument-hint",
        "disable-model-invocation",
        "user-invocable",
        "context",
        "agent",
        "hooks",
    }
)
"""Front-matter fields Claude Code reads. Anything else is ignored by it (to be checked against a newer release)."""


def skills_dir(profile: Profile, scope: str, project: Path | None) -> Path | None:
    """The folder that holds skills of a scope, or None when this profile has none (a Desktop account)."""
    if profile.kind != "config-dir":
        return None
    if scope == "global":
        return profile.root / "skills"
    return project / ".claude" / "skills" if project is not None else None


# --- writing MCP ---------------------------------------------------------------------------------

TRANSPORTS = frozenset({"stdio", "http", "sse"})
DESKTOP_TRANSPORTS = frozenset({"stdio"})


def native_server(server: McpServer, *, desktop: bool = False) -> dict[str, Any]:
    """A server as Claude writes it: `type` first for Claude Code, none for Claude Desktop, then its own keys."""
    out: dict[str, Any] = {} if desktop else {"type": server.transport}
    if server.transport == "stdio":
        out["command"] = server.command
        if server.args:
            out["args"] = list(server.args)
        if server.env:
            out["env"] = secret_values(server.env)
    else:
        out["url"] = server.url
        if server.headers:
            out["headers"] = secret_values(server.headers)
    out.update(server.extra)
    return out


def plan_mcp(profile: Profile, home: Path, desktop_data: Path, changes: list[McpChange]) -> list[FileAction]:
    desktop = profile.kind == "desktop-account"
    state = claude_json_path(profile.root, home)

    def place(change: McpChange) -> Place:
        if desktop:
            if change.scope != "user":
                raise UnsupportedChange("Claude Desktop has one list of servers, with no project ones.")
            return Place(desktop_data / DESKTOP_CONFIG, "json", ("mcpServers",))
        if change.scope == "user":
            return Place(state, "json", ("mcpServers",))
        if change.project is None:
            raise UnsupportedChange("A project server needs its project folder.")
        if change.scope == "local":
            return Place(state, "json", ("projects", str(change.project), "mcpServers"))
        return Place(change.project / ".mcp.json", "json", ("mcpServers",))

    def side(change: McpChange) -> list[tuple[Path, list[str], Callable[[Any], Any]]]:
        """A shared `.mcp.json` server is switched off by name in the project's state, not in the file itself."""
        if change.scope != "project" or change.project is None:
            if change.server is not None and not change.server.enabled:
                raise UnsupportedChange("Claude Code has no switch for this server. Delete it to stop it being used.")
            return []
        off = change.server is not None and not change.server.enabled

        def update(current: Any) -> Any:
            names = [n for n in current if isinstance(n, str)] if isinstance(current, list) else []
            if off:
                return sorted({*names, change.name})
            return [n for n in names if n != change.name] if change.name in names else current

        return [(state, ["projects", str(change.project), "disabledMcpjsonServers"], update)]

    return plan_changes(changes, place, partial(native_server, desktop=desktop), side)
