"""Forking a Codex rollout: lines removed together with their tool calls, and a new thread id (FR-SES-09/10)."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from tether.adapters.codex.fork import fork_rollout
from tether.adapters.codex.rollout import read_rollout
from tether.adapters.sdk.forking import PLACEHOLDER, UnknownSelection
from tether.domain.uir_rules import validate

OLD = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
NEW = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
BIG = "y" * 4000


def line(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {"timestamp": "2026-12-01T10:00:00.000Z", "type": kind, "payload": payload}


def item(payload: dict[str, Any]) -> dict[str, Any]:
    return line("response_item", payload)


def message(role: str, text: str, ident: str) -> dict[str, Any]:
    kind = "input_text" if role == "user" else "output_text"
    return item({"type": "message", "role": role, "id": ident, "content": [{"type": kind, "text": text}]})


@pytest.fixture
def rollout(tmp_path: Path) -> Path:
    path = tmp_path / f"rollout-2026-12-01T10-00-00-{OLD}.jsonl"
    lines = [
        line("session_meta", {"id": OLD, "session_id": OLD, "timestamp": "2026-12-01T10:00:00.000Z", "cwd": "/w"}),
        message("user", "list files", "m1"),
        item({"type": "function_call", "name": "shell", "call_id": "c1", "arguments": "{}"}),
        item({"type": "function_call_output", "call_id": "c1", "output": BIG}),
        message("assistant", "Here.", "m2"),
        message("user", "thanks", "m3"),
        line("event_msg", {"type": "task_complete"}),
    ]
    path.write_text("".join(json.dumps(r) + "\n" for r in lines))
    return path


def rows(content: bytes) -> list[dict[str, Any]]:
    return [json.loads(raw) for raw in content.splitlines()]


def test_a_plain_fork_changes_only_the_thread_id(rollout: Path) -> None:
    forked = fork_rollout(rollout, NEW, set(), set())

    copied, original = rows(forked.content), [json.loads(r) for r in rollout.read_text().splitlines()]
    assert copied[0]["payload"] == {**original[0]["payload"], "id": NEW, "session_id": NEW}
    assert copied[1:] == original[1:]


def test_the_original_is_left_exactly_as_it_was(rollout: Path) -> None:
    before = hashlib.sha256(rollout.read_bytes()).hexdigest()

    fork_rollout(rollout, NEW, {"m2"}, {"c1"})

    assert hashlib.sha256(rollout.read_bytes()).hexdigest() == before


def test_removing_the_tool_turn_takes_the_call_and_its_output(rollout: Path) -> None:
    session = read_rollout(rollout, "k", None)
    tool_turns = [m.id for m in session.messages if m.role in {"assistant", "tool"}]

    forked = fork_rollout(rollout, NEW, {tool_turns[0]}, set())

    kinds = [r["payload"].get("type") for r in rows(forked.content) if r["type"] == "response_item"]
    assert "function_call" not in kinds
    assert "function_call_output" not in kinds
    assert forked.removed_messages >= 1


def test_trimming_an_output_keeps_the_pair(rollout: Path) -> None:
    forked = fork_rollout(rollout, NEW, set(), {"c1"})

    output = next(r["payload"] for r in rows(forked.content) if r["payload"].get("type") == "function_call_output")
    assert output == {"type": "function_call_output", "call_id": "c1", "output": PLACEHOLDER}
    assert forked.trimmed_outputs == 1
    assert forked.tokens_before - forked.tokens_after > 900


def test_the_fork_reads_back_valid(rollout: Path, tmp_path: Path) -> None:
    forked = fork_rollout(rollout, NEW, {"m3"}, {"c1"})
    path = tmp_path / f"rollout-2026-12-01T10-00-00-{NEW}.jsonl"
    path.write_bytes(forked.content)

    session = read_rollout(path, "k", None)

    validate(session)
    assert [m.role for m in session.messages] == ["user", "assistant", "tool", "assistant"]


def test_ids_that_name_nothing_are_refused(rollout: Path) -> None:
    with pytest.raises(UnknownSelection) as caught:
        fork_rollout(rollout, NEW, {"zzz"}, {"c9"})

    assert caught.value.ids == ["c9", "zzz"]


def test_edit_replaces_one_text_block_and_keeps_every_other_byte(rollout: Path) -> None:
    from tether.adapters.codex.fork import edit_text

    original = rollout.read_bytes().splitlines(keepends=True)

    content, role = edit_text(rollout, "m1", "list folders", 0)

    changed = content.splitlines(keepends=True)
    assert role == "user"
    assert [i for i, (a, b) in enumerate(zip(changed, original, strict=True)) if a != b] == [1]
    assert json.loads(changed[1])["payload"]["content"][0]["text"] == "list folders"


def test_edit_refuses_a_message_that_is_not_there(rollout: Path) -> None:
    from tether.adapters.codex.fork import edit_text

    with pytest.raises(UnknownSelection):
        edit_text(rollout, "zzz", "x", 0)
    with pytest.raises(ValueError, match="1 text blocks"):
        edit_text(rollout, "m1", "x", 1)


def test_an_edit_that_changes_nothing_writes_the_same_bytes(rollout: Path) -> None:
    from tether.adapters.codex.fork import edit_text

    content, _ = edit_text(rollout, "m1", "list files", 0)

    assert content == rollout.read_bytes()


def _event(kind: str, **payload: Any) -> dict[str, Any]:
    return line("event_msg", {"type": kind, **payload})


def test_the_events_that_repeat_a_removed_message_go_with_it(tmp_path: Path) -> None:
    """Codex writes each message as an item and again as events; what a person reads comes from the events."""
    path = tmp_path / f"rollout-2026-12-01T10-00-00-{OLD}.jsonl"
    secret = "the launch code is PELICAN-7 for tonight"
    lines = [
        line("session_meta", {"id": OLD, "timestamp": "2026-12-01T10:00:00.000Z", "cwd": "/w"}),
        message("user", secret, "m1"),
        _event("user_message", message=secret),
        message("assistant", "OK", "m2"),
        _event("agent_message", message="OK"),
        _event(
            "item_completed", item={"type": "AgentMessage", "id": "m2", "content": [{"type": "Text", "text": "OK"}]}
        ),
        _event("task_complete", turn_id="t1", last_agent_message=f"Noted: {secret}"),
        message("user", "again", "m3"),
        _event("user_message", message="again"),
        message("assistant", "OK", "m4"),
        _event("agent_message", message="OK"),
    ]
    path.write_text("".join(json.dumps(r) + "\n" for r in lines))

    forked = fork_rollout(path, NEW, {"m1", "m2"}, set())

    assert b"PELICAN" not in forked.content
    events = [r["payload"] for r in rows(forked.content) if r["type"] == "event_msg"]
    assert events == [
        {"type": "task_complete", "turn_id": "t1", "last_agent_message": "Noted: [Removed with Tether.ai]"},
        {"type": "user_message", "message": "again"},
        {"type": "agent_message", "message": "OK"},
    ]


def test_a_trimmed_output_is_erased_from_its_event_and_the_event_stays(rollout: Path) -> None:
    item_event = _event("item_completed", item={"type": "CommandExecution", "id": "x", "aggregated_output": BIG})
    rollout.write_text(rollout.read_text() + json.dumps(item_event) + "\n")

    forked = fork_rollout(rollout, NEW, set(), {"c1"})

    assert BIG.encode() not in forked.content
    assert rows(forked.content)[-1]["payload"]["item"]["id"] == "x"


@pytest.mark.parametrize("prune", [{"remove"}, {"trim"}])
def test_a_command_event_is_known_by_its_place_and_not_by_its_words(tmp_path: Path, prune: set[str]) -> None:
    """Codex 0.179 gives the event an id of its own, and prints the output differently in it than in the item."""

    def ran(ident: str, printed: str) -> dict[str, Any]:
        item_ = {"type": "CommandExecution", "id": ident, "command": ["cat", ident], "aggregated_output": printed}
        return _event("item_completed", item=item_)

    path = tmp_path / f"rollout-2026-12-01T10-00-00-{OLD}.jsonl"
    lines = [
        line("session_meta", {"id": OLD, "timestamp": "2026-12-01T10:00:00.000Z", "cwd": "/w"}),
        message("user", "go", "m1"),
        item({"type": "custom_tool_call", "name": "exec", "call_id": "c1", "input": "cat pin"}),
        ran("exec-1", "7391"),
        item({"type": "custom_tool_call_output", "call_id": "c1", "output": "Script completed. Output: 7391"}),
        message("assistant", "Next.", "m2"),
        item({"type": "custom_tool_call", "name": "exec", "call_id": "c2", "input": "cat other"}),
        ran("exec-2", "kept"),
        item({"type": "custom_tool_call_output", "call_id": "c2", "output": "Script completed. Output: kept"}),
    ]
    path.write_text("".join(json.dumps(r) + "\n" for r in lines))
    tool = next(m.id for m in read_rollout(path, "k", None).messages if m.role == "tool")

    forked = fork_rollout(path, NEW, {tool} if prune == {"remove"} else set(), {"c1"} if prune == {"trim"} else set())

    assert b"7391" not in forked.content
    shown = {r["payload"]["item"]["id"]: r["payload"]["item"] for r in rows(forked.content) if r["type"] == "event_msg"}
    assert shown["exec-2"]["aggregated_output"] == "kept"
    assert ("exec-1" in shown) == (prune == {"trim"})


def test_the_event_of_a_command_that_ended_later_goes_with_its_own_call(tmp_path: Path) -> None:
    """A command left running prints its event inside a later call, or after them all."""

    def ran(ident: str, command: str) -> dict[str, Any]:
        item_ = {
            "type": "CommandExecution",
            "id": ident,
            "command": ["bash", "-lc", command],
            "aggregated_output": "77",
        }
        return _event("item_completed", item=item_)

    def call(ident: str, command: str) -> list[dict[str, Any]]:
        script = f"await tools.exec_command({json.dumps({'cmd': command})})"
        return [
            item({"type": "custom_tool_call", "name": "exec", "call_id": ident, "input": script}),
            item({"type": "custom_tool_call_output", "call_id": ident, "output": "Still running"}),
        ]

    path = tmp_path / f"rollout-2026-12-01T10-00-00-{OLD}.jsonl"
    slow, other = call("c1", 'sleep 9\necho "77"'), call("c2", "ls -la")
    lines = [
        line("session_meta", {"id": OLD, "timestamp": "2026-12-01T10:00:00.000Z", "cwd": "/w"}),
        _event("task_started"),
        message("user", "go", "m1"),
        *slow,
        other[0],
        ran("exec-slow", 'sleep 9\necho "77"'),
        ran("exec-ls", "ls -la"),
        other[1],
        ran("exec-late", 'sleep 9\necho "77"'),
        ran("exec-unknown", "something else"),
    ]
    path.write_text("".join(json.dumps(r) + "\n" for r in lines))

    forked = fork_rollout(path, NEW, set(), {"c1"})

    items = [r["payload"]["item"] for r in rows(forked.content) if "item" in r["payload"]]
    assert {i["id"]: i["aggregated_output"] for i in items} == {
        "exec-slow": PLACEHOLDER,
        "exec-ls": "77",
        "exec-late": PLACEHOLDER,
        "exec-unknown": PLACEHOLDER,
    }


def test_what_any_tool_returned_is_blanked_whatever_the_field_is_called(tmp_path: Path) -> None:
    path = tmp_path / f"rollout-2026-12-01T10-00-00-{OLD}.jsonl"
    result = {
        "content": [{"type": "text", "text": "7391"}, {"type": "image", "data": "7391", "mimeType": "image/png"}],
        "structuredContent": {"pin": 7391, "by_pin": {"7391": True}},
        "isError": False,
    }
    lines = [
        line("session_meta", {"id": OLD, "timestamp": "2026-12-01T10:00:00.000Z", "cwd": "/w"}),
        message("user", "go", "m1"),
        item({"type": "function_call", "name": "pin", "call_id": "c1", "arguments": "{}"}),
        _event("item_completed", item={"type": "McpToolCall", "id": "x", "tool": "pin", "result": result}),
        item({"type": "function_call_output", "call_id": "c1", "output": "Wall time 1s. 7391"}),
    ]
    path.write_text("".join(json.dumps(r) + "\n" for r in lines))

    forked = fork_rollout(path, NEW, set(), {"c1"})

    assert b"7391" not in forked.content
    shown = next(r["payload"]["item"] for r in rows(forked.content) if "item" in r["payload"])
    assert shown["tool"] == "pin"
    assert shown["result"] == {"content": [{"type": "text", "text": PLACEHOLDER}] * 2, "isError": False}


def test_two_calls_with_the_same_command_never_leave_the_removed_output(tmp_path: Path) -> None:
    """The first call runs on in the background and the second one runs the same command: until the first has shown
    its event, an event of that command may be its own."""

    def ran(ident: str) -> dict[str, Any]:
        item_ = {"type": "CommandExecution", "id": ident, "command": ["sh", "-c", "make"], "aggregated_output": "77"}
        return _event("item_completed", item=item_)

    def call(ident: str, *events: dict[str, Any]) -> list[dict[str, Any]]:
        script = 'await tools.exec_command({cmd:"make"})'
        return [
            item({"type": "custom_tool_call", "name": "exec", "call_id": ident, "input": script}),
            *events,
            item({"type": "custom_tool_call_output", "call_id": ident, "output": "Done"}),
        ]

    def outputs(*lines: dict[str, Any]) -> dict[str, str]:
        path = tmp_path / f"rollout-2026-12-01T10-00-00-{OLD}.jsonl"
        head = line("session_meta", {"id": OLD, "timestamp": "2026-12-01T10:00:00.000Z", "cwd": "/w"})
        path.write_text("".join(json.dumps(r) + "\n" for r in [head, message("user", "go", "m1"), *lines]))
        forked = rows(fork_rollout(path, NEW, set(), {"c1"}).content)
        items = [r["payload"]["item"] for r in forked if "item" in r["payload"]]
        return {i["id"]: i["aggregated_output"] for i in items}

    late = outputs(*call("c1"), *call("c2", ran("first"), ran("second")))
    own = outputs(*call("c1", ran("first")), *call("c2", ran("second")))

    assert late == {"first": PLACEHOLDER, "second": PLACEHOLDER}
    assert own == {"first": PLACEHOLDER, "second": "77"}
