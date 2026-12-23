"""Skills of plugins and built-in ones through the API: a column of their own, and view-only."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.adapters.claude.test_plugin_servers import ACCOUNT, ORG, install, sync
from tests.adapters.claude.test_plugin_skills import skill
from tests.api.conftest import Api, signed_in_api
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.registry import LoadedAdapter, Registry

pytestmark = pytest.mark.usefixtures("gate_open")


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    home = tmp_path / "home"
    skill(install(home, "docs", {}) / "skills" / "write", "write")
    skill(sync(home, ACCOUNT, "0f-1", "design", {}) / "0f-1" / "skills" / "critique", "critique")
    skill(home / ".claude" / "skills" / "own", "own")
    skill(home / ".codex" / "skills" / ".system" / "imagegen", "imagegen")
    (home / ".codex" / "config.toml").write_text('model = "gpt-5"\n')
    (home / ".config/Claude/claude-code-sessions" / ACCOUNT / ORG).mkdir(parents=True)
    signed_in = {"oauthAccount": {"accountUuid": ACCOUNT, "organizationUuid": ORG, "displayName": "Ann"}}
    (home / ".claude.json").write_text(json.dumps(signed_in))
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


def cell(api: Api, name: str) -> dict[str, Any]:
    matrix = api.client.get("/api/skills").json()
    cells = next(r["cells"] for r in matrix["rows"] if r["name"] == name)
    return next(c for c in cells.values() if c["key"])


def test_plugins_and_built_in_skills_have_their_own_columns(api: Api) -> None:
    matrix = api.client.get("/api/skills").json()

    labels = {c["label"]: c for c in matrix["columns"]}
    assert set(labels) == {"Claude · global", "Claude · plugins", "Claude · plugins · Ann", "Codex · built in"}
    assert len(labels["Claude · plugins · Ann"]["profile_ids"]) == 2, "Claude Code and Desktop share the account's"
    assert {r["name"] for r in matrix["rows"]} == {"own", "docs:write", "design:critique", "imagegen"}
    assert cell(api, "docs:write")["detail"]["plugin"] == "docs"
    assert "plugin" not in cell(api, "own")["detail"]


def test_a_plugin_skill_in_detail_names_its_plugin_and_has_its_text(api: Api) -> None:
    body = api.client.get(f"/api/skills/{cell(api, 'docs:write')['key']}").json()
    assert (body["scope"], body["plugin"]) == ("plugin", "docs")
    assert body["path"].endswith("/docs/1.0/skills/write")
    assert "Text" in body["skill_md"]
    assert api.client.get(f"/api/skills/{cell(api, 'own')['key']}").json()["plugin"] is None


@pytest.mark.parametrize(("name", "why"), [("docs:write", "docs plugin"), ("imagegen", "built into Codex")])
def test_a_plugin_or_built_in_skill_is_not_deleted_or_copied(api: Api, name: str, why: str) -> None:
    key = cell(api, name)["key"]
    profile = next(c for c in api.client.get("/api/skills").json()["columns"] if c["scope"] == "global")
    target = {"targets": [{"profile_id": profile["profile_ids"][0]}]}
    for kind, params in (("skill_delete", {}), ("skill_copy", target)):
        response = api.client.post(f"/api/plans/{kind}", json={"keys": [key], **params})
        assert response.status_code >= 400, kind
        assert response.json()["code"] == "UNSUPPORTED", kind
        assert why in response.json()["detail"], kind
