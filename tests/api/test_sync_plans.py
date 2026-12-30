"""Sync groups (SDD 10.3, FR-SKL-07, FR-MCP-09): the drift of every place from the source. Claude Code is the source
here; Codex and Antigravity are compared with it."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.api.conftest import Api, signed_in_api
from tether.adapters.antigravity.adapter import Adapter as AntigravityAdapter
from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.sync import SyncGroup, SyncKind
from tether.infra import sync_store
from tether.services import sync_plans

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


def test_a_place_that_is_not_here_is_said_and_left_alone(api: Api) -> None:
    group = saved(api, "skills", ["notes"], [CLAUDE, "codex:~/elsewhere", ANTIGRAVITY])

    assert states(api, group)["notes"]["codex:~/elsewhere"] == "impossible"
    assert "not on this computer" in reason(api, group, "notes", "codex:~/elsewhere")


def test_a_skill_that_comes_with_an_agent_cannot_be_synced(api: Api) -> None:
    write_skill(api.home / ".codex" / "skills" / ".system" / "built", SKILL.replace("review", "built"))
    group = saved(api, "skills", ["built"], [CODEX, CLAUDE])

    assert states(api, group)["built"] == {CODEX: "impossible", CLAUDE: "impossible"}
    assert "built in" in reason(api, group, "built", CLAUDE)
