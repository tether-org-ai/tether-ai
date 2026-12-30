"""Cursor's desktop chats are read and not changed (D6): no change is offered, the screen is told why, and the work
goes on elsewhere through Send to (AC-17, second form)."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from tests.api.conftest import Api, local_folder, signed_in_api
from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.cursor.adapter import Adapter as CursorAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.engine.guards import PlanRefused

pytestmark = pytest.mark.usefixtures("gate_open")


@pytest.fixture
def api(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("claude/2.1.339", "cursor/3.35.11")
    adapters: list[AgentAdapter] = [
        ClaudeAdapter(home=home, env={}, platform="linux"),
        CursorAdapter(home=home, env={}),
    ]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as made:
        made.services.settings.enable_writes = True
        yield made


def chat(api: Api) -> str:
    items = api.client.get("/api/sessions", params={"agent": "cursor"}).json()["items"]
    return str(max(items, key=lambda item: item["message_count"])["key"])


def profile_of(api: Api, agent: str) -> str:
    accounts = api.client.get("/api/accounts").json()["accounts"]
    return str(next(a["id"] for a in accounts if a["agent"] == agent))


def test_no_change_is_offered_and_the_screen_is_told_why(api: Api) -> None:
    detail = api.client.get(f"/api/sessions/{chat(api)}").json()

    assert detail["changes"] == []
    assert "Send to another agent" in detail["read_only_why"]
    claude = api.client.get("/api/sessions", params={"agent": "claude"}).json()["items"][0]["key"]
    assert api.client.get(f"/api/sessions/{claude}").json()["read_only_why"] is None
    accounts = {a["agent"]: a for a in api.client.get("/api/accounts").json()["accounts"]}
    assert not accounts["cursor"]["writable"], "its MCP servers and skills can be changed, its chats cannot"
    assert accounts["claude"]["writable"]


@pytest.mark.parametrize("change", ["delete", "rename"])
def test_a_change_asked_for_anyway_is_refused(api: Api, change: str) -> None:
    with pytest.raises(PlanRefused, match="Cursor"):
        api.services.writes.build(change, {"session": chat(api), "title": "New"})


@pytest.mark.parametrize("kind", ["transfer", "handoff"])
def test_a_cursor_chat_goes_on_in_another_agent(api: Api, kind: str) -> None:
    params = {"session": chat(api), "target": profile_of(api, "claude"), "cwd": local_folder(api)}

    plan = api.services.writes.build(kind, {**params, **({"text": "The brief"} if kind == "handoff" else {})})

    assert api.services.writes.apply_now(plan).status == "applied"


def test_a_brief_to_go_on_with_in_cursor_says_how(api: Api) -> None:
    folder = local_folder(api)
    params = {"session": chat(api), "output": "file", "target": profile_of(api, "cursor"), "cwd": folder}

    plan = api.services.writes.build("handoff", {**params, "text": "The brief"})

    assert plan.next_command is None
    assert any("Open the folder in Cursor" in warning for warning in plan.warnings)
