"""MCP servers and skills written for Antigravity and `agy` (AC-9). Both read `~/.gemini/config`, so those are one
column."""

import json
import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, local_folder, signed_in_api
from tether.adapters.antigravity.adapter import Adapter as AntigravityAdapter
from tether.adapters.antigravity_cli.adapter import Adapter as AntigravityCliAdapter
from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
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
SKILL = "---\nname: review\ndescription: Review a change\nallowed-tools: Read\n---\nLook at the diff.\n"
BOTH = ("antigravity", "antigravity-cli")


@pytest.fixture
def api(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("antigravity/2.39.0", "antigravity-cli/1.5.30")
    skill = home / ".claude" / "skills" / "review"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(SKILL)
    (home / ".claude.json").write_text(json.dumps(CLAUDE, indent=2))
    adapters: list[AgentAdapter] = [
        ClaudeAdapter(home=home, env={}, platform="linux"),
        AntigravityAdapter(home=home),
        AntigravityCliAdapter(home=home),
    ]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as made:
        made.services.settings.enable_writes = True
        yield made


def config(api: Api) -> Path:
    return api.home / ".gemini" / "config" / "mcp_config.json"


def servers(api: Api) -> dict[str, Any]:
    found = json.loads(config(api).read_text())["mcpServers"]
    assert isinstance(found, dict)
    return found


def key_of(api: Api, table: str, agent: str, name: str) -> str:
    with api.services.index() as conn:
        row = conn.execute(f"SELECT key FROM {table} WHERE agent = ? AND name = ?", (agent, name)).fetchone()  # noqa: S608
    return str(row[0])


def profile_of(api: Api, agent: str) -> str:
    with api.services.index() as conn:
        return str(conn.execute("SELECT id FROM profiles WHERE agent = ?", (agent,)).fetchone()[0])


def scan(api: Api) -> None:
    """Read again what is there, as if the person had written it a while ago."""
    os.utime(config(api), (1_798_000_000, 1_798_000_000))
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


@pytest.mark.parametrize("agent", BOTH)
def test_claudes_servers_are_copied_into_the_one_file_both_read(api: Api, agent: str) -> None:
    scan(api)
    keys = [key_of(api, "mcp_entries", "claude", name) for name in ("files", "web", "events")]
    before = servers(api)

    plan, undo = applied(api, "mcp_copy", keys=keys, targets=[{"profile_id": profile_of(api, agent)}])

    assert [a.path for a in plan.actions] == [config(api)]
    found = servers(api)
    assert found["files"] == {"command": "npx", "args": ["-y", "files"], "env": {"API_KEY": SECRET}}
    assert found["web"] == {"serverUrl": "https://web.example.com/mcp", "headers": {"X-Key": SECRET}}
    assert "events" not in found, "the older SSE is refused by both programs"
    assert any("events" in warning for warning in plan.warnings)
    assert {name: found[name] for name in before} == before
    assert SECRET not in plan.model_dump_json(include={"preview", "warnings", "title"})
    matrix = api.client.get("/api/mcp").json()
    (column,) = [c for c in matrix["columns"] if c["path"].endswith("config/mcp_config.json")]
    assert column["agents"] == list(BOTH), "one column for the two"
    undo()


@pytest.mark.parametrize("agent", BOTH)
def test_a_server_is_switched_off_on_again_and_deleted(api: Api, agent: str) -> None:
    scan(api)
    key = key_of(api, "mcp_entries", agent, "docs")
    was = servers(api)["docs"]

    _plan, undo = applied(api, "mcp_enable", keys=[key], enabled=False)
    assert servers(api)["docs"] == was | {"disabled": True}
    undo()
    config(api).write_text(json.dumps({"mcpServers": {"docs": was | {"disabled": True}}}, indent=2))
    _plan, undo = applied(api, "mcp_enable", keys=[key], enabled=True)
    assert servers(api)["docs"] == was
    undo()
    _plan, undo = applied(api, "mcp_delete", keys=[key])
    assert "docs" not in servers(api)
    undo()


def test_a_project_server_is_refused(api: Api) -> None:
    scan(api)
    target = {"profile_id": profile_of(api, "antigravity"), "scope": "project", "project": local_folder(api)}
    key = key_of(api, "mcp_entries", "claude", "files")

    with pytest.raises(PlanRefused, match=r"one mcp_config\.json"):
        api.services.writes.build("mcp_copy", {"keys": [key], "targets": [target]})


@pytest.mark.parametrize("agent", BOTH)
def test_a_skill_is_copied_into_the_shared_folder(api: Api, agent: str) -> None:
    mine = api.home / ".gemini" / "config" / "skills" / "review"
    target = {"profile_id": profile_of(api, agent)}

    plan, undo = applied(api, "skill_copy", keys=[key_of(api, "skills", "claude", "review")], targets=[target])

    assert (mine / "SKILL.md").read_text() == SKILL
    assert any("allowed-tools" in warning for warning in plan.warnings), "a field it does not read is named"
    (column,) = [c for c in api.client.get("/api/skills").json()["columns"] if c["path"].endswith("config/skills")]
    assert column["agents"] == list(BOTH)
    undo()


def test_a_project_skill_goes_to_the_projects_agents_folder(api: Api) -> None:
    project = Path(local_folder(api))
    target = {"profile_id": profile_of(api, "antigravity"), "scope": "project", "project": str(project)}

    _plan, undo = applied(api, "skill_copy", keys=[key_of(api, "skills", "claude", "review")], targets=[target])

    assert (project / ".agents" / "skills" / "review" / "SKILL.md").read_text() == SKILL
    undo()
