from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from tether.domain.uir import (
    RawRecord,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    UIRSession,
    UIRSource,
)

T = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)


def sample() -> UIRSession:
    return UIRSession(
        id="8fb6621ce1628a6c",
        source=UIRSource(agent="claude", agent_version="2.1.339", native_id="abc"),
        title="Fix the flaky test",
        cwd="/home/u/code/app",
        created_at=T,
        updated_at=T,
        messages=[
            UIRMessage(id="u1", role="user", timestamp=T, surface="desktop", blocks=[TextBlock(text="Run the tests")]),
            UIRMessage(
                id="a1",
                parent_id="u1",
                role="assistant",
                model="claude-opus-5-5",
                blocks=[
                    ThinkingBlock(text="plan", signed=True),
                    ToolCallBlock(call_id="t1", name="Bash", input={"command": "pytest"}),
                ],
                native=RawRecord(format="claude-jsonl", data={"type": "assistant", "unknownField": [1, 2]}),
            ),
            UIRMessage(id="r1", parent_id="a1", role="tool", blocks=[ToolResultBlock(call_id="t1", output="3 passed")]),
        ],
    )


def test_round_trips_through_json() -> None:
    session = sample()
    assert UIRSession.model_validate_json(session.model_dump_json()) == session


def test_blocks_are_typed_by_their_type_field() -> None:
    loaded = UIRSession.model_validate_json(sample().model_dump_json())
    assert isinstance(loaded.messages[1].blocks[1], ToolCallBlock)
    assert isinstance(loaded.messages[2].blocks[0], ToolResultBlock)


def test_native_records_keep_unknown_fields() -> None:
    loaded = UIRSession.model_validate_json(sample().model_dump_json())
    native = loaded.messages[1].native
    assert native is not None
    assert native.data["unknownField"] == [1, 2]


def test_unknown_block_types_are_refused() -> None:
    with pytest.raises(ValidationError):
        UIRMessage.model_validate({"id": "x", "role": "user", "blocks": [{"type": "video", "url": "u"}]})


def test_version_is_1_0() -> None:
    assert sample().uir_version == "1.0"
