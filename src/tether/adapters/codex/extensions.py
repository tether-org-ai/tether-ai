"""Codex skills and MCP servers (docs/formats/codex.md, SRS FR-SKL and FR-MCP).

MCP servers are `[mcp_servers.<name>]` tables in `config.toml`: the home's for every folder, and a trusted project's
`.codex/config.toml`. A plugin that is on (`[plugins."<name>@<marketplace>"]`) brings those of its own `.mcp.json`, in
`<home>/plugins/cache/<marketplace>/<name>/<version>/`, and its `skills/`. Skills are folders with a SKILL.md under
`<home>/skills/` and `<project>/.agents/skills/`; the ones Codex has built in are in `<home>/skills/.system/`.
Projects are the `[projects."<path>"]` tables of the home's config.
"""

import tomllib
from pathlib import Path
from typing import Any

from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.mcp import entries, secrets
from tether.adapters.sdk.mcp_write import McpChange, Place, UnsupportedChange, plan_changes, secret_values
from tether.adapters.sdk.plugins import plugin_servers, plugin_skill_folders
from tether.adapters.sdk.skills import read_skill, skills_in
from tether.domain.extensions import McpEntry, McpServer, Skill
from tether.domain.identity import AgentId, Profile
from tether.domain.operations import FileAction

PLUGIN_MANIFEST = ".codex-plugin/plugin.json"
KNOWN_KEYS = {"command", "args", "env", "url", "http_headers", "enabled"}


def load_toml(path: Path) -> dict[str, Any]:
    """A TOML file that may be missing, unreadable or half-written: then an empty table."""
    try:
        check_readable(path)
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def project_folders(config: dict[str, Any], trusted_only: bool = False) -> list[Path]:
    projects = config.get("projects")
    if not isinstance(projects, dict):
        return []
    return [
        Path(key)
        for key, value in projects.items()
        if Path(key).is_absolute()
        and Path(key).is_dir()
        and (not trusted_only or (isinstance(value, dict) and value.get("trust_level") == "trusted"))
    ]


def parse_server(name: str, raw: object) -> McpServer | None:
    """One `[mcp_servers.<name>]` table as the neutral model, or None when it names no command and no url."""
    if not isinstance(raw, dict):
        return None
    command, url, args = raw.get("command"), raw.get("url"), raw.get("args")
    if not isinstance(command, str) and not isinstance(url, str):
        return None
    return McpServer(
        name=name,
        transport="stdio" if isinstance(command, str) else "http",
        command=command if isinstance(command, str) else None,
        args=[str(a) for a in args] if isinstance(args, list) else [],
        env=secrets(raw.get("env")),
        url=url if isinstance(url, str) else None,
        headers=secrets(raw.get("http_headers")),
        enabled=raw.get("enabled") is not False,
        extra={k: v for k, v in raw.items() if k not in KNOWN_KEYS},
    )


def read_mcp(profile: Profile, agent: AgentId, key: bytes) -> list[McpEntry]:
    source = profile.root / "config.toml"
    config = load_toml(source)
    found = entries(agent, profile.id, "user", source, config.get("mcp_servers"), key, parse_server)
    for folder in project_folders(config, trusted_only=True):
        shared = folder / ".codex" / "config.toml"
        if shared.is_file() and shared.resolve() != source.resolve():
            servers = load_toml(shared).get("mcp_servers")
            found += entries(agent, profile.id, "project", shared, servers, key, parse_server, project=folder)
    cache = profile.root / "plugins" / "cache"
    for plugin, folder in _plugins_on(config, cache):
        for part in plugin_servers(folder, PLUGIN_MANIFEST):
            found += entries(
                agent, profile.id, "plugin", part.source, part.servers, key, parse_server, plugin=plugin, place=cache
            )
    return found


def _plugins_on(config: dict[str, Any], cache: Path) -> list[tuple[str, Path]]:
    """The name and folder of each plugin the config has on: the version that was put there last."""
    plugins = config.get("plugins")
    found: list[tuple[str, Path]] = []
    for plugin_id, state in plugins.items() if isinstance(plugins, dict) else []:
        name, _, marketplace = plugin_id.rpartition("@")
        if not isinstance(state, dict) or state.get("enabled") is False or not _is_name(name, marketplace):
            continue
        folder = cache / marketplace / name
        versions = [p for p in folder.iterdir() if p.is_dir()] if folder.is_dir() else []
        if versions:
            found.append((name, max(versions, key=lambda p: p.stat().st_mtime)))
    return found


def _is_name(*parts: str) -> bool:
    """Whether each part is the plain name of one folder."""
    return all(part and part != ".." and "/" not in part for part in parts)


def list_skills(profile: Profile, agent: AgentId) -> list[Skill]:
    config = load_toml(profile.root / "config.toml")
    found = skills_in(profile.root / "skills", agent, profile.id, "global")
    found += skills_in(profile.root / "skills" / ".system", agent, profile.id, "system")
    for folder in project_folders(config):
        found += skills_in(folder / ".agents" / "skills", agent, profile.id, "project", folder)
    cache = profile.root / "plugins" / "cache"
    for plugin, folder in _plugins_on(config, cache):
        for path in plugin_skill_folders(folder, PLUGIN_MANIFEST):
            skill = read_skill(
                path, agent, profile.id, "plugin", None, plugin, cache, plugin if path == folder else None
            )
            if skill is not None:
                found.append(skill)
    return found


def config_sources(profile: Profile) -> list[Path]:
    return [profile.root / "config.toml", profile.root / "skills"]


# --- writing skills ------------------------------------------------------------------------------

SKILL_FIELDS = frozenset({"name", "description", "license", "metadata"})
"""Front-matter fields Codex reads. `allowed-tools`, `model` and the other Claude Code ones mean nothing to it."""


def skills_dir(profile: Profile, scope: str, project: Path | None) -> Path | None:
    if scope == "global":
        return profile.root / "skills"
    return project / ".agents" / "skills" if project is not None else None


# --- writing MCP ---------------------------------------------------------------------------------

TRANSPORTS = frozenset({"stdio"})
"""Codex runs local servers; the rule of FR-MCP-06 is that a remote one is not copied to it."""


def native_server(server: McpServer) -> dict[str, Any]:
    """A server as a Codex `[mcp_servers.<name>]` table."""
    out: dict[str, Any] = {}
    if server.transport == "stdio":
        out["command"] = server.command
        if server.args:
            out["args"] = list(server.args)
        if server.env:
            out["env"] = secret_values(server.env)
    else:
        out["url"] = server.url
        if server.headers:
            out["http_headers"] = secret_values(server.headers)
    if not server.enabled:
        out["enabled"] = False
    out.update(server.extra)
    return out


def plan_mcp(profile: Profile, changes: list[McpChange]) -> list[FileAction]:
    def place(change: McpChange) -> Place:
        if change.scope == "user":
            return Place(profile.root / "config.toml", "toml", ("mcp_servers",))
        if change.scope == "project" and change.project is not None:
            return Place(change.project / ".codex" / "config.toml", "toml", ("mcp_servers",))
        raise UnsupportedChange("Codex has user servers and project servers only.")

    return plan_changes(changes, place, native_server)
