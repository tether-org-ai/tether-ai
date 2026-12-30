"""Skills and MCP servers of Cursor and the Cursor CLI (docs/formats/cursor.md).

Both read `~/.cursor/mcp.json` and `~/.cursor/skills`, so those are one column for the two. The CLI also reads its own
`config.toml` and Claude Code's files. A skill is a folder with a SKILL.md; a server is an entry of `mcpServers` in a
JSON file or of `mcp_servers` in a TOML one.
"""

import tomllib
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Literal

from tether.adapters.sdk import jsonc
from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.mcp import entries, secrets
from tether.adapters.sdk.skills import skills_in
from tether.domain.extensions import McpEntry, McpServer, Skill
from tether.domain.identity import AgentId, Profile

KNOWN_KEYS = {"type", "command", "args", "env", "url", "headers", "enabled", "disabled"}


def toml_of(path: Path) -> dict[str, Any]:
    """A TOML file that may be missing, unreadable or half-written: then an empty table."""
    try:
        return tomllib.loads(check_readable(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def disabled_names(path: Path) -> set[str]:
    """The servers the CLI was told not to start."""
    names = toml_of(path).get("disabled_mcp_servers")
    return {str(name) for name in names} if isinstance(names, list) else set()


def _servers(path: Path) -> object:
    return toml_of(path).get("mcp_servers") if path.suffix == ".toml" else jsonc.load(path).get("mcpServers")


def parse_server(name: str, raw: object) -> McpServer | None:
    if not isinstance(raw, dict):
        return None
    command, url, args = raw.get("command"), raw.get("url"), raw.get("args")
    remote = isinstance(url, str) and bool(url)
    if not remote and not (isinstance(command, str) and command):
        return None
    transport: Literal["stdio", "http", "sse"] = (
        "stdio" if not remote else "sse" if raw.get("type") == "sse" else "http"
    )
    return McpServer(
        name=name,
        transport=transport,
        command=None if remote else command,
        args=[str(word) for word in args] if not remote and isinstance(args, list) else [],
        env=secrets(raw.get("env")),
        url=url if remote else None,
        headers=secrets(raw.get("headers")),
        enabled=raw.get("enabled") is not False and raw.get("disabled") is not True,
        extra={k: v for k, v in raw.items() if k not in KNOWN_KEYS},
    )


def read_mcp(
    agent: AgentId,
    profile: Profile,
    key: bytes,
    user_files: Sequence[Path],
    projects: Iterable[Path],
    project_files: Sequence[str],
    disabled: set[str] | None = None,
) -> list[McpEntry]:
    """The servers of the user's files and of those files of each project, given by their names inside it."""
    found: list[McpEntry] = []
    for path in user_files:
        found += entries(agent, profile.id, "user", path, _servers(path), key, parse_server)
    for project in projects:
        for path in (project / name for name in project_files):
            if path not in user_files:  # a project that is the home folder
                found += entries(agent, profile.id, "project", path, _servers(path), key, parse_server, project=project)
    if not disabled:
        return found
    return [
        e.model_copy(update={"server": e.server.model_copy(update={"enabled": False})})
        if e.server.name in disabled
        else e
        for e in found
    ]


def list_skills(
    agent: AgentId,
    profile: Profile,
    user: Sequence[Path],
    projects: Iterable[Path],
    project_folders: Sequence[str],
    system: Sequence[Path] = (),
) -> list[Skill]:
    """Every skill the agent finds. One with the same name in two folders of a place is listed from the first."""
    found: list[Skill] = []
    for base in user:
        found += skills_in(base, agent, profile.id, "global")
    for base in system:
        found += skills_in(base, agent, profile.id, "system")
    for project in projects:
        for base in (project / name for name in project_folders):
            if base not in user:
                found += skills_in(base, agent, profile.id, "project", project)
    first: dict[tuple[str, str, str], Skill] = {}
    for skill in found:
        first.setdefault((skill.scope, skill.name, str(skill.project)), skill)
    return list(first.values())


def existing(folders: Iterable[str | None]) -> list[Path]:
    """The absolute folders among these that are still there, once each."""
    found = dict.fromkeys(Path(name) for name in folders if name)
    return sorted(folder for folder in found if folder.is_absolute() and folder.is_dir())
