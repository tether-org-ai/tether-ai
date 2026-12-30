"""MCP servers and skills written for Cursor and the Cursor CLI (AC-9). Both read `~/.cursor/mcp.json` and
`~/.cursor/skills`, so those are one column; a file another agent owns is changed as that agent changes it."""

import json
import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, local_folder, signed_in_api
from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.cursor.adapter import Adapter as CursorAdapter
from tether.adapters.cursor_cli.adapter import Adapter as CursorCliAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.operations import WritePlan
from tether.engine.guards import PlanRefused

pytestmark = pytest.mark.usefixtures("gate_open")

SECRET = "planted-in-claude" * 2
CLAUDE = {
    "mcpServers": {
        "files": {"type": "stdio", "command": "npx", "args": ["-y", "files"], "env": {"API_KEY": SECRET}},
        "web": {"type": "http", "url": "https://web.example.com/mcp", "headers": {"X-Key": SECRET}},
        "events": {"type": "sse", "url": "https://events.example.com/sse"},
    }
}
MINE = '{\n  // kept\n  "mcpServers": {\n    "tracker": {"command": "tracker"}\n  },\n  "other": true\n}\n'
SKILL = "---\nname: review\ndescription: Review a change\nallowed-tools: Read\n---\nLook at the diff.\n"
CURSOR = ("cursor", "cursor-cli")


@pytest.fixture
def api(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("cursor/3.35.11", "cursor-cli/2.0.21")
    skill = home / ".claude" / "skills" / "review"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(SKILL)
    (home / ".claude.json").write_text(json.dumps(CLAUDE, indent=2))
    (home / ".cursor" / "mcp.json").write_text(MINE)
    (home / ".grok" / "config.toml").write_text('[mcp_servers.own]\ncommand = "own"\n')
    adapters: list[AgentAdapter] = [
        ClaudeAdapter(home=home, env={}, platform="linux"),
        CursorAdapter(home=home, env={}),
        CursorCliAdapter(home=home, env={}),
    ]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as made:
        made.services.settings.enable_writes = True
        yield made


def key_of(api: Api, table: str, agent: str, name: str) -> str:
    with api.services.index() as conn:
        row = conn.execute(f"SELECT key FROM {table} WHERE agent = ? AND name = ?", (agent, name)).fetchone()  # noqa: S608
    return str(row[0])


def server(api: Api, agent: str, name: str) -> str:
    return key_of(api, "mcp_entries", agent, name)


def profile_of(api: Api, agent: str) -> str:
    with api.services.index() as conn:
        return str(conn.execute("SELECT id FROM profiles WHERE agent = ?", (agent,)).fetchone()[0])


def scan(api: Api) -> None:
    """Read again what the test wrote, as if the person had written it a while ago."""
    for path in (api.home / ".cursor" / "mcp.json", api.home / ".grok" / "config.toml"):
        os.utime(path, (1_798_000_000, 1_798_000_000))
    scanner = api.services.new_scanner()
    try:
        scanner.scan_all()
    finally:
        scanner.conn.close()


def files(home: Path) -> dict[str, bytes | None]:
    return {str(p.relative_to(home)): p.read_bytes() if p.is_file() else None for p in home.rglob("*")}


def applied(api: Api, kind: str, **params: Any) -> tuple[WritePlan, Callable[[], None]]:
    """The plan once it is done, and its undo, which has to give back every byte."""
    scan(api)
    before = files(api.home)
    plan = api.services.writes.build(kind, params)
    assert files(api.home) == before
    done = api.services.writes.apply_now(plan)
    assert done.status == "applied", done.error

    def undo() -> None:
        api.services.writes.undo_now(done.id)
        assert files(api.home) == before

    return plan, undo


def servers(path: Path) -> dict[str, Any]:
    text = path.read_text().replace("// kept\n", "")
    found = json.loads(text)["mcpServers"]
    assert isinstance(found, dict)
    return found


@pytest.mark.parametrize("agent", CURSOR)
def test_claudes_servers_are_copied_into_cursors_one_file(api: Api, agent: str) -> None:
    mcp = api.home / ".cursor" / "mcp.json"
    keys = [server(api, "claude", name) for name in ("files", "web", "events")]

    plan, undo = applied(api, "mcp_copy", keys=keys, targets=[{"profile_id": profile_of(api, agent)}])

    assert [a.path for a in plan.actions] == [mcp]
    text = mcp.read_text()
    assert "// kept" in text, "comments stay"
    assert '"other": true' in text
    found = servers(mcp)
    assert found["tracker"] == {"command": "tracker"}
    assert found["files"] == {"type": "stdio", "command": "npx", "args": ["-y", "files"], "env": {"API_KEY": SECRET}}
    assert found["web"] == {"url": "https://web.example.com/mcp", "headers": {"X-Key": SECRET}}
    assert found["events"] == {"type": "sse", "url": "https://events.example.com/sse"}
    assert SECRET not in plan.model_dump_json(include={"preview", "warnings", "title"})
    matrix = api.client.get("/api/mcp").json()
    (column,) = [c for c in matrix["columns"] if c["path"].endswith(".cursor/mcp.json")]
    assert column["agents"] == list(CURSOR), "one column for the two"
    undo()


@pytest.mark.parametrize("agent", CURSOR)
def test_a_server_of_cursors_is_edited_and_deleted_in_its_file(api: Api, agent: str) -> None:
    mcp = api.home / ".cursor" / "mcp.json"

    _plan, undo = applied(api, "mcp_edit", key=server(api, agent, "tracker"), server={"args": ["--all"]})
    assert servers(mcp)["tracker"] == {"type": "stdio", "command": "tracker", "args": ["--all"]}
    undo()
    _plan, undo = applied(api, "mcp_delete", keys=[server(api, agent, "tracker")])
    assert "tracker" not in servers(mcp)
    undo()


def test_a_server_of_claudes_file_is_changed_as_claudes_whichever_key_names_it(api: Api) -> None:
    """The Cursor CLI reads `~/.claude.json` too, so one column holds keys of both."""
    state = api.home / ".claude.json"

    _plan, undo = applied(api, "mcp_delete", keys=[server(api, "cursor-cli", "files")])

    assert "files" not in json.loads(state.read_text())["mcpServers"]
    assert "files" not in servers(api.home / ".cursor" / "mcp.json")
    undo()


def test_deleting_from_cursors_file_leaves_claudes_server_of_the_same_name(api: Api) -> None:
    state = api.home / ".claude.json"
    state.write_text(json.dumps({"mcpServers": {"tracker": {"command": "claudes"}}}))
    scan(api)
    with api.services.index() as conn:
        (key,) = conn.execute(
            "SELECT key FROM mcp_entries WHERE agent = 'cursor-cli' AND name = 'tracker' AND source LIKE '%mcp.json'"
        ).fetchone()

    _plan, undo = applied(api, "mcp_delete", keys=[str(key)])

    assert "tracker" not in servers(api.home / ".cursor" / "mcp.json")
    assert "tracker" in json.loads(state.read_text())["mcpServers"]
    undo()


def test_the_clis_own_config_is_not_written(api: Api) -> None:
    scan(api)
    with pytest.raises(PlanRefused, match=r"config\.toml"):
        api.services.writes.build("mcp_delete", {"keys": [server(api, "cursor-cli", "own")]})
    copy = {"keys": [server(api, "claude", "files")], "targets": [{"profile_id": profile_of(api, "cursor-cli")}]}
    (api.home / ".grok" / "config.toml").write_text('[mcp_servers.files]\ncommand = "theirs"\n')
    scan(api)
    with pytest.raises(PlanRefused, match=r"config\.toml"):
        api.services.writes.build("mcp_copy", {**copy, "overwrite": True})


@pytest.mark.parametrize("agent", CURSOR)
def test_a_server_cannot_be_switched_off(api: Api, agent: str) -> None:
    scan(api)
    with pytest.raises(PlanRefused, match="Delete it"):
        api.services.writes.build("mcp_enable", {"keys": [server(api, agent, "tracker")], "enabled": False})


def test_a_project_server_goes_to_the_projects_cursor_folder(api: Api) -> None:
    project = Path(local_folder(api))
    opened = api.home / ".config" / "Cursor" / "User" / "workspaceStorage" / "opened"
    opened.mkdir(parents=True)  # a server is read back from the projects the app has opened
    (opened / "workspace.json").write_text(json.dumps({"folder": project.as_uri()}))
    target = {"profile_id": profile_of(api, "cursor"), "scope": "project", "project": str(project)}

    _plan, undo = applied(api, "mcp_copy", keys=[server(api, "claude", "web")], targets=[target])

    assert "web" in servers(project / ".cursor" / "mcp.json")
    undo()


@pytest.mark.parametrize("agent", CURSOR)
def test_a_skill_is_copied_and_deleted(api: Api, agent: str) -> None:
    mine = api.home / ".cursor" / "skills" / "review"
    target = {"profile_id": profile_of(api, agent)}

    plan, undo = applied(api, "skill_copy", keys=[key_of(api, "skills", "claude", "review")], targets=[target])

    assert (mine / "SKILL.md").read_text() == SKILL
    assert any("allowed-tools" in warning for warning in plan.warnings), "a field Cursor does not read is named"
    undo()
