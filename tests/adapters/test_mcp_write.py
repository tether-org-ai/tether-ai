"""Planning MCP changes for Claude and Codex: the right file, the right section, nothing else touched."""

import json
import tomllib
from pathlib import Path

import pytest
from pydantic import SecretStr

from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.sdk.mcp_write import McpChange, UnsupportedChange
from tether.domain.extensions import McpServer
from tether.domain.identity import Profile

CLAUDE_JSON = """{
  "numStartups": 3,
  "mcpServers": {
    "old": {"type": "stdio", "command": "old"}
  },
  "projects": {
    "/work/a": {"allowedTools": [], "mcpServers": {}}
  }
}
"""
CODEX_TOML = """# codex
model = "gpt-5"  # default

[mcp_servers.old]
command = "old"  # keep this comment

[projects."/work/a"]
trust_level = "trusted"
"""


def stdio(name: str = "new", **extra: object) -> McpServer:
    return McpServer(
        name=name,
        transport="stdio",
        command="npx",
        args=["-y", name],
        env={"TOKEN": SecretStr("s3cret-value")},
        **extra,  # type: ignore[arg-type]
    )


def remote(name: str = "web") -> McpServer:
    return McpServer(name=name, transport="http", url="https://example.com/mcp", headers={"X": SecretStr("h")})


@pytest.fixture
def claude(tmp_path: Path) -> tuple[ClaudeAdapter, Path, Path]:
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text("{}")
    (home / ".claude.json").write_text(CLAUDE_JSON)
    project = tmp_path / "work" / "a"
    project.mkdir(parents=True)
    adapter = ClaudeAdapter(home=home, env={}, platform="linux")
    return adapter, home, project


@pytest.fixture
def codex(tmp_path: Path) -> tuple[CodexAdapter, Path]:
    home = tmp_path / "home"
    root = home / ".codex"
    root.mkdir(parents=True)
    (root / "config.toml").write_text(CODEX_TOML)
    return CodexAdapter(home=home, env={}), root


def profile_of(adapter: ClaudeAdapter | CodexAdapter, kind: str = "config-dir") -> Profile:
    return next(p for p in adapter.detect() if p.kind == kind)


def test_claude_adds_a_user_server_in_the_state_file(claude: tuple[ClaudeAdapter, Path, Path]) -> None:
    adapter, home, _ = claude

    (action,) = adapter.plan_mcp(profile_of(adapter), [McpChange("user", None, "new", stdio())])

    assert (action.kind, action.path) == ("replace", home / ".claude.json")
    assert action.expected_hash is not None
    data = json.loads(action.content or b"")
    assert data["mcpServers"]["new"] == {
        "type": "stdio",
        "command": "npx",
        "args": ["-y", "new"],
        "env": {"TOKEN": "s3cret-value"},
    }
    assert data["mcpServers"]["old"] == {"type": "stdio", "command": "old"}
    assert data["projects"] == json.loads(CLAUDE_JSON)["projects"]


def test_claude_writes_a_remote_server_with_its_type_and_headers(claude: tuple[ClaudeAdapter, Path, Path]) -> None:
    adapter, _, _ = claude

    (action,) = adapter.plan_mcp(profile_of(adapter), [McpChange("user", None, "web", remote())])

    assert json.loads(action.content or b"")["mcpServers"]["web"] == {
        "type": "http",
        "url": "https://example.com/mcp",
        "headers": {"X": "h"},
    }


def test_claude_deletes_a_server(claude: tuple[ClaudeAdapter, Path, Path]) -> None:
    adapter, _, _ = claude

    (action,) = adapter.plan_mcp(profile_of(adapter), [McpChange("user", None, "old", None)])

    assert json.loads(action.content or b"")["mcpServers"] == {}


def test_claude_local_scope_goes_under_the_project(claude: tuple[ClaudeAdapter, Path, Path]) -> None:
    adapter, _, _ = claude

    (action,) = adapter.plan_mcp(profile_of(adapter), [McpChange("local", Path("/work/a"), "new", stdio())])

    assert "new" in json.loads(action.content or b"")["projects"]["/work/a"]["mcpServers"]


def test_claude_project_scope_creates_the_shared_file(claude: tuple[ClaudeAdapter, Path, Path]) -> None:
    adapter, _, project = claude

    (action,) = adapter.plan_mcp(profile_of(adapter), [McpChange("project", project, "new", stdio())])

    assert (action.kind, action.path) == ("create", project / ".mcp.json")
    assert json.loads(action.content or b"")["mcpServers"]["new"]["command"] == "npx"


def test_claude_switches_a_shared_server_off_in_the_project_state(claude: tuple[ClaudeAdapter, Path, Path]) -> None:
    adapter, home, project = claude
    (project / ".mcp.json").write_text('{"mcpServers": {"s": {"command": "c"}}}\n')

    actions = adapter.plan_mcp(
        profile_of(adapter),
        [McpChange("project", project, "s", McpServer(name="s", transport="stdio", command="c", enabled=False))],
    )

    state = next(a for a in actions if a.path == home / ".claude.json")
    assert json.loads(state.content or b"")["projects"][str(project)]["disabledMcpjsonServers"] == ["s"]


def test_claude_has_no_switch_for_a_user_server(claude: tuple[ClaudeAdapter, Path, Path]) -> None:
    adapter, _, _ = claude

    with pytest.raises(UnsupportedChange, match="no switch"):
        adapter.plan_mcp(
            profile_of(adapter),
            [McpChange("user", None, "old", McpServer(name="old", transport="stdio", command="old", enabled=False))],
        )


def test_several_changes_to_one_file_become_one_action(claude: tuple[ClaudeAdapter, Path, Path]) -> None:
    adapter, _, _ = claude

    (action,) = adapter.plan_mcp(
        profile_of(adapter),
        [
            McpChange("user", None, "a", stdio("a")),
            McpChange("user", None, "b", stdio("b")),
            McpChange("user", None, "old", None),
        ],
    )

    assert list(json.loads(action.content or b"")["mcpServers"]) == ["a", "b"]


def test_codex_adds_a_server_and_keeps_comments(codex: tuple[CodexAdapter, Path]) -> None:
    adapter, root = codex

    (action,) = adapter.plan_mcp(profile_of(adapter), [McpChange("user", None, "new", stdio())])

    text = (action.content or b"").decode()
    assert action.path == root / "config.toml"
    assert "# keep this comment" in text
    assert 'model = "gpt-5"  # default' in text
    assert tomllib.loads(text)["mcp_servers"]["new"] == {
        "command": "npx",
        "args": ["-y", "new"],
        "env": {"TOKEN": "s3cret-value"},
    }
    assert tomllib.loads(text)["projects"] == {"/work/a": {"trust_level": "trusted"}}


def test_codex_switches_a_server_off_with_enabled_false(codex: tuple[CodexAdapter, Path]) -> None:
    adapter, _ = codex

    (action,) = adapter.plan_mcp(
        profile_of(adapter),
        [McpChange("user", None, "old", McpServer(name="old", transport="stdio", command="old", enabled=False))],
    )

    text = (action.content or b"").decode()
    assert tomllib.loads(text)["mcp_servers"]["old"] == {"command": "old", "enabled": False}
    assert "# keep this comment" in text


def test_codex_deletes_a_server(codex: tuple[CodexAdapter, Path]) -> None:
    adapter, _ = codex

    (action,) = adapter.plan_mcp(profile_of(adapter), [McpChange("user", None, "old", None)])

    assert "mcp_servers" not in tomllib.loads((action.content or b"").decode())


def test_each_agent_names_the_transports_it_can_run() -> None:
    assert ClaudeAdapter.mcp_transports >= {"stdio", "http", "sse"}
    assert CodexAdapter.mcp_transports == {"stdio"}
