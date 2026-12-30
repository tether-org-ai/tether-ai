"""Skills and MCP servers of Antigravity and `agy`, which share `~/.gemini/config` (docs/formats/antigravity.md)."""

import json
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.mcp import entries, secrets
from tether.adapters.sdk.mcp_write import McpChange, Place, UnsupportedChange, plan_changes, secret_values
from tether.adapters.sdk.skills import skills_in
from tether.domain.extensions import McpEntry, McpServer, Skill
from tether.domain.identity import AgentId, Profile
from tether.domain.operations import FileAction

KNOWN_KEYS = {"command", "args", "env", "serverUrl", "headers", "disabled"}
PROJECT_SKILLS = Path(".agents") / "skills"
TRANSPORTS = frozenset({"stdio", "http"})
"""`agy mcp add` takes these two and refuses `sse`."""
SKILL_FIELDS = frozenset({"name", "description", "license", "metadata"})
"""Front-matter fields both programs read."""


def mcp_file(gemini: Path) -> Path:
    return gemini / "config" / "mcp_config.json"


def skills_folder(gemini: Path) -> Path:
    return gemini / "config" / "skills"


def config_sources(gemini: Path) -> list[Path]:
    return [mcp_file(gemini), skills_folder(gemini)]


def _json(path: Path) -> dict[str, Any]:
    """A JSON file that may be missing, unreadable or half-written: then an empty object."""
    try:
        found = json.loads(check_readable(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def folder_of(uri: object) -> Path | None:
    """The folder a `file://` address names, as both programs write workspaces."""
    if not isinstance(uri, str):
        return None
    parts = urlsplit(uri)
    return Path(unquote(parts.path)) if parts.scheme == "file" and parts.path else None


def parse_server(name: str, raw: object) -> McpServer | None:
    if not isinstance(raw, dict):
        return None
    command, url, args = raw.get("command"), raw.get("serverUrl"), raw.get("args")
    remote = isinstance(url, str) and bool(url)
    if not remote and not (isinstance(command, str) and command):
        return None
    return McpServer(
        name=name,
        transport="http" if remote else "stdio",
        command=None if remote else command,
        args=[str(word) for word in args] if not remote and isinstance(args, list) else [],
        env=secrets(raw.get("env")),
        url=url if remote else None,
        headers=secrets(raw.get("headers")),
        enabled=raw.get("disabled") is not True,
        extra={k: v for k, v in raw.items() if k not in KNOWN_KEYS},
    )


def read_mcp(agent: AgentId, profile: Profile, key: bytes, gemini: Path) -> list[McpEntry]:
    path = mcp_file(gemini)
    return entries(agent, profile.id, "user", path, _json(path).get("mcpServers"), key, parse_server)


def project_folders(gemini: Path) -> list[Path]:
    """The folders of the projects both programs know, those that are still there."""
    found: dict[Path, None] = {}
    for record in sorted((gemini / "config" / "projects").glob("*.json")):
        resources = _json(record).get("projectResources")
        listed = resources.get("resources") if isinstance(resources, dict) else None
        for resource in listed if isinstance(listed, list) else []:
            git = resource.get("gitFolder") if isinstance(resource, dict) else None
            uri = git.get("folderUri") if isinstance(git, dict) else None
            folder = folder_of(uri)
            if folder is not None and folder.is_dir():
                found[folder] = None
    return list(found)


def list_skills(agent: AgentId, profile: Profile, gemini: Path) -> list[Skill]:
    """The person's skills, the ones the app ships with, and those of each project."""
    found = skills_in(skills_folder(gemini), agent, profile.id, "global")
    found += skills_in(profile.root / "builtin" / "skills", agent, profile.id, "system")
    for project in project_folders(gemini):
        found += skills_in(project / PROJECT_SKILLS, agent, profile.id, "project", project)
    return found


def skills_dir(gemini: Path, scope: str, project: Path | None) -> Path | None:
    if scope == "global":
        return skills_folder(gemini)
    return None if project is None else project / PROJECT_SKILLS


def native_server(server: McpServer) -> dict[str, Any]:
    """A server as `agy mcp add` writes it: a remote one is told apart by `serverUrl`."""
    out: dict[str, Any] = {}
    if server.transport == "stdio":
        out = {"command": server.command}
        if server.args:
            out["args"] = list(server.args)
        if server.env:
            out["env"] = secret_values(server.env)
    else:
        out = {"serverUrl": server.url}
        if server.headers:
            out["headers"] = secret_values(server.headers)
    if not server.enabled:
        out["disabled"] = True
    return out | server.extra


def plan_mcp(gemini: Path, changes: list[McpChange]) -> list[FileAction]:
    path = mcp_file(gemini)

    def place(change: McpChange) -> Place:
        if change.scope != "user":
            raise UnsupportedChange("Antigravity and agy have one mcp_config.json for the person, none for a project.")
        return Place(path, "json", ("mcpServers",))

    return plan_changes(changes, place, native_server)
