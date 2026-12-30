"""A conversation of another agent as OpenCode's messages (FR-SES-11): what is shown, what only the model reads, and
which tool calls stay calls."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from tether.adapters.opencode.importer import CannotImport, own_call, rebuild
from tether.adapters.opencode.writing import NewMessage
from tether.domain.uir import Block, TextBlock, ToolCallBlock, ToolResultBlock, UIRMessage, UIRSession, UIRSource

START = datetime(2026, 12, 19, 10, tzinfo=UTC)
AT = int(START.timestamp() * 1000)


def session(*turns: tuple[str, list[Block]], agent: str = "claude", model: str | None = "claude-x") -> UIRSession:
    messages = [
        UIRMessage.model_validate(
            {
                "id": str(n),
                "parent_id": str(n - 1) if n else None,
                "role": role,
                "blocks": blocks,
                "timestamp": START + timedelta(minutes=n),
                "model": model if role == "assistant" else None,
            }
        )
        for n, (role, blocks) in enumerate(turns)
    ]
    return UIRSession(
        id="k", source=UIRSource(agent=agent, native_id="n"), created_at=START, updated_at=START, messages=messages
    )


def call(name: str, call_id: str = "c1", **arguments: Any) -> ToolCallBlock:
    return ToolCallBlock(call_id=call_id, name=name, input=arguments)


def kinds(messages: list[NewMessage]) -> list[str]:
    return [m.type for m in messages]


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (call("Bash", command="ls", description="List"), ("shell", {"command": "ls"})),
        (call("exec", input='await tools.exec_command({cmd:"make"});'), ("shell", {"command": "make"})),
        (call("Read", file_path="/a", offset=2, limit=3), ("read", {"path": "/a", "offset": 2, "limit": 3})),
        (
            call("Edit", file_path="/a", old_string="x", new_string="y", replace_all=True),
            ("edit", {"path": "/a", "oldString": "x", "newString": "y", "replaceAll": True}),
        ),
        (call("Write", file_path="/a", content="x"), ("write", {"path": "/a", "content": "x"})),
        (call("Grep", pattern="x", path="/a", glob="*.py", output_mode="content"),
         ("grep", {"pattern": "x", "path": "/a", "include": "*.py"})),
        (call("Glob", pattern="*.py"), ("glob", {"pattern": "*.py"})),
        (call("Write", file_path="/a"), None),
        (call("WebSearch", query="x"), None),
        (call("mcp__docs__read", path="/a"), None),
    ],
)  # fmt: skip
def test_a_tool_opencode_has_too_keeps_its_call(given: ToolCallBlock, expected: object) -> None:
    assert own_call(given) == expected


def test_calls_replies_and_hidden_context_are_in_their_order() -> None:
    built = rebuild(
        session(
            ("user", [TextBlock(text="Run it")]),
            ("assistant", [TextBlock(text="I will."), call("Bash", command="python3 a.py")]),
            ("tool", [ToolResultBlock(call_id="c1", output="bye\n")]),
            ("assistant", [call("WebSearch", "c2", query="bye")]),
            ("tool", [ToolResultBlock(call_id="c2", output="a page")]),
            ("assistant", [TextBlock(text="It says bye.")]),
            ("user", [TextBlock(text="Thanks")]),
        ),
        AT,
    )

    assert kinds(built.messages) == ["user", "assistant", "synthetic", "assistant", "idle", "user"]
    reply, hidden, last = built.messages[1].data, built.messages[2].data, built.messages[3].data
    assert (reply["finish"], last["finish"]) == ("tool-calls", "stop")
    assert reply["model"] == {"id": "claude-x", "providerID": "anthropic"}
    text, tool = reply["content"]
    assert text == {"type": "text", "text": "I will."}
    assert (tool["name"], tool["state"]) == (
        "shell",
        {
            "status": "completed",
            "input": {"command": "python3 a.py"},
            "content": [{"type": "text", "text": "bye\n"}],
            "metadata": {},
        },
    )
    assert "description" not in hidden, "OpenCode shows a note that has a description"
    assert "WebSearch" in hidden["text"]
    assert "a page" in hidden["text"]
    assert "did not type" in hidden["text"]
    assert [m.created for m in built.messages] == sorted(m.created for m in built.messages)
    assert len(set(built.ids)) == len(built.messages)


def test_a_failed_call_and_one_without_an_answer() -> None:
    built = rebuild(
        session(
            ("user", [TextBlock(text="Go")]),
            ("assistant", [call("Bash", "c1", command="false"), call("Bash", "c2", command="sleep 9")]),
            ("tool", [ToolResultBlock(call_id="c1", output="exit 1", is_error=True)]),
        ),
        AT,
    )

    states = [part["state"] for part in built.messages[1].data["content"]]
    assert [s["status"] for s in states] == ["error", "error"]
    assert states[0]["error"]["message"] == "exit 1"
    assert "no result" in states[1]["error"]["message"]


def test_the_closing_note_is_said_at_the_end() -> None:
    built = rebuild(session(("user", [TextBlock(text="Go")])), AT, "The folder is another one now.")

    assert kinds(built.messages) == ["user", "assistant", "idle"]
    assert built.messages[1].data["content"] == [{"type": "text", "text": "The folder is another one now."}]


def test_a_session_without_a_word_is_refused() -> None:
    with pytest.raises(CannotImport):
        rebuild(session(), AT)
