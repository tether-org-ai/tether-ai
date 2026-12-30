"""The skills, MCP servers and accounts of the two Cursor adapters (task 23.2.5)."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from tether.adapters.cursor.adapter import Adapter as Desktop
from tether.adapters.cursor_cli.adapter import Adapter as Cli


@pytest.fixture
def home(fixture_home: Callable[..., Path]) -> Path:
    return fixture_home("cursor/3.35.11", "cursor-cli/2.0.21")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def skill(folder: Path) -> None:
    write(folder / "SKILL.md", f"---\nname: {folder.name}\ndescription: A probe\n---\n")


def servers(*names: str) -> str:
    return json.dumps({"mcpServers": {name: {"command": "true"} for name in names}})


def test_the_accounts_are_named(home: Path) -> None:
    (desktop,) = Desktop(home=home, env={}).detect()
    (cli,) = Cli(home=home, env={}).detect()

    assert desktop.account is not None
    assert (desktop.account.email, desktop.account.org_name) == ("person@example.com", "pro")
    assert cli.account is not None
    assert cli.account.model_dump(exclude_none=True) == {"account_uuid": "auth0|user_fixture"}


def test_both_apps_read_cursors_own_servers_and_the_cli_also_others(home: Path) -> None:
    write(home / ".claude.json", servers("from-claude"))
    project = home / "work"
    write(project / ".cursor" / "mcp.json", servers("of-the-project"))
    write(project / ".mcp.json", servers("shared-file"))
    (workspace,) = (home / ".config/Cursor/User/workspaceStorage").iterdir()
    write(workspace / "workspace.json", json.dumps({"folder": project.as_uri()}))
    meta = next((home / ".grok/agent-host/sessions").glob("*/meta.json"))
    write(meta, json.dumps(json.loads(meta.read_text()) | {"workspacePaths": [str(project)]}))
    desktop, cli = Desktop(home=home, env={}), Cli(home=home, env={})

    on_desktop = {(e.scope, e.server.name) for e in desktop.read_mcp(desktop.detect()[0])}
    in_cli = {(e.scope, e.server.name) for e in cli.read_mcp(cli.detect()[0])}

    users = {("user", "tracker"), ("user", "docs")}
    assert on_desktop == users | {("project", "of-the-project")}
    assert in_cli == users | {("user", "from-claude"), ("project", "of-the-project"), ("project", "shared-file")}


def test_a_server_the_cli_was_told_not_to_start_is_off(home: Path) -> None:
    path = home / ".grok" / "config.toml"
    path.write_text('disabled_mcp_servers = ["docs"]\n' + path.read_text())
    cli = Cli(home=home, env={})

    found = {(e.source.name, e.server.name): e.server for e in cli.read_mcp(cli.detect()[0])}

    assert found["config.toml", "tracker"].enabled
    assert not found["mcp.json", "docs"].enabled
    assert found["mcp.json", "docs"].transport == "http"
    assert found["mcp.json", "tracker"].env["TRACKER_KEY"].get_secret_value().startswith("planted")


def test_each_finds_its_skills(home: Path) -> None:
    skill(home / ".cursor" / "skills-cursor" / "built-in")
    skill(home / ".claude" / "skills" / "of-claude")
    skill(home / ".grok" / "skills" / "of-grok")
    skill(home / ".agents" / "skills" / "of-agents")
    desktop, cli = Desktop(home=home, env={}), Cli(home=home, env={})

    on_desktop = {(s.scope, s.name) for s in desktop.list_skills(desktop.detect()[0])}
    in_cli = {(s.scope, s.name) for s in cli.list_skills(cli.detect()[0])}

    shared = {("global", "release-notes"), ("global", "of-claude")}
    assert on_desktop == shared | {("system", "built-in")}
    assert in_cli == shared | {("global", "of-grok"), ("global", "of-agents")}
