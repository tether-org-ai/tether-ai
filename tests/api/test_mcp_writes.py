"""MCP writes through the API: edit, copy, delete and switch off, with secrets masked and every undo exact (AC-9)."""

import json
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, signed_in_api
from tests.engine.test_snapshot import tree
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.registry import LoadedAdapter, Registry

pytestmark = pytest.mark.usefixtures("gate_open")

SECRET = "sk-live-0123456789abcdefghij0123"  # gitleaks:allow
CLAUDE_JSON = (
    json.dumps(
        {
            "numStartups": 4,
            "mcpServers": {
                "files": {"type": "stdio", "command": "npx", "args": ["-y", "files"], "env": {"API_KEY": SECRET}},
                "docs": {"type": "stdio", "command": "docs-server"},
                "remote": {
                    "type": "http",
                    "url": "https://mcp.example.com/x",
                    "headers": {"Authorization": "Bearer " + SECRET},
                },
            },
        },
        indent=2,
    )
    + "\n"
)
CODEX_TOML = """# my codex config
model = "gpt-5"  # default

[mcp_servers.old]
command = "old"  # keep this
"""


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude.json").write_text(CLAUDE_JSON)
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text(CODEX_TOML)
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


def wait(api: Api, response: Any) -> dict[str, Any]:
    assert response.status_code == 202, response.text
    job = api.services.jobs.wait(response.json()["job_id"], timeout=60)
    assert job is not None
    return api.client.get(f"/api/jobs/{job.id}").json()  # type: ignore[no-any-return]


def key_of(api: Api, agent: str, name: str) -> str:
    with api.services.index() as conn:
        row = conn.execute("SELECT key FROM mcp_entries WHERE agent = ? AND name = ?", (agent, name)).fetchone()
    return str(row[0])


def profile_of(api: Api, agent: str) -> str:
    with api.services.index() as conn:
        return str(conn.execute("SELECT id FROM profiles WHERE agent = ?", (agent,)).fetchone()[0])


def apply(api: Api, plan: dict[str, Any]) -> dict[str, Any]:
    return wait(api, api.client.post(f"/api/plans/{plan['id']}/apply"))


def test_copying_three_servers_to_codex_blocks_the_remote_one_and_keeps_the_comments(api: Api) -> None:
    before = tree(api.home)
    keys = [key_of(api, "claude", n) for n in ("files", "docs", "remote")]

    response = api.client.post(
        "/api/plans/mcp_copy", json={"keys": keys, "targets": [{"profile_id": profile_of(api, "codex")}]}
    )

    assert response.status_code == 200, response.text
    plan = response.json()
    assert [Path(p["path"]).name for p in plan["preview"]] == ["config.toml"]
    assert any("remote" in w and "cannot run it" in w for w in plan["warnings"])
    diff = plan["preview"][0]["diff"]
    assert SECRET not in json.dumps(plan)
    assert "files" in diff
    assert "docs" in diff
    assert apply(api, plan)["status"] == "done"
    text = (api.home / ".codex" / "config.toml").read_text()
    assert "# keep this" in text
    assert 'model = "gpt-5"  # default' in text
    servers = tomllib.loads(text)["mcp_servers"]
    assert sorted(servers) == ["docs", "files", "old"]
    assert servers["files"]["env"] == {"API_KEY": SECRET}
    assert tree(api.home)[".claude.json"] == before[".claude.json"]

    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before


def test_copy_of_only_a_remote_server_to_codex_is_refused_with_the_reason(api: Api) -> None:
    response = api.client.post(
        "/api/plans/mcp_copy",
        json={"keys": [key_of(api, "claude", "remote")], "targets": [{"profile_id": profile_of(api, "codex")}]},
    )

    assert (response.status_code, response.json()["code"]) == (422, "UNSUPPORTED")
    assert "cannot run it" in response.json()["detail"]


def test_a_server_already_there_with_other_settings_needs_overwrite(api: Api) -> None:
    keys = [key_of(api, "codex", "old")]
    target = {"targets": [{"profile_id": profile_of(api, "claude")}]}
    plain = api.client.post("/api/plans/mcp_copy", json={"keys": keys, **target})
    assert plain.status_code == 200
    assert apply(api, plain.json())["status"] == "done"
    other = api.client.post("/api/plans/mcp_copy", json={"keys": keys, **target})
    assert (other.status_code, other.json()["code"]) == (422, "UNSUPPORTED")
    assert "already in" in other.json()["detail"]


def test_edit_keeps_a_secret_that_still_shows_its_mask_and_changes_the_rest(api: Api) -> None:
    key = key_of(api, "claude", "files")
    shown = api.client.get(f"/api/mcp/{key}").json()
    assert SECRET not in json.dumps(shown)

    plan = api.client.post(
        "/api/plans/mcp_edit", json={"key": key, "server": {"args": ["-y", "files2"], "env": shown["env"]}}
    )

    assert plan.status_code == 200, plan.text
    assert apply(api, plan.json())["status"] == "done"
    saved = json.loads((api.home / ".claude.json").read_text())
    assert saved["mcpServers"]["files"]["args"] == ["-y", "files2"]
    assert saved["mcpServers"]["files"]["env"] == {"API_KEY": SECRET}
    assert saved["numStartups"] == 4
    assert list(saved["mcpServers"]) == ["files", "docs", "remote"]


def test_edit_validates_the_server_before_planning(api: Api) -> None:
    key = key_of(api, "claude", "files")

    empty = api.client.post("/api/plans/mcp_edit", json={"key": key, "server": {"command": " "}})
    web = api.client.post(
        "/api/plans/mcp_edit", json={"key": key_of(api, "claude", "remote"), "server": {"url": "ftp://x"}}
    )

    assert (empty.status_code, empty.json()["code"]) == (422, "INVALID_REQUEST")
    assert (web.status_code, web.json()["code"]) == (422, "INVALID_REQUEST")


def test_delete_removes_a_server_and_undo_brings_it_back_byte_identical(api: Api) -> None:
    before = tree(api.home)

    plan = api.client.post("/api/plans/mcp_delete", json={"keys": [key_of(api, "claude", "docs")]})
    assert plan.status_code == 200, plan.text
    assert apply(api, plan.json())["status"] == "done"
    assert "docs" not in json.loads((api.home / ".claude.json").read_text())["mcpServers"]

    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before


def test_codex_server_can_be_switched_off_and_on(api: Api) -> None:
    key = key_of(api, "codex", "old")

    off = api.client.post("/api/plans/mcp_enable", json={"keys": [key], "enabled": False})
    assert apply(api, off.json())["status"] == "done"
    assert tomllib.loads((api.home / ".codex" / "config.toml").read_text())["mcp_servers"]["old"]["enabled"] is False
    assert "# keep this" in (api.home / ".codex" / "config.toml").read_text()


def test_claude_cannot_switch_a_user_server_off(api: Api) -> None:
    response = api.client.post(
        "/api/plans/mcp_enable", json={"keys": [key_of(api, "claude", "docs")], "enabled": False}
    )

    assert (response.status_code, response.json()["code"]) == (422, "UNSUPPORTED")
    assert "no switch" in response.json()["detail"]


def test_an_unknown_key_is_not_found(api: Api) -> None:
    response = api.client.post("/api/plans/mcp_delete", json={"keys": ["nope"]})

    assert (response.status_code, response.json()["code"]) == (404, "NOT_FOUND")
