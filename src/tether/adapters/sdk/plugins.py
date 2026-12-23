"""The MCP servers and skills an agent plugin brings along (SDD 10.1 and 10.2). Claude and Codex plugins share the
layout: a manifest in `.claude-plugin/` or `.codex-plugin/`, the servers in `.mcp.json` or wherever the manifest's
`mcpServers` says, and the skills in `skills/` or wherever its `skills` says."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tether.adapters.sdk.guard import CredentialAccessError, check_readable


@dataclass(frozen=True)
class PluginServers:
    """The server definitions of one file of a plugin."""

    source: Path
    servers: dict[str, Any]


def load_json(path: Path) -> dict[str, Any] | None:
    """A JSON object from a file that another program may be rewriting: one retry, then None."""
    for _ in range(2):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        return data if isinstance(data, dict) else None
    return None


def plugin_name(folder: Path, manifest: str) -> str | None:
    """The name in the plugin's manifest, or None when it has none."""
    name = (load_json(folder / manifest) or {}).get("name")
    return name if isinstance(name, str) and name else None


def plugin_servers(folder: Path, manifest: str) -> list[PluginServers]:
    """The servers of the plugin in `folder`. `manifest` is the manifest's path in it. A file the manifest names must
    be inside the plugin."""
    declared = (load_json(folder / manifest) or {}).get("mcpServers")
    found: dict[Path, dict[str, Any]] = {}
    for item in [".mcp.json", *(declared if isinstance(declared, list) else [declared])]:
        if isinstance(item, dict):
            found.setdefault(folder / manifest, {}).update(item)
        elif isinstance(item, str):
            path = folder / item
            if path not in found and (servers := _servers_in(path, folder)) is not None:
                found[path] = servers
    return [PluginServers(source, servers) for source, servers in found.items()]


def plugin_skill_folders(folder: Path, manifest: str) -> list[Path]:
    """The folders of the plugin's skills. A place the manifest names has skills in it, or is one itself. A plugin
    with no such place can be one skill, with its SKILL.md at the top."""
    declared = (load_json(folder / manifest) or {}).get("skills")
    found: dict[Path, None] = {}
    for item in ["skills", *(declared if isinstance(declared, list) else [declared])]:
        base = folder / item if isinstance(item, str) else None
        if base is None or not base.is_dir() or not _is_inside(base, folder):
            continue
        for path in [base] if (base / "SKILL.md").is_file() else sorted(base.iterdir()):
            if (path / "SKILL.md").is_file() and _is_inside(path, folder):
                found[path] = None
    if not found and (folder / "SKILL.md").is_file():
        return [folder]
    return list(found)


def _is_inside(path: Path, folder: Path) -> bool:
    """Whether a path is in the plugin once its links are followed."""
    return path.resolve().is_relative_to(folder.resolve())


def _servers_in(path: Path, folder: Path) -> dict[str, Any] | None:
    """The servers of one file, which has them at the top or under `mcpServers`."""
    try:
        if not _is_inside(path, folder):
            return None
        check_readable(path)
    except (OSError, CredentialAccessError):
        return None
    data = load_json(path)
    if data is None:
        return None
    servers = data.get("mcpServers", data)
    return servers if isinstance(servers, dict) else None
