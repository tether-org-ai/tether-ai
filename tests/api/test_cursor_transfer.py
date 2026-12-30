"""Sessions between the Cursor CLI and Claude Code, Codex and OpenCode on the fixtures (AC-8), and shared ones
(AC-13)."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from tests.api.conftest import Api, local_folder, signed_in_api
from tests.api.test_opencode_transfer import OPENCODE_SESSION, calls, contents, lines, read
from tests.api.test_transfer import (
    CLAUDE_SESSIONS,
    CODEX_SESSION,
    all_keys,
    key_of,
    new_sessions,
    profile_of,
    spoken,
)
from tests.api.write_contract import held_in
from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.cursor_cli.adapter import Adapter as CursorCliAdapter
from tether.adapters.opencode.adapter import Adapter as OpenCodeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.operations import WritePlan
from tether.domain.uir import ToolResultBlock
from tether.domain.uir_rules import problems

pytestmark = pytest.mark.usefixtures("gate_open")

CURSOR_SESSION = "00000002-0000-4000-8000-000000000002"
SENT = {
    "claude": CLAUDE_SESSIONS[0],
    "codex": CODEX_SESSION,
    "opencode": OPENCODE_SESSION,
    "cursor-cli": CURSOR_SESSION,
}
OTHERS = ("claude", "codex", "opencode")
PAIRS = [*((agent, "cursor-cli") for agent in OTHERS), *(("cursor-cli", agent) for agent in OTHERS)]


@pytest.fixture
def four(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("claude/2.1.339", "codex/0.177.4", "opencode/2.5.1", "cursor-cli/2.0.21")
    adapters: list[AgentAdapter] = [
        ClaudeAdapter(home=home, env={}, platform="linux"),
        CodexAdapter(home=home, env={}),
        OpenCodeAdapter(home=home, env={}),
        CursorCliAdapter(home=home, env={}),
    ]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as api:
        api.services.settings.enable_writes = True
        yield api


def roots(api: Api) -> dict[str, Path]:
    return {p.agent: p.root for a in api.services.registry.adapters.values() for p in a.adapter.detect()}


def send(api: Api, source: str, target: str) -> tuple[WritePlan, str, str]:
    """The plan, the key of the session it made or updated, and the change's id."""
    params = {"session": key_of(api, SENT[source]), "target": profile_of(api, target)}
    plan = api.services.writes.build("transfer", params)
    done = api.services.writes.apply_now(plan)
    assert done.status == "applied", done.error
    return plan, str(plan.provenance["target_key"]), done.id


@pytest.mark.parametrize(("source", "target"), PAIRS)
def test_what_was_said_arrives_in_order_and_undo_removes_it(four: Api, source: str, target: str) -> None:
    before, known = held_in(roots(four)[target]), all_keys(four)
    original = spoken(four, key_of(four, SENT[source]))

    plan, key, first = send(four, source, target)

    assert new_sessions(four, known) == [key]
    arrived = read(four, key)
    assert problems(arrived) == []
    there = spoken(four, key)
    assert lines(there, "user") == lines(original, "user") != []
    arrived_lines = iter(lines(there, "assistant"))  # with the calls the agent cannot run again told between them
    assert [line for line in lines(original, "assistant") if line not in arrived_lines] == []
    assert any("messages carried over" in note for note in plan.warnings)
    _again, same, second = send(four, source, target)
    assert (same == key) == (target != "claude"), "sent again it is updated, where the agent's adapter can do that"

    four.services.writes.undo_now(second)
    four.services.writes.undo_now(first)
    assert held_in(roots(four)[target]) == before


@pytest.mark.parametrize(("target", "name"), [("claude", "Bash"), ("opencode", "shell")])
def test_a_cursor_shell_call_is_the_other_agents_own(four: Api, target: str, name: str) -> None:
    ran = [c.input["command"] for c in calls(read(four, key_of(four, CURSOR_SESSION))) if c.name == "Shell"]
    assert ran, "the fixture ran a command"

    _, key, _ = send(four, "cursor-cli", target)

    there = read(four, key)
    assert [c.input["command"] for c in calls(there) if c.name == name] == ran
    results = [b for m in there.messages for b in m.blocks if isinstance(b, ToolResultBlock)]
    assert [r.call_id for r in results] == [c.call_id for c in calls(there)]


@pytest.mark.parametrize("source", ["claude", "opencode"])
def test_another_agents_calls_are_cursors_own(four: Api, source: str) -> None:
    _, key, _ = send(four, source, "cursor-cli")

    there = read(four, key)
    assert {c.name for c in calls(there)} <= {"Shell", "Read", "StrReplace", "Write", "Grep", "Glob"}
    results = [b for m in there.messages for b in m.blocks if isinstance(b, ToolResultBlock)]
    assert [r.call_id for r in results] == [c.call_id for c in calls(there)]


@pytest.mark.parametrize(("source", "target"), [*PAIRS, ("cursor-cli", "cursor-cli")])
def test_a_shared_session_is_added_shown_as_shared_and_removed_by_undo(four: Api, source: str, target: str) -> None:
    before, known = held_in(roots(four)[target]), all_keys(four)
    original = spoken(four, key_of(four, SENT[source]))
    package = four.client.post(f"/api/sessions/{key_of(four, SENT[source])}/share", json={"shared_by": "Dana"})
    assert package.status_code == 200, package.text
    assert "planted-planted" not in "".join(contents(package.content))
    opened = four.client.post("/api/packages", content=package.content)
    assert opened.status_code == 201, opened.text
    where = {"target": profile_of(four, target), "cwd": local_folder(four), "title": "From Dana"}

    done = four.services.writes.apply_now(
        four.services.writes.build("import", {"package": opened.json()["manifest"]["package_id"], **where})
    )

    assert done.status == "applied", done.error
    (key,) = new_sessions(four, known)
    assert problems(read(four, key)) == []
    there = spoken(four, key)
    assert lines(there, "user") == lines(original, "user") != []
    arrived = iter(lines(there, "assistant"))
    assert [line for line in lines(original, "assistant") if line not in arrived] == []
    listed = four.client.get("/api/sessions", params={"shared": True}).json()["items"]
    assert [(i["key"], i["title"], i["shared_by"]) for i in listed] == [(key, "From Dana", "Dana")]
    four.services.writes.undo_now(done.id)
    assert held_in(roots(four)[target]) == before
