"""The MCP servers that come with Codex plugins."""

import json
import os
from pathlib import Path

from tether.adapters.codex.adapter import Adapter


def plugin(home: Path, name: str, server: str, version: str = "1.0", *, enabled: bool = True) -> Path:
    folder = home / ".codex" / "plugins" / "cache" / "market" / name / version
    (folder / ".codex-plugin").mkdir(parents=True)
    (folder / ".codex-plugin" / "plugin.json").write_text(json.dumps({"name": name, "mcpServers": "./.mcp.json"}))
    servers = {server: {"command": "./run", "enabled": enabled}}
    (folder / ".mcp.json").write_text(json.dumps({"mcpServers": servers}))
    return folder


def test_the_servers_of_plugins_that_are_on_are_listed_under_their_own_names(isolated_home: Path) -> None:
    folder = plugin(isolated_home, "tools", "app", enabled=False)
    plugin(isolated_home, "off", "hidden")
    plugin(isolated_home, "unknown", "hidden-too")
    (isolated_home / ".codex" / "config.toml").write_text(
        '[plugins."tools@market"]\nenabled = true\n[plugins."off@market"]\nenabled = false\n'
        '[mcp_servers.mine]\ncommand = "x"\n'
    )
    adapter = Adapter(home=isolated_home, env={})

    entries = {e.server.name: e for e in adapter.read_mcp(adapter.detect()[0])}

    assert set(entries) == {"mine", "app"}
    assert (entries["app"].scope, entries["app"].plugin) == ("plugin", "tools")
    assert entries["app"].source == folder / ".mcp.json"
    assert entries["app"].place == isolated_home / ".codex" / "plugins" / "cache"
    assert entries["app"].server.enabled is False, "the plugin itself leaves this server off"


def test_the_newest_version_of_a_plugin_is_the_one_read(isolated_home: Path) -> None:
    os.utime(plugin(isolated_home, "tools", "old", "1.0"), (1, 1))
    plugin(isolated_home, "tools", "new", "0.9")
    (isolated_home / ".codex" / "config.toml").write_text('[plugins."tools@market"]\nenabled = true\n')
    adapter = Adapter(home=isolated_home, env={})

    assert [e.server.name for e in adapter.read_mcp(adapter.detect()[0])] == ["new"]


def test_a_plugin_id_cannot_lead_out_of_the_cache(isolated_home: Path) -> None:
    outside = isolated_home / ".codex" / "elsewhere" / "1.0"
    outside.mkdir(parents=True)
    (outside / ".mcp.json").write_text(json.dumps({"x": {"command": "x"}}))
    (isolated_home / ".codex" / "config.toml").write_text('[plugins."elsewhere@../.."]\nenabled = true\n')
    adapter = Adapter(home=isolated_home, env={})

    assert adapter.read_mcp(adapter.detect()[0]) == []
