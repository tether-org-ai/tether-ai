"""Sessions between OpenCode, Claude Code and Codex on the fixtures (AC-8), and shared ones (AC-13)."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from tests.api.conftest import Api, signed_in_api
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
from tether.adapters.opencode.adapter import Adapter as OpenCodeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.operations import WritePlan
from tether.domain.transfer import user_words
from tether.domain.uir import ToolCallBlock, ToolResultBlock, UIRSession
from tether.domain.uir_rules import problems
from tether.index.repo import Repo

pytestmark = pytest.mark.usefixtures("gate_open")

OPENCODE_SESSION = "ses_16ae46d3bsgm1jp0p2hjwikuwa"
SENT = {"claude": CLAUDE_SESSIONS[0], "codex": CODEX_SESSION, "opencode": OPENCODE_SESSION}
PAIRS = [("claude", "opencode"), ("codex", "opencode"), ("opencode", "claude"), ("opencode", "codex")]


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
        api.services.settings.enable_writes = True
        yield api


def read(api: Api, key: str) -> UIRSession:
    with api.services.index() as conn:
        meta = Repo(conn).get_session(key)
    assert meta is not None
    return api.services.reader.read(meta)


def calls(session: UIRSession) -> list[ToolCallBlock]:
    return [b for m in session.messages for b in m.blocks if isinstance(b, ToolCallBlock)]


def send(api: Api, source: str, target: str) -> tuple[WritePlan, str, str]:
    """The plan, the key of the session it made or updated, and the change's id."""
    params = {"session": key_of(api, SENT[source]), "target": profile_of(api, target)}
    plan = api.services.writes.build("transfer", params)
    done = api.services.writes.apply_now(plan)
    assert done.status == "applied", done.error
    return plan, str(plan.provenance["target_key"]), done.id


def lines(said: list[tuple[str, str]], role: str) -> list[str]:
    """What one side said. Claude Code writes its own notes in the user's turn, and those were not typed."""
    texts = [user_words(text)[0] if role == "user" else text for r, text in said if r == role]
    return [line.strip() for text in texts for line in text.splitlines() if line.strip()]


@pytest.mark.parametrize(("source", "target"), PAIRS)
def test_what_was_said_arrives_in_order_and_undo_removes_it(three: Api, source: str, target: str) -> None:
    roots = {p.agent: p.root for a in three.services.registry.adapters.values() for p in a.adapter.detect()}
    before, known = held_in(roots[target]), all_keys(three)
    original = spoken(three, key_of(three, SENT[source]))

    plan, key, first = send(three, source, target)

    assert new_sessions(three, known) == [key]
    arrived = read(three, key)
    assert problems(arrived) == []
    there = spoken(three, key)
    assert lines(there, "user") == lines(original, "user") != []
    arrived_lines = iter(lines(there, "assistant"))  # with the calls the agent cannot run again told between them
    assert [line for line in lines(original, "assistant") if line not in arrived_lines] == []
    assert any("messages carried over" in note for note in plan.warnings)
    _again, same, second = send(three, source, target)
    assert (same == key) == (target != "claude"), "sent again it is updated, where the agent's adapter can do that"

    three.services.writes.undo_now(second)
    three.services.writes.undo_now(first)
    assert held_in(roots[target]) == before


def test_an_opencode_shell_call_is_a_bash_call_in_claude(three: Api) -> None:
    ran = [c.input["command"] for c in calls(read(three, key_of(three, OPENCODE_SESSION))) if c.name == "shell"]
    assert ran, "the fixture ran a command"

    _, key, _ = send(three, "opencode", "claude")

    there = read(three, key)
    assert [(c.name, c.input["command"]) for c in calls(there)] == [("Bash", command) for command in ran]
    results = [b for m in there.messages for b in m.blocks if isinstance(b, ToolResultBlock)]
    assert [r.call_id for r in results] == [c.call_id for c in calls(there)]


def test_claudes_calls_are_opencodes_own(three: Api) -> None:
    names = {c.name for c in calls(read(three, key_of(three, CLAUDE_SESSIONS[0])))}
    _, key, _ = send(three, "claude", "opencode")
    there = {c.name for c in calls(read(three, key))}
    assert there <= {"shell", "read", "edit", "write", "grep", "glob"}
    assert ("shell" in there) == ("Bash" in names)
