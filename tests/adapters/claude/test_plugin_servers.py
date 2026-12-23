"""The MCP servers that come with Claude plugins: installed ones, and those synced for a claude.ai account."""

import json
from pathlib import Path
from typing import Any

from tether.adapters.claude.adapter import Adapter
from tether.domain.extensions import McpEntry
from tether.domain.identity import Profile

ACCOUNT = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
OTHER = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
ORG = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"


def write(path: Path, data: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return path


def install(home: Path, name: str, mcp: object, *, on: bool = True, recorded_home: Path | None = None) -> Path:
    """A plugin as `claude plugin install` leaves it: a folder in the cache, a record of it, and the switch."""
    plugins = home / ".claude" / "plugins"
    folder = plugins / "cache" / "market" / name / "1.0"
    write(folder / ".claude-plugin" / "plugin.json", {"name": name})
    write(folder / ".mcp.json", mcp)
    record = plugins / "installed_plugins.json"
    installed: dict[str, Any] = json.loads(record.read_text()) if record.exists() else {"version": 2, "plugins": {}}
    path = (recorded_home or home) / folder.relative_to(home)
    installed["plugins"][f"{name}@market"] = [{"scope": "user", "installPath": str(path)}]
    write(record, installed)
    settings = home / ".claude" / "settings.json"
    state: dict[str, Any] = json.loads(settings.read_text()) if settings.exists() else {"enabledPlugins": {}}
    state["enabledPlugins"][f"{name}@market"] = on
    write(settings, state)
    return folder


def sync(home: Path, account: str, folder: str, name: str, mcp: object, *, listed: str | None = None) -> Path:
    """A plugin as claude.ai syncs it: a folder per organization and account, with a manifest of what is in it."""
    bucket = home / ".claude" / "plugins" / "synced" / f"{ORG}_{account}"
    write(bucket / folder / ".claude-plugin" / "plugin.json", {"name": name})
    write(bucket / folder / ".mcp.json", mcp)
    manifest = bucket / "manifest.json"
    state = json.loads(manifest.read_text()) if manifest.exists() else {"plugins": []}
    state["plugins"].append({"name": listed or folder})
    write(manifest, state)
    return bucket


def profiles(home: Path, account: str | None = None) -> tuple[Adapter, dict[str, Profile]]:
    (home / ".claude").mkdir(exist_ok=True)
    signed_in: dict[str, Any] = {"oauthAccount": {"accountUuid": account, "organizationUuid": ORG}} if account else {}
    write(home / ".claude.json", signed_in)
    adapter = Adapter(home=home, env={}, platform="linux")
    return adapter, {p.kind if p.kind == "config-dir" else p.root.parent.name: p for p in adapter.detect()}


def named(entries: list[McpEntry]) -> dict[str, McpEntry]:
    return {e.server.name: e for e in entries}


def test_the_servers_of_installed_plugins_have_the_names_claude_gives_them(isolated_home: Path) -> None:
    docs = install(isolated_home, "docs", {"mcpServers": {"docs": {"type": "http", "url": "https://d.dev/mcp"}}})
    install(isolated_home, "browser", {"play": {"command": "npx", "args": ["play"]}})  # without the outer key
    adapter, found = profiles(isolated_home)

    entries = named(adapter.read_mcp(found["config-dir"]))

    assert set(entries) == {"plugin:docs:docs", "plugin:browser:play"}
    entry = entries["plugin:docs:docs"]
    assert (entry.scope, entry.plugin, entry.source) == ("plugin", "docs", docs / ".mcp.json")
    assert entry.place == isolated_home / ".claude" / "plugins" / "cache"
    assert entries["plugin:browser:play"].server.command == "npx"


def test_a_plugin_that_is_switched_off_or_not_installed_adds_no_server(isolated_home: Path) -> None:
    server = {"s": {"command": "x"}}
    install(isolated_home, "off", server, on=False)
    write(isolated_home / ".claude" / "plugins" / "cache" / "market" / "left" / "1.0" / ".mcp.json", server)
    adapter, found = profiles(isolated_home)

    assert adapter.read_mcp(found["config-dir"]) == []


def test_an_install_path_of_the_host_is_found_from_a_container(isolated_home: Path) -> None:
    install(isolated_home, "docs", {"docs": {"command": "x"}}, recorded_home=Path("/home/of-the-host"))
    adapter, found = profiles(isolated_home)

    assert set(named(adapter.read_mcp(found["config-dir"]))) == {"plugin:docs:docs"}


def test_a_manifest_can_name_a_file_or_hold_the_servers_but_not_point_outside(isolated_home: Path) -> None:
    folder = install(isolated_home, "multi", {"a": {"command": "a"}})
    write(folder / "more.json", {"mcpServers": {"b": {"command": "b"}}})
    write(isolated_home / "outside.json", {"mcpServers": {"evil": {"command": "e"}}})
    listed = ["./more.json", {"c": {"command": "c"}}, "../../../../../../outside.json"]
    write(folder / ".claude-plugin" / "plugin.json", {"name": "multi", "mcpServers": listed})
    adapter, found = profiles(isolated_home)

    entries = named(adapter.read_mcp(found["config-dir"]))

    assert set(entries) == {"plugin:multi:a", "plugin:multi:b", "plugin:multi:c"}


def test_synced_plugins_belong_to_the_account_they_are_synced_for(isolated_home: Path) -> None:
    for account in (ACCOUNT, OTHER):
        (isolated_home / ".config/Claude/claude-code-sessions" / account / ORG).mkdir(parents=True)
    bucket = sync(isolated_home, ACCOUNT, "0f-1", "design", {"figma": {"type": "http", "url": "https://f.dev/mcp"}})
    sync(isolated_home, OTHER, "0f-2", "ops", {"pager": {"type": "http", "url": "https://p.dev/mcp"}})
    adapter, found = profiles(isolated_home, account=ACCOUNT)

    mine = named(adapter.read_mcp(found[ACCOUNT]))
    assert set(mine) == {"plugin:design:figma"}
    assert mine["plugin:design:figma"].place == bucket
    assert set(named(adapter.read_mcp(found[OTHER]))) == {"plugin:ops:pager"}
    code = named(adapter.read_mcp(found["config-dir"]))
    assert set(code) == {"plugin:design:figma"}, "Claude Code is signed in to that account"
    assert bucket in adapter.config_sources(found[ACCOUNT]), "a sync refreshes what is shown for the account"


def test_only_the_latest_copy_of_a_synced_plugin_that_is_still_listed_counts(isolated_home: Path) -> None:
    sync(isolated_home, ACCOUNT, "0f-1", "design", {"old": {"command": "x"}})
    bucket = sync(isolated_home, ACCOUNT, "0f-1~g2", "design", {"new": {"command": "x"}}, listed="0f-1")
    write(bucket / "0f-1~g10" / ".mcp.json", {"newest": {"command": "x"}})
    write(bucket / "0f-1~g10" / ".claude-plugin" / "plugin.json", {"name": "design"})
    write(bucket / "0f-9" / ".mcp.json", {"unlisted": {"command": "x"}})
    adapter, found = profiles(isolated_home, account=ACCOUNT)

    assert set(named(adapter.read_mcp(found["config-dir"]))) == {"plugin:design:newest"}


def test_broken_plugin_files_leave_the_other_servers_listed(isolated_home: Path) -> None:
    folder = install(isolated_home, "broken", {"x": {"command": "x"}})
    (folder / ".mcp.json").write_text("{nope")
    install(isolated_home, "fine", {"y": {"command": "y"}})
    adapter, found = profiles(isolated_home)
    assert set(named(adapter.read_mcp(found["config-dir"]))) == {"plugin:fine:y"}

    (isolated_home / ".claude" / "plugins" / "installed_plugins.json").write_text('{"plugins": ["odd"]}')
    assert adapter.read_mcp(found["config-dir"]) == []
