"""Plugin MCP servers through the API: a column of their own, view-only, and copied under their plain name."""

import json
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.adapters.claude.test_plugin_servers import ACCOUNT, ORG, install, sync
from tests.api.conftest import Api, signed_in_api
from tests.api.test_mcp_writes import key_of, profile_of, wait
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.registry import LoadedAdapter, Registry

pytestmark = pytest.mark.usefixtures("gate_open")


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    home = tmp_path / "home"
    install(home, "docs", {"docs": {"command": "npx", "args": ["docs"]}, "my docs": {"command": "x"}})
    install(home, "tied", {"tied": {"command": "node", "args": ["${CLAUDE_PLUGIN_ROOT}/server.js"]}})
    sync(home, ACCOUNT, "0f-1", "design", {"docs": {"command": "npx", "args": ["design-docs"]}})
    (home / ".config/Claude/claude-code-sessions" / ACCOUNT / ORG).mkdir(parents=True)
    signed_in = {"oauthAccount": {"accountUuid": ACCOUNT, "organizationUuid": ORG, "displayName": "Ann"}}
    (home / ".claude.json").write_text(json.dumps({**signed_in, "mcpServers": {"own": {"command": "own"}}}))
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-5"\n')
    claude, codex = ClaudeAdapter(home=home, env={}, platform="linux"), CodexAdapter(home=home, env={})
    registry = Registry(
        adapters={
            "claude": LoadedAdapter("claude", claude, set(claude.capabilities)),
            "codex": LoadedAdapter("codex", codex, set(codex.capabilities)),
        }
    )
    with signed_in_api(registry, tmp_path, home) as made:
        made.services.settings.enable_writes = True
        yield made


def plan(api: Api, kind: str, params: dict[str, Any]) -> Any:
    return api.client.post(f"/api/plans/{kind}", json=params)


def test_plugins_have_a_column_each_place_and_name_their_account(api: Api) -> None:
    matrix = api.client.get("/api/mcp").json()

    labels = {c["label"]: c for c in matrix["columns"]}
    assert set(labels) == {"Claude · user", "Claude · plugins", "Claude · plugins · Ann"}
    assert labels["Claude · plugins"]["path"].endswith("/.claude/plugins/cache")
    assert len(labels["Claude · plugins · Ann"]["profile_ids"]) == 2, "Claude Code and Desktop share the account's"
    rows = {r["name"]: r["cells"] for r in matrix["rows"]}
    assert set(rows) == {"own", "plugin:docs:docs", "plugin:docs:my docs", "plugin:tied:tied", "plugin:design:docs"}
    assert rows["plugin:docs:docs"][labels["Claude · plugins"]["id"]]["detail"]["plugin"] == "docs"


def test_a_plugin_server_in_detail_names_its_plugin(api: Api) -> None:
    body = api.client.get(f"/api/mcp/{key_of(api, 'claude', 'plugin:docs:docs')}").json()
    assert (body["scope"], body["plugin"]) == ("plugin", "docs")
    assert body["source"].endswith("/docs/1.0/.mcp.json")
    assert api.client.get(f"/api/mcp/{key_of(api, 'claude', 'own')}").json()["plugin"] is None


def test_a_plugin_server_cannot_be_edited_switched_or_deleted(api: Api) -> None:
    key = key_of(api, "claude", "plugin:docs:docs")
    for kind, params in (
        ("mcp_edit", {"key": key, "server": {"command": "y"}}),
        ("mcp_enable", {"keys": [key], "enabled": False}),
        ("mcp_delete", {"keys": [key]}),
    ):
        response = plan(api, kind, params)
        assert response.status_code >= 400, kind
        assert response.json()["code"] == "UNSUPPORTED", kind
        assert "docs plugin" in response.json()["detail"], kind


def test_a_plugin_server_is_copied_under_its_plain_name(api: Api) -> None:
    key = key_of(api, "claude", "plugin:docs:docs")
    made = plan(api, "mcp_copy", {"keys": [key], "targets": [{"profile_id": profile_of(api, "codex")}]})
    assert made.status_code in (200, 201), made.text

    config = api.home / ".codex" / "config.toml"
    [item] = made.json()["preview"]
    assert "docs" in item["diff"]
    assert "plugin:" not in item["diff"]
    assert "docs" not in config.read_text(), "nothing is written before it is applied"


def test_a_copied_plugin_server_is_written_and_reads_back(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api.services.writes, "_live", lambda guard: _quiet())
    key = key_of(api, "claude", "plugin:docs:docs")
    made = plan(api, "mcp_copy", {"keys": [key], "targets": [{"profile_id": profile_of(api, "codex")}]}).json()
    job = wait(api, api.client.post(f"/api/plans/{made['id']}/apply"))
    assert job["status"] == "done", job
    servers = tomllib.loads((api.home / ".codex" / "config.toml").read_text())["mcp_servers"]
    assert servers == {"docs": {"command": "npx", "args": ["docs"]}}


def test_a_server_that_runs_from_its_plugins_folder_is_not_copied(api: Api) -> None:
    target = {"targets": [{"profile_id": profile_of(api, "codex")}]}
    response = plan(api, "mcp_copy", {"keys": [key_of(api, "claude", "plugin:tied:tied")], **target})
    assert response.json()["code"] == "UNSUPPORTED"
    assert "plugin's own folder" in response.json()["detail"]


def _quiet() -> Any:
    from tether.domain.operations import LiveStatus

    return LiveStatus(live=False)
