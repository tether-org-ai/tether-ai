"""Sync groups (SDD 10.3, FR-SKL-07, FR-MCP-09): the drift of every place from the source, and one plan that fixes it,
with one undo. Claude Code is the source here; Codex and Antigravity are made like it."""

import json
import os
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, signed_in_api
from tether.adapters.antigravity.adapter import Adapter as AntigravityAdapter
from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.operations import WritePlan
from tether.domain.sync import SyncGroup, SyncKind
from tether.engine.guards import PlanRefused
from tether.infra import sync_store
from tether.services import sync_plans

pytestmark = pytest.mark.usefixtures("gate_open")

CLAUDE_KEY = "planted-of-claude" * 2
CODEX_KEY = "planted-of-codex-" * 2
CLAUDE, CODEX, ANTIGRAVITY = "claude:~/.claude", "codex:~/.codex", "antigravity:~/.gemini/antigravity"
PLACES = [CLAUDE, CODEX, ANTIGRAVITY]
SERVERS = {
    "files": {"type": "stdio", "command": "npx", "args": ["-y", "files"], "env": {"API_KEY": CLAUDE_KEY, "DEBUG": "1"}},
    "docs": {"type": "stdio", "command": "docs-server", "args": ["--token", CLAUDE_KEY]},
    "web": {"type": "http", "url": "https://web.example.com/mcp", "headers": {"X-Key": CLAUDE_KEY}},
}
CODEX_TOML = f"""# my codex config
model = "gpt-5"

[mcp_servers.files]
command = "old-files"  # keep the key
env = {{ API_KEY = "{CODEX_KEY}" }}

[mcp_servers.docs]
command = "docs-server"
args = ["--token", "{CODEX_KEY}"]

[mcp_servers.mine]
command = "mine"
"""
SKILL = "---\nname: review\ndescription: Review a change\n---\nLook at the diff.\n"


def write_skill(folder: Path, text: str) -> None:
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(text)


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    home = tmp_path / "home"
    for folder in (".claude", ".codex", ".gemini/antigravity/conversations", ".gemini/config"):
        (home / folder).mkdir(parents=True)
    (home / ".claude.json").write_text(json.dumps({"mcpServers": SERVERS}, indent=2))
    (home / ".codex" / "config.toml").write_text(CODEX_TOML)
    write_skill(home / ".claude" / "skills" / "review", SKILL)
    write_skill(home / ".claude" / "skills" / "notes", SKILL.replace("review", "notes"))
    write_skill(home / ".codex" / "skills" / "review", SKILL.replace("diff", "old diff"))
    write_skill(home / ".codex" / "skills" / "local", SKILL.replace("review", "local"))
    claude = ClaudeAdapter(home=home, env={}, platform="linux")
    codex, antigravity = CodexAdapter(home=home, env={}), AntigravityAdapter(home=home)
    adapters: list[AgentAdapter] = [claude, codex, antigravity]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as made:
        made.services.settings.enable_writes = True
        yield made


def saved(api: Api, kind: SyncKind, items: list[str], places: list[str] = PLACES, name: str = "core") -> SyncGroup:
    group = SyncGroup(kind=kind, name=name, items=items, profiles=places, source=places[0])
    sync_store.save(api.services.data.config_file, group)
    return group


def states(api: Api, group: SyncGroup) -> dict[str, dict[str, str]]:
    drift = sync_plans.drift(api.services.writes.context(), group)
    return {item: {place: cell.state for place, cell in row.items()} for item, row in drift.rows.items()}


def reason(api: Api, group: SyncGroup, item: str, place: str) -> str:
    return sync_plans.drift(api.services.writes.context(), group).rows[item][place].reason or ""


def files(home: Path) -> dict[str, bytes | None]:
    return {str(p.relative_to(home)): p.read_bytes() if p.is_file() else None for p in home.rglob("*")}


def applied(api: Api, kind: str, **params: Any) -> tuple[WritePlan, Any]:
    for path in (api.home / ".claude.json", api.home / ".codex" / "config.toml"):
        os.utime(path, (1_798_000_000, 1_798_000_000))
    before = files(api.home)
    plan = api.services.writes.build(kind, params)
    assert files(api.home) == before
    done = api.services.writes.apply_now(plan)
    assert done.status == "applied", done.error

    def undo() -> None:
        api.services.writes.undo_now(done.id)
        assert files(api.home) == before

    return plan, undo


def test_each_skill_is_the_same_differs_is_missing_or_cannot_be(api: Api) -> None:
    group = saved(api, "skills", ["review", "notes", "ghost"])

    assert states(api, group) == {
        "review": {CLAUDE: "source", CODEX: "differs", ANTIGRAVITY: "missing"},
        "notes": {CLAUDE: "source", CODEX: "missing", ANTIGRAVITY: "missing"},
        "ghost": {CLAUDE: "impossible", CODEX: "impossible", ANTIGRAVITY: "impossible"},
    }
    assert "does not have it" in reason(api, group, "ghost", CODEX)


def test_each_server_is_compared_without_its_secrets(api: Api) -> None:
    group = saved(api, "mcp", ["files", "docs", "web"])

    assert states(api, group) == {
        "files": {CLAUDE: "source", CODEX: "differs", ANTIGRAVITY: "missing"},
        "docs": {CLAUDE: "source", CODEX: "same", ANTIGRAVITY: "missing"},
        "web": {CLAUDE: "source", CODEX: "impossible", ANTIGRAVITY: "missing"},
    }, "docs differs only in the value of its token"
    assert "cannot run it" in reason(api, group, "web", CODEX)


def test_one_plan_fixes_the_skills_and_one_undo_takes_it_back(api: Api) -> None:
    group = saved(api, "skills", ["review", "notes"])

    plan, undo = applied(api, "skill_sync", group="core")

    for base in (".codex/skills", ".gemini/config/skills"):
        assert (api.home / base / "review" / "SKILL.md").read_text() == SKILL
        assert (api.home / base / "notes" / "SKILL.md").is_file()
    assert (api.home / ".codex" / "skills" / "local" / "SKILL.md").is_file(), "nothing is deleted"
    assert len(plan.preview) == 4
    assert states(api, group)["review"] == {CLAUDE: "source", CODEX: "same", ANTIGRAVITY: "same"}
    undo()


def test_one_plan_fixes_the_servers_and_a_place_keeps_its_secrets(api: Api) -> None:
    group = saved(api, "mcp", ["files", "docs", "web"])

    plan, undo = applied(api, "mcp_sync", group="core")

    text = (api.home / ".codex" / "config.toml").read_text()
    codex = tomllib.loads(text)["mcp_servers"]
    assert codex["files"] == {"command": "npx", "args": ["-y", "files"], "env": {"API_KEY": CODEX_KEY, "DEBUG": "1"}}
    assert codex["docs"]["args"] == ["--token", CODEX_KEY]
    assert "mine" in codex
    assert "web" not in codex
    assert "# keep the key" in text
    there = json.loads((api.home / ".gemini" / "config" / "mcp_config.json").read_text())["mcpServers"]
    assert there["files"]["env"] == {"API_KEY": CLAUDE_KEY, "DEBUG": "1"}, "it had none of its own"
    assert there["web"]["serverUrl"] == "https://web.example.com/mcp"
    shown = plan.model_dump_json(include={"preview", "warnings", "title"})
    assert CLAUDE_KEY not in shown
    assert CODEX_KEY not in shown
    assert any("web" in warning and "Codex" in warning for warning in plan.warnings)
    after = states(api, group)
    assert {state for row in after.values() for state in row.values()} == {"source", "same", "impossible"}
    undo()


def test_two_groups_are_fixed_by_one_plan_and_a_shared_file_is_written_once(api: Api) -> None:
    saved(api, "mcp", ["files"], name="one")
    saved(api, "mcp", ["files", "docs"], [CLAUDE, ANTIGRAVITY], name="two")

    plan, undo = applied(api, "mcp_sync")

    assert sorted(a.path.name for a in plan.actions) == ["config.toml", "mcp_config.json"]
    undo()


def test_nothing_to_fix_and_an_unknown_group_are_said(api: Api) -> None:
    saved(api, "mcp", ["docs"], [CLAUDE, CODEX])

    with pytest.raises(PlanRefused, match="Nothing differs"):
        api.services.writes.build("mcp_sync", {"group": "core"})
    with pytest.raises(PlanRefused, match="no MCP server group"):
        api.services.writes.build("mcp_sync", {"group": "gone"})
    with pytest.raises(PlanRefused, match="no skill group"):
        api.services.writes.build("skill_sync", {})


def test_a_place_that_is_not_here_is_said_and_left_alone(api: Api) -> None:
    group = saved(api, "skills", ["notes"], [CLAUDE, "codex:~/elsewhere", ANTIGRAVITY])

    assert states(api, group)["notes"]["codex:~/elsewhere"] == "impossible"
    assert "not on this computer" in reason(api, group, "notes", "codex:~/elsewhere")
    plan = api.services.writes.build("skill_sync", {"group": "core"})

    assert [a.path.name for a in plan.actions] == ["notes"]


def test_a_skill_that_comes_with_an_agent_cannot_be_synced(api: Api) -> None:
    write_skill(api.home / ".codex" / "skills" / ".system" / "built", SKILL.replace("review", "built"))
    group = saved(api, "skills", ["built"], [CODEX, CLAUDE])

    assert states(api, group)["built"] == {CODEX: "impossible", CLAUDE: "impossible"}
    assert "built in" in reason(api, group, "built", CLAUDE)
