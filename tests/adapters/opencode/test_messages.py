"""OpenCode's messages as the neutral model, from the scrubbed database of a real 2.5.1."""

import json
import sqlite3
from collections import Counter
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from tether.adapters.opencode.adapter import Adapter
from tether.domain.identity import SessionRef
from tether.domain.uir import (
    ImageBlock,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    UIRSession,
)
from tether.domain.uir_rules import active_path, problems

FIXTURE = "opencode/2.5.1"
TOOLS = "ses_16ae46d3bsgm1jp0p2hjwikuwa"
PARENT = "ses_r3i4qak9d81oapt7p3fjax2ofz"
FAILED_CALL = "ses_hi9asqb2iok3qoffszj9wojyro"
SWITCHED = "ses_qjxb2j3x1o0yvsxwi9ue6iis8m"
IMAGE = "ses_id2rjsyctci2b15muvc60npz16"
COMPACTED = "ses_0cbys7hu0jx09rklwmsiukl7ey"
FAILED_COMPACTION = "ses_8q0zwaigjjt5nbq81phymv5sx5"


@pytest.fixture
def adapter(fixture_home: Callable[..., Path]) -> Adapter:
    return Adapter(home=fixture_home(FIXTURE), env={})


@pytest.fixture
def path(adapter: Adapter) -> Path:
    return adapter.detect()[0].root / "opencode.db"


def read(adapter: Adapter, native: str) -> UIRSession:
    return adapter.read_session(SessionRef(agent="opencode", profile_id=adapter.detect()[0].id, native_id=native))


def shape(message: UIRMessage) -> tuple[str, list[str]]:
    return message.role, [b.type for b in message.blocks]


def rows(path: Path, native: str) -> list[tuple[str, str, int]]:
    with closing(sqlite3.connect(path)) as db:
        return db.execute(
            "SELECT id, type, seq FROM session_message WHERE session_id = ? ORDER BY seq", (native,)
        ).fetchall()


def test_a_reply_keeps_its_parts_in_order_and_each_call_its_result(adapter: Adapter) -> None:
    session = read(adapter, TOOLS)

    call = ["tool_call", "tool_result"]
    assert [shape(m) for m in session.messages] == [
        ("user", ["text"]),
        ("assistant", ["thinking", "text", *call, *call]),
        ("assistant", call),
        ("assistant", call),
        ("assistant", ["text"]),
        ("user", ["text"]),
        ("assistant", call),
        ("assistant", ["text"]),
    ]
    assert problems(session) == []
    assert active_path(session) == session.messages
    names = [b.name for m in session.messages for b in m.blocks if isinstance(b, ToolCallBlock)]
    assert names == ["read", "glob", "edit", "shell", "edit"]
    assert (session.source.agent, session.source.agent_version, session.cwd) == ("opencode", "2.5.1", "/home/user/dir1")


def test_a_reply_says_what_it_used(adapter: Adapter) -> None:
    reply = read(adapter, TOOLS).messages[1]

    assert reply.model == "lurd"
    assert reply.usage is not None
    assert (reply.usage.input_tokens, reply.usage.output_tokens, reply.usage.cache_read_tokens) == (400, 40, 0)
    assert reply.timestamp is not None


def test_a_call_that_failed_is_an_error_with_its_message(adapter: Adapter) -> None:
    results = [b for m in read(adapter, FAILED_CALL).messages for b in m.blocks if isinstance(b, ToolResultBlock)]

    assert [r.is_error for r in results] == [True, False, False]
    assert isinstance(results[0].output, str)
    assert results[0].output
    assert isinstance(results[1].output, list), "two pieces of text stay two"
    assert [type(b) for b in results[1].output] == [TextBlock, TextBlock]


def test_a_model_switch_shows_on_the_replies_and_is_kept(adapter: Adapter) -> None:
    session = read(adapter, SWITCHED)

    assert [m.model for m in session.messages if m.role == "assistant"] == ["lurd", "etsa8", "etsa8"]
    assert [r.data["type"] for r in session.passthrough] == ["idle", "model-switched", "idle"]


def test_what_a_sub_agent_answered_is_not_the_persons_words(adapter: Adapter) -> None:
    session = read(adapter, PARENT)

    assert [m.role for m in session.messages] == ["user", "assistant", "assistant", "system", "assistant"]


def test_a_picture_is_read_and_another_file_is_only_named(adapter: Adapter, path: Path) -> None:
    files = [
        {"data": "iVBORw0KGgo=", "mime": "image/png", "source": {"type": "inline"}, "name": "red.png"},
        {"data": "aGk=", "mime": "text/plain", "source": {"type": "uri"}, "name": "a.txt"},
    ]
    with closing(sqlite3.connect(path)) as db:
        data = json.dumps({"text": "Look", "files": files})
        db.execute("UPDATE session_message SET data = ? WHERE session_id = ? AND type = 'user'", (data, IMAGE))
        db.commit()

    prompt = read(adapter, IMAGE).messages[0]

    assert prompt.blocks == [TextBlock(text="Look"), ImageBlock(media_type="image/png", data_b64="iVBORw0KGgo=")]
    assert prompt.native is not None
    named = {"mime": "text/plain", "source": {"type": "uri"}, "name": "a.txt"}
    assert prompt.native.data["data"]["files"] == [files[0], named], "its base64 would carry text nobody can see"


def test_a_compaction_is_its_summary_and_a_failed_one_is_kept(adapter: Adapter) -> None:
    done, failed = read(adapter, COMPACTED), read(adapter, FAILED_COMPACTION)

    (summary,) = [m for m in done.messages if m.role == "system"]
    assert isinstance(summary.blocks[0], TextBlock)
    assert summary.blocks[0].text.startswith("## ")
    assert not [m for m in failed.messages if m.role == "system"]
    kept = [r.data["data"] for r in failed.passthrough if r.data["type"] == "compaction"]
    assert kept
    assert all(data["status"] == "failed" for data in kept)


def test_nothing_is_lost(adapter: Adapter, path: Path) -> None:
    for meta in adapter.list_sessions(adapter.detect()[0]):
        session = read(adapter, meta.ref.native_id)
        records = [m.native for m in session.messages if m.native] + session.passthrough
        found = sorted((r.line or 0, r.data["type"], r.data["id"]) for r in records)
        assert found == [(seq, kind, i) for i, kind, seq in rows(path, meta.ref.native_id)]
        assert meta.message_count == len(session.messages)


def test_an_unknown_type_and_an_unfinished_call_are_kept(adapter: Adapter, path: Path) -> None:
    call: dict[str, Any] = {
        "type": "tool",
        "id": "call_9",
        "name": "shell",
        "state": {"status": "running", "input": "{"},
    }
    reasoning = {"type": "reasoning", "text": "hm", "native": {}}
    with closing(sqlite3.connect(path)) as db:
        for seq, kind, data in (
            (900, "hologram", {"text": "?", "time": {"created": 1}}),
            (
                901,
                "assistant",
                {"content": [call, {"type": "odour"}, reasoning]},
            ),
        ):
            db.execute(
                "INSERT INTO session_message VALUES (?, ?, ?, ?, 1, 1, ?)",
                (f"msg_{seq}", TOOLS, kind, seq, json.dumps(data)),
            )
        db.commit()

    session = read(adapter, TOOLS)

    assert Counter(r.data["type"] for r in session.passthrough) == {"idle": 2, "hologram": 1}
    last = session.messages[-1]
    assert last.blocks == [ToolCallBlock(call_id="call_9", name="shell"), ThinkingBlock(text="hm")]
    assert last.native is not None
    assert last.native.data["data"]["content"][0] == call


def test_a_session_that_is_not_there_says_so(adapter: Adapter) -> None:
    with pytest.raises(FileNotFoundError):
        read(adapter, "ses_none")
