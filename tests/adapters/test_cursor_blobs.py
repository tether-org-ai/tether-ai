"""The reader of Cursor's message blobs (docs/formats/cursor.md), against sessions a real CLI recorded."""

import base64
from datetime import UTC, datetime

import pytest

from tests.adapters.sdk_cursor_sessions import (
    COMPACTED,
    FAILED,
    PICTURE,
    PLAIN,
    TOOLS,
    read,
    root_and_blobs,
)
from tether.adapters.sdk import protobuf
from tether.domain.uir import ImageBlock, TextBlock, ThinkingBlock, ToolCallBlock, ToolResultBlock, UIRMessage


def said(message: UIRMessage) -> list[str]:
    return [b.text for b in message.blocks if isinstance(b, TextBlock)]


def test_a_turn_is_what_the_person_typed_and_one_reply() -> None:
    messages = read(PLAIN).messages

    assert [m.role for m in messages] == ["user", "assistant", "user", "assistant"]
    assert said(messages[0]) == ["Explain in one plain sentence what a greeting is"]
    assert [type(b) for b in messages[1].blocks] == [ThinkingBlock, TextBlock]
    assert [m.parent_id for m in messages] == [None, messages[0].id, messages[1].id, messages[2].id]
    assert [messages[1].model, messages[3].model] == ["scripted", "other"]
    assert messages[0].timestamp is not None
    assert messages[0].timestamp.year == datetime(2026, 12, 29, tzinfo=UTC).year
    assert messages[1].usage is not None
    assert messages[1].usage.input_tokens == 400


def test_a_call_keeps_its_name_arguments_and_result() -> None:
    reply = read(TOOLS).messages[1]
    calls = [b for b in reply.blocks if isinstance(b, ToolCallBlock)]
    results = {b.call_id: b for b in reply.blocks if isinstance(b, ToolResultBlock)}

    assert sorted(c.name for c in calls) == ["Glob", "Grep", "Read", "Shell", "StrReplace", "Write"]
    shell = next(c for c in calls if c.name == "Shell")
    assert shell.input["command"] == "python3 hello.py"
    assert results[shell.call_id].output == "exit: 0\nhello\n"
    assert not results[shell.call_id].is_error
    assert set(results) == {c.call_id for c in calls}


def test_whether_a_call_failed_is_taken_from_the_turn() -> None:
    reply = read(FAILED).messages[1]
    assert [b.is_error for b in reply.blocks if isinstance(b, ToolResultBlock)] == [True, True]


def test_a_picture_comes_with_its_bytes() -> None:
    (image,) = [b for b in read(PICTURE).messages[0].blocks if isinstance(b, ImageBlock)]
    assert image.media_type == "image/png"
    assert image.data_b64 is not None
    assert base64.b64decode(image.data_b64).startswith(b"\x89PNG")


def test_a_compaction_leaves_every_turn_to_read() -> None:
    found = read(COMPACTED)

    typed = [said(m)[0] for m in found.messages if m.role == "user"]
    assert typed == ["Explore again with a helper", "Run the broken file", "thanks after compacting"]
    calls = [b for m in found.messages for b in m.blocks if isinstance(b, ToolCallBlock)]
    assert [c.name for c in calls] == ["Task", "Read", "Shell"]
    assert all(c.input for c in calls), "the calls before the compaction are read from their own messages"
    assert [r.format for r in found.others] == ["cursor-compaction"]


def test_a_damaged_turn_hides_only_itself() -> None:
    root, _ = root_and_blobs(TOOLS)
    first_turn = protobuf.repeated(protobuf.fields(root), 8)[0]
    assert isinstance(first_turn, bytes)

    found = read(TOOLS, without=(first_turn.hex(),))

    assert [said(m)[0] for m in found.messages if m.role == "user"] == ["thanks a lot"]
    assert [r.data.get("unreadable") for r in found.others] == [True]


def test_a_damaged_step_or_typed_text_hides_only_itself() -> None:
    root, blobs = root_and_blobs(TOOLS)
    turn = protobuf.sub(protobuf.fields(blobs[protobuf.blob(protobuf.fields(root), 8).hex()]), 1)
    typed = protobuf.blob(turn, 1).hex()
    step = protobuf.blob(turn, 2).hex()
    whole = read(TOOLS).messages

    found = read(TOOLS, without=(typed,))
    assert [m.role for m in found.messages] == ["assistant", "user", "assistant"]
    assert found.messages[0].blocks == whole[1].blocks
    assert [r.data.get("unreadable") for r in found.others] == [True]

    found = read(TOOLS, without=(step,))
    assert [m.role for m in found.messages] == ["user", "assistant", "user", "assistant"]
    assert len(found.messages[1].blocks) < len(whole[1].blocks)
    assert [r.data.get("unreadable") for r in found.others] == [True]


@pytest.mark.parametrize("data", [b"\x0a\x20short", b"\xff\xff\xff", b"\x07"])
def test_what_is_not_a_message_is_refused(data: bytes) -> None:
    with pytest.raises(ValueError, match="protobuf"):
        protobuf.fields(data)


def test_fields_written_are_read_back() -> None:
    data = protobuf.encode([(1, b"a" * 200), (2, 300), (1, b"")])
    assert protobuf.fields(data) == [(1, b"a" * 200), (2, 300), (1, b"")]
