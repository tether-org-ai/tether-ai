"""The MCP servers of Claude plugins (docs/formats/claude.md). Two kinds of plugin live in `<config>/plugins/`:

- installed ones: `installed_plugins.json` says where each is, and `enabledPlugins` of the settings whether it is on;
- those of a claude.ai account, which Claude syncs to `synced/<org>_<account>/`, with a `manifest.json` of what is in
  it. They belong to that account, so they are read for its Desktop account and for the Claude Code folder signed in
  to it.
"""

import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from tether.adapters.sdk.mcp import entries
from tether.adapters.sdk.plugins import load_json, plugin_name, plugin_servers
from tether.domain.extensions import McpEntry, McpServer
from tether.domain.identity import AgentId, Profile

MANIFEST = ".claude-plugin/plugin.json"
GENERATION = re.compile(r"~g(\d+)$")
"""What a newer copy of a synced plugin has at the end of its folder's name."""

Parse = Callable[[str, object], McpServer | None]


def synced_dir(profile: Profile, home: Path) -> Path | None:
    """The folder of the plugins that claude.ai syncs for this profile's account, when there is one."""
    account = profile.account
    if account is None or account.account_uuid is None or account.org_uuid is None:
        return None
    root = home / ".claude" if profile.kind == "desktop-account" else profile.root
    folder = root / "plugins" / "synced" / f"{account.org_uuid}_{account.account_uuid}"
    return folder if folder.is_dir() else None


def read_plugin_mcp(profile: Profile, home: Path, agent: AgentId, key: bytes, parse: Parse) -> list[McpEntry]:
    """The servers of every plugin that is on for this profile, named as Claude names them: `plugin:<plugin>:<name>`."""
    found: list[McpEntry] = []
    if profile.kind == "config-dir":
        cache = profile.root / "plugins" / "cache"
        for name, folder, project in _installed(profile.root):
            found += _entries(name, folder, cache, profile, agent, key, parse, project)
    synced = synced_dir(profile, home)
    if synced is not None:
        for folder in _synced(synced):
            found += _entries(plugin_name(folder, MANIFEST) or folder.name, folder, synced, profile, agent, key, parse)
    return found


def _entries(
    plugin: str,
    folder: Path,
    place: Path,
    profile: Profile,
    agent: AgentId,
    key: bytes,
    parse: Parse,
    project: Path | None = None,
) -> list[McpEntry]:
    found: list[McpEntry] = []
    for part in plugin_servers(folder, MANIFEST):
        servers = {f"plugin:{plugin}:{name}": raw for name, raw in part.servers.items()}
        found += entries(
            agent, profile.id, "plugin", part.source, servers, key, parse, project=project, plugin=plugin, place=place
        )
    return found


def _installed(root: Path) -> Iterator[tuple[str, Path, Path | None]]:
    """The name, folder and project (None: every project) of each installed plugin that is switched on."""
    plugins = (load_json(root / "plugins" / "installed_plugins.json") or {}).get("plugins")
    for plugin_id, installs in plugins.items() if isinstance(plugins, dict) else []:
        for install in installs if isinstance(installs, list) else []:
            if not isinstance(install, dict) or not isinstance(install.get("installPath"), str):
                continue
            where = install.get("projectPath")
            project = Path(where) if isinstance(where, str) and install.get("scope") != "user" else None
            folder = _folder(root, Path(install["installPath"]))
            if folder is not None and _is_on(root, project, plugin_id):
                yield plugin_id.partition("@")[0], folder, project


def _folder(root: Path, recorded: Path) -> Path | None:
    """The plugin's folder. The record has the path of the computer it was installed on; in a container the same
    folder is under this config folder."""
    if recorded.is_dir():
        return recorded
    parts = recorded.parts
    if "plugins" not in parts or ".." in parts:
        return None
    here = root.joinpath(*parts[parts.index("plugins") :])
    return here if here.is_dir() else None


def _is_on(root: Path, project: Path | None, plugin_id: str) -> bool:
    """Whether the settings switch the plugin on. A project's settings go over the user's, its local ones over both."""
    files = [root / "settings.json"]
    if project is not None:
        files += [project / ".claude" / "settings.json", project / ".claude" / "settings.local.json"]
    on = False
    for path in files:
        enabled: Any = (load_json(path) or {}).get("enabledPlugins")
        if isinstance(enabled, dict) and plugin_id in enabled:
            on = bool(enabled[plugin_id])
    return on


def _synced(folder: Path) -> Iterator[Path]:
    """The latest copy of each plugin the account's manifest lists. An older copy can stay beside it for a while."""
    listed = (load_json(folder / "manifest.json") or {}).get("plugins")
    names = [p["name"] for p in listed if isinstance(p, dict) and isinstance(p.get("name"), str)] if listed else []
    copies: dict[str, list[tuple[int, Path]]] = {}
    for path in folder.iterdir():
        if path.is_dir():
            match = GENERATION.search(path.name)
            copies.setdefault(GENERATION.sub("", path.name), []).append((int(match[1]) if match else 1, path))
    for name in dict.fromkeys(names):
        if name in copies:
            yield max(copies[name])[1]
