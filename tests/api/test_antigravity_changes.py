"""Antigravity's and agy's conversations change like those of any agent, and one goes to another agent and comes back
(AC-7, AC-8, AC-17)."""

import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from tests.api.conftest import Api, local_folder, signed_in_api
from tether.adapters.antigravity.adapter import Adapter as AntigravityAdapter
from tether.adapters.antigravity_cli.adapter import Adapter as AntigravityCliAdapter
from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.registry import LoadedAdapter, Registry

pytestmark = pytest.mark.usefixtures("gate_open")


@pytest.fixture
def api(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("claude/2.1.339", "antigravity/2.39.0", "antigravity-cli/1.5.30")
    adapters: list[AgentAdapter] = [
        ClaudeAdapter(home=home, env={}, platform="linux"),
        AntigravityAdapter(home=home),
        AntigravityCliAdapter(home=home),
    ]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as made:
        made.services.settings.enable_writes = True
        yield made


def conversation(api: Api, agent: str) -> str:
    items = api.client.get("/api/sessions", params={"agent": agent}).json()["items"]
    return str(max(items, key=lambda item: item["message_count"])["key"])


def profile_of(api: Api, agent: str) -> str:
    accounts = api.client.get("/api/accounts").json()["accounts"]
    return str(next(a["id"] for a in accounts if a["agent"] == agent))


@pytest.mark.parametrize("agent", ["antigravity", "antigravity-cli"])
def test_every_change_is_offered(api: Api, agent: str) -> None:
    detail = api.client.get(f"/api/sessions/{conversation(api, agent)}").json()

    assert detail["changes"] == ["delete", "rename", "edit", "fork"]
    assert detail["read_only_why"] is None


def test_a_conversation_goes_from_the_app_to_agy_with_its_calls(api: Api) -> None:
    params = {"session": conversation(api, "antigravity"), "target": profile_of(api, "antigravity-cli")}
    before = {s["key"] for s in api.client.get("/api/sessions", params={"agent": "antigravity-cli"}).json()["items"]}

    plan = api.services.writes.build("transfer", {**params, "cwd": local_folder(api)})
    assert api.services.writes.apply_now(plan).status == "applied"

    items = api.client.get("/api/sessions", params={"agent": "antigravity-cli"}).json()["items"]
    (new,) = [s for s in items if s["key"] not in before]
    said = api.client.get(f"/api/sessions/{new['key']}/messages").json()["items"]
    calls = [b["name"] for m in said for b in m["blocks"] if b["type"] == "tool_call"]
    assert calls == ["read_file", "run_command"]


@pytest.mark.parametrize("kind", ["transfer", "handoff"])
def test_a_conversation_goes_on_in_another_agent(api: Api, kind: str) -> None:
    params = {"session": conversation(api, "antigravity"), "target": profile_of(api, "claude")}

    brief = {"text": "The brief"} if kind == "handoff" else {}
    plan = api.services.writes.build(kind, {**params, "cwd": local_folder(api), **brief})

    assert api.services.writes.apply_now(plan).status == "applied"


@pytest.mark.parametrize(
    ("agent", "command"),
    [("antigravity", None), ("antigravity-cli", "agy --prompt-interactive")],
)
def test_a_brief_to_go_on_with_says_how(api: Api, agent: str, command: str | None) -> None:
    claude = api.client.get("/api/sessions", params={"agent": "claude"}).json()["items"][0]["key"]
    params = {"session": claude, "output": "file", "target": profile_of(api, agent), "cwd": local_folder(api)}

    plan = api.services.writes.build("handoff", {**params, "text": "The brief"})

    if command is None:
        assert plan.next_command is None
        assert any("Open the folder in Antigravity" in warning for warning in plan.warnings)
    else:
        assert plan.next_command is not None
        assert command in plan.next_command


def test_a_session_sent_to_the_app_is_listed_under_its_folder_and_undo_takes_the_project_away(api: Api) -> None:
    folder = Path(local_folder(api))
    records = api.home / ".gemini" / "config" / "projects"
    before = set(records.iterdir())
    params = {"session": conversation(api, "claude"), "target": profile_of(api, "antigravity"), "cwd": str(folder)}

    plan = api.services.writes.build("transfer", params)
    done = api.services.writes.apply_now(plan)

    (made,) = set(records.iterdir()) - before
    assert json.loads(made.read_text())["name"] == folder.name
    (said,) = [p.summary for p in plan.preview if p.path == made]
    assert said == f"Add the project “{folder.name}” to Antigravity, so the session is listed under it"
    api.services.writes.undo_now(done.id)
    assert set(records.iterdir()) == before
