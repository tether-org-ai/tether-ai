"""The agents together behind the API (tasks 10.2.6, 22.2.5 and 23.2.5): one list, filters by agent, one
matrix for each kind."""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, signed_in_api
from tether.adapters.antigravity.adapter import Adapter as AntigravityAdapter
from tether.adapters.antigravity_cli.adapter import Adapter as AntigravityCliAdapter
from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.cursor.adapter import Adapter as CursorAdapter
from tether.adapters.cursor_cli.adapter import Adapter as CursorCliAdapter
from tether.adapters.opencode.adapter import Adapter as OpenCodeAdapter
from tether.adapters.registry import LoadedAdapter, Registry


@pytest.fixture
def both(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("claude/2.1.339", "codex/0.177.4")
    adapters: list[AgentAdapter] = [ClaudeAdapter(home=home, env={}, platform="linux"), CodexAdapter(home=home, env={})]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as api:
        yield api


@pytest.fixture
def three(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("claude/2.1.339", "codex/0.177.4", "opencode/2.5.1")
    adapters: list[AgentAdapter] = [
        ClaudeAdapter(home=home, env={}, platform="linux"),
        CodexAdapter(home=home, env={}),
        OpenCodeAdapter(home=home, env={}),
    ]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as api:
        yield api


def get(api: Api, path: str, **params: str) -> Any:
    response = api.client.get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_one_list_holds_both_agents_and_filters_by_agent(both: Api) -> None:
    everything = get(both, "/api/sessions")
    codex = get(both, "/api/sessions", agent="codex")

    assert everything["total"] == 7, "the archived session is left out"
    assert codex["total"] == 2
    assert {s["agent"] for s in codex["items"]} == {"codex"}
    assert {f["value"]: f["count"] for f in get(both, "/api/sessions/facets")["agents"]} == {"claude": 5, "codex": 2}


def test_a_codex_session_opens_with_its_messages_and_resume_command(both: Api) -> None:
    key = get(both, "/api/sessions", agent="codex")["items"][0]["key"]

    detail = get(both, f"/api/sessions/{key}")
    messages = get(both, f"/api/sessions/{key}/messages")

    assert detail["resume_command"].startswith("codex resume ")
    assert messages["items"][0]["role"] == "user"


def test_a_codex_message_is_found_by_search(both: Api) -> None:
    key = get(both, "/api/sessions", agent="codex")["items"][0]["key"]
    text = get(both, f"/api/sessions/{key}/messages")["items"][0]["blocks"][0]["text"]
    word = max(text.split(), key=len).strip(".,:;!?()<>")

    hits = get(both, "/api/search", q=word)

    assert key in {result["session"]["key"] for result in hits["results"]}


def test_the_accounts_and_matrices_have_a_codex_column(both: Api) -> None:
    accounts = {a["id"]: a for a in get(both, "/api/accounts")["accounts"]}
    skills = get(both, "/api/skills")
    servers = get(both, "/api/mcp")

    assert accounts["codex:~/.codex"]["sessions"] == 2
    assert "release-notes" in str(skills)
    assert "codex:~/.codex" in str(skills["columns"])
    assert "docs" in {row["name"] for row in servers["rows"]}
    assert "fixture-not-a-real-key" not in str(servers)


# --- with OpenCode ------------------------------------------------------------------------------


def test_opencode_sessions_are_in_the_same_list(three: Api) -> None:
    counts = {f["value"]: f["count"] for f in get(three, "/api/sessions/facets")["agents"]}
    items = get(three, "/api/sessions", agent="opencode", archived="true")["items"]

    assert counts == {"claude": 5, "codex": 2, "opencode": 13}, "the archived ones are left out"
    assert len(items) == 14
    assert {s["agent_name"] for s in items} == {"OpenCode"}


def test_an_opencode_session_opens_exports_and_is_found(three: Api) -> None:
    detail = messages = None
    for item in get(three, "/api/sessions", agent="opencode")["items"]:
        detail = get(three, f"/api/sessions/{item['key']}")
        messages = get(three, f"/api/sessions/{item['key']}/messages")["items"]
        if any(b["type"] == "tool_call" for m in messages for b in m["blocks"]):
            break
    assert detail
    assert messages
    assert detail["resume_command"].startswith("opencode --session ses_")
    prompt = messages[0]["blocks"][0]["text"]

    exported = three.client.get(f"/api/sessions/{detail['key']}/export", params={"format": "md"})
    hits = get(three, "/api/search", q=max(prompt.split(), key=len).strip(".,:;!?()<>`'\""))

    assert prompt.strip() in exported.text
    assert detail["key"] in {result["session"]["key"] for result in hits["results"]}


def test_opencode_has_its_columns_in_both_matrices(three: Api) -> None:
    skills, servers = get(three, "/api/skills"), get(three, "/api/mcp")

    def column(matrix: Any, end: str) -> str:
        return next(str(c["id"]) for c in matrix["columns"] if c["path"].endswith(end) and "opencode" in c["agents"])

    rows = {row["name"]: row["cells"] for row in servers["rows"]}
    here = column(servers, "/.config/opencode/opencode.jsonc")
    assert {name for name, cells in rows.items() if cells[here]["state"] != "absent"} == {"docs", "tickets"}
    skill = next(r for r in skills["rows"] if r["name"] == "release-notes")
    assert skill["cells"][column(skills, "/.config/opencode/skills")]["state"] != "absent"
    assert "planted" not in str(servers)


# --- with Cursor --------------------------------------------------------------------------------


@pytest.fixture
def cursors(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("cursor/3.35.11", "cursor-cli/2.0.21")
    adapters: list[AgentAdapter] = [CursorAdapter(home=home, env={}), CursorCliAdapter(home=home, env={})]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as api:
        yield api


def test_cursor_and_its_cli_share_the_columns_they_both_read(cursors: Api) -> None:
    counts = {f["value"]: f["count"] for f in get(cursors, "/api/sessions/facets")["agents"]}
    both = ["cursor", "cursor-cli"]

    assert counts == {"cursor": 4, "cursor-cli": 6}, "the archived ones are left out"
    for matrix, end in (("/api/mcp", ".cursor/mcp.json"), ("/api/skills", ".cursor/skills")):
        (column,) = [c for c in get(cursors, matrix)["columns"] if c["path"].endswith(end)]
        assert column["agents"] == both
        assert column["label"].startswith("Cursor + Cursor CLI")


@pytest.fixture
def antigravity(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("claude/2.1.339", "antigravity/2.39.0", "antigravity-cli/1.5.30")
    adapters: list[AgentAdapter] = [
        ClaudeAdapter(home=home, env={}, platform="linux"),
        AntigravityAdapter(home=home),
        AntigravityCliAdapter(home=home),
    ]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as api:
        yield api


def test_antigravity_and_agy_are_read(antigravity: Api) -> None:
    counts = {f["value"]: f["count"] for f in get(antigravity, "/api/sessions/facets")["agents"]}
    listed = get(antigravity, "/api/sessions", agent="antigravity")["items"]
    by_title = {s["title"]: s for s in listed}

    assert counts == {"claude": 5, "antigravity": 2, "antigravity-cli": 1}, "the archived one is left out"
    detail = get(antigravity, f"/api/sessions/{by_title['Add a greeting']['key']}")
    assert (detail["agent_name"], detail["cwd"]) == ("Antigravity", "/home/user/p")
    assert detail["changes"] == ["delete", "rename", "edit", "fork"]
    assert detail["resume_command"] is None, "a conversation is opened in the app"
    said = get(antigravity, f"/api/sessions/{detail['key']}/messages")["items"]
    assert [m["role"] for m in said] == ["user", "assistant", "system", "assistant"]
    found = get(antigravity, "/api/search", q="greeting is added")["results"]
    assert found[0]["session"]["key"] == detail["key"]
    exported = antigravity.client.get(f"/api/sessions/{detail['key']}/export", params={"format": "md"})
    assert "The greeting is added and it prints hello." in exported.text
    bare = get(antigravity, f"/api/sessions/{by_title['Explain the build']['key']}/messages")["items"]
    assert bare[0]["blocks"][0]["text"].startswith("Content not supported yet")


def test_antigravity_and_agy_share_one_column_and_keep_secrets(antigravity: Api) -> None:
    both = ["antigravity", "antigravity-cli"]

    for matrix, end in (("/api/mcp", "config/mcp_config.json"), ("/api/skills", "config/skills")):
        answer = get(antigravity, matrix)
        (column,) = [c for c in answer["columns"] if c["path"].endswith(end)]
        assert column["agents"] == both
        assert "planted-secret-value" not in str(answer)
    accounts = [a for a in get(antigravity, "/api/accounts")["accounts"] if a["agent"] in both]
    assert all(a["takes_sessions"] for a in accounts)
    assert [a["email"] for a in accounts] == ["dana@example.com"] * 2, "one login for both"
    assert "planted-secret-value" not in str(accounts)
