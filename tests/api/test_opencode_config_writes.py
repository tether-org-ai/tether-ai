"""MCP servers and skills written for OpenCode (AC-9): its comments and other settings stay, and every undo is exact."""

import json
import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, signed_in_api
from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.opencode.adapter import Adapter as OpenCodeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.adapters.sdk import jsonc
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
SKILL = "---\nname: review\ndescription: Review a change\nallowed-tools: Read\n---\nLook at the diff.\n"


@pytest.fixture
def api(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("opencode/2.5.1")
    skill = home / ".claude" / "skills" / "review"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(SKILL)
    (home / ".claude.json").write_text(json.dumps(CLAUDE, indent=2))
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "x"\n')
    adapters: list[AgentAdapter] = [
        ClaudeAdapter(home=home, env={}, platform="linux"),
        CodexAdapter(home=home, env={}),
        OpenCodeAdapter(home=home, env={}),
    ]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as made:
        made.services.settings.enable_writes = True
        yield made


@pytest.fixture
def config(api: Api) -> Path:
    return api.home / ".config" / "opencode" / "opencode.jsonc"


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
    for path in (api.home / ".config" / "opencode").glob("opencode.json*"):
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
    found = jsonc.load(path)["mcp"]["servers"]
    assert isinstance(found, dict)
    return found


def test_claudes_servers_are_copied_and_the_one_opencode_cannot_run_is_named(api: Api, config: Path) -> None:
    before = config.read_text()
    keys = [server(api, "claude", name) for name in ("files", "web", "events")]

    plan, undo = applied(api, "mcp_copy", keys=keys, targets=[{"profile_id": profile_of(api, "opencode")}])

    after = config.read_text()
    assert "// servers of every project" in after
    assert after.startswith(before[: before.index('"disabled": true')])
    assert jsonc.load(config)["$schema"]
    assert servers(config)["files"] == {
        "type": "local",
        "command": ["npx", "-y", "files"],
        "environment": {"API_KEY": SECRET},
    }
    assert servers(config)["web"] == {
        "type": "remote",
        "url": "https://web.example.com/mcp",
        "headers": {"X-Key": SECRET},
    }
    assert "events" not in servers(config)
    assert any("events" in w and "OpenCode cannot run it" in w for w in plan.warnings)
    assert SECRET not in json.dumps([p.model_dump(mode="json") for p in plan.preview])
    undo()


def test_opencodes_servers_are_copied_to_the_other_agents(api: Api) -> None:
    key = server(api, "opencode", "docs")
    targets = [{"profile_id": profile_of(api, agent)} for agent in ("claude", "codex")]

    _plan, undo = applied(api, "mcp_copy", keys=[key], targets=targets)

    there = json.loads((api.home / ".claude.json").read_text())["mcpServers"]["docs"]
    assert there == {
        "type": "stdio",
        "command": "npx",
        "args": ["-y", "@example/docs-mcp"],
        "env": {"DOCS_TOKEN": "planted" * 3},
    }
    assert "[mcp_servers.docs]" in (api.home / ".codex" / "config.toml").read_text()
    undo()


def test_a_server_is_switched_off_and_on_edited_and_deleted(api: Api, config: Path) -> None:
    key = server(api, "opencode", "docs")

    _plan, undo = applied(api, "mcp_enable", keys=[key], enabled=False)
    assert servers(config)["docs"]["disabled"] is True
    undo()
    _plan, undo = applied(api, "mcp_enable", keys=[server(api, "opencode", "tickets")], enabled=True)
    assert "disabled" not in servers(config)["tickets"]
    undo()
    _plan, undo = applied(api, "mcp_edit", key=key, server={"args": ["-y", "other"]})
    assert servers(config)["docs"] == {
        "type": "local",
        "command": ["npx", "-y", "other"],
        "environment": {"DOCS_TOKEN": "planted" * 3},
    }
    undo()
    _plan, undo = applied(api, "mcp_edit", key=key, server={"name": "manual"})
    assert set(servers(config)) == {"manual", "tickets"}
    undo()
    _plan, undo = applied(api, "mcp_delete", keys=[key])
    assert set(servers(config)) == {"tickets"}
    assert "// servers of every project" in config.read_text()
    undo()


def test_a_server_in_the_older_shape_keeps_that_shape(api: Api, config: Path) -> None:
    config.write_text(
        '{\n  "mcp": {\n    "docs": { "type": "local", "command": ["docs"] }, // mine\n    "timeout": 5\n  }\n}\n'
    )
    scan(api)

    _plan, undo = applied(api, "mcp_enable", keys=[server(api, "opencode", "docs")], enabled=False)

    assert jsonc.load(config)["mcp"] == {
        "docs": {"type": "local", "command": ["docs"], "enabled": False},
        "timeout": 5,
    }
    assert "// mine" in config.read_text()
    undo()


def test_a_server_in_both_files_goes_from_both(api: Api, config: Path) -> None:
    """OpenCode reads `opencode.json` and then `opencode.jsonc`: one left behind would come back."""
    other = config.with_suffix(".json")
    other.write_text(json.dumps({"mcp": {"servers": {"docs": {"type": "local", "command": ["old"]}}}, "theme": "x"}))
    scan(api)

    _plan, undo = applied(api, "mcp_delete", keys=[server(api, "opencode", "docs")])

    assert set(servers(config)) == {"tickets"}
    assert json.loads(other.read_text()) == {"mcp": {"servers": {}}, "theme": "x"}
    undo()


def test_without_a_settings_file_one_is_made(api: Api, config: Path) -> None:
    config.unlink()
    targets = [{"profile_id": profile_of(api, "opencode")}]

    _plan, undo = applied(api, "mcp_copy", keys=[server(api, "claude", "files")], targets=targets)

    assert set(servers(config.with_suffix(".json"))) == {"files"}
    undo()


def test_a_project_server_goes_in_the_projects_own_file(api: Api, tmp_path: Path) -> None:
    project = tmp_path / "work"
    project.mkdir()
    with closing(sqlite3.connect(api.home / ".local/share/opencode/opencode.db")) as db:
        db.execute(
            "INSERT INTO project (id, worktree, time_created, time_updated, sandboxes) VALUES ('p', ?, 1, 1, '[]')",
            (str(project),),
        )
        db.commit()
    key = server(api, "claude", "files")
    target = {"profile_id": profile_of(api, "opencode"), "scope": "project", "project": str(project)}

    _plan, undo = applied(api, "mcp_copy", keys=[key], targets=[target])

    assert set(servers(project / "opencode.json")) == {"files"}
    undo()
    assert list(project.iterdir()) == []
    with pytest.raises(PlanRefused, match="user servers and project servers only"):
        api.services.writes.build("mcp_copy", {"keys": [key], "targets": [{**target, "scope": "local"}]})


# --- skills --------------------------------------------------------------------------------------


def test_a_skill_is_copied_to_opencodes_own_folder(api: Api) -> None:
    key = key_of(api, "skills", "claude", "review")
    targets = [{"profile_id": profile_of(api, "opencode")}]

    plan, undo = applied(api, "skill_copy", keys=[key], targets=targets)

    assert (api.home / ".config/opencode/skills/review/SKILL.md").read_text() == SKILL
    assert any("OpenCode does not read `allowed-tools`" in w for w in plan.warnings)
    undo()


def test_opencodes_own_skill_is_deleted(api: Api) -> None:
    plan, undo = applied(api, "skill_delete", keys=[key_of(api, "skills", "opencode", "release-notes")])

    assert not (api.home / ".config/opencode/skills/release-notes").exists()
    assert plan.warnings == []
    undo()


def test_deleting_a_skill_two_agents_share_says_so(api: Api) -> None:
    keys = [key_of(api, "skills", agent, "review") for agent in ("opencode", "claude")]

    alone, undo = applied(api, "skill_delete", keys=keys[:1])
    assert any("Claude" in w and "goes there too" in w for w in alone.warnings)
    with api.services.index() as conn:
        assert conn.execute("SELECT count(*) FROM skills WHERE name = 'review'").fetchone()[0] == 0
    undo()
    both, undo = applied(api, "skill_delete", keys=keys)
    assert len(both.actions) == 1
    undo()
