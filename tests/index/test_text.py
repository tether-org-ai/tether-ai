from datetime import UTC, datetime
from typing import Any

from tether.domain.uir import (
    ImageBlock,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    UIRSession,
    UIRSource,
)
from tether.index.text import DEFAULT_TOOL_OUTPUT_MAX_CHARS, TOOL_INPUT_MAX_CHARS, extract

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
PICTURE = ImageBlock(media_type="image/png", data_b64="AA")


def session(*messages: UIRMessage) -> UIRSession:
    return UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="n"),
        created_at=T0,
        updated_at=T0,
        messages=list(messages),
    )


def message(role: str, *blocks: Any, mid: str = "m", when: datetime | None = T0) -> UIRMessage:
    return UIRMessage(id=mid, role=role, timestamp=when, blocks=list(blocks))  # type: ignore[arg-type]


def test_user_and_assistant_text_is_indexed_in_full() -> None:
    long_text = "word " * 5000
    result = extract(
        session(
            message("user", TextBlock(text=long_text), mid="u"), message("assistant", TextBlock(text="ok"), mid="a")
        )
    )
    assert [(r[0], r[1]) for r in result.rows] == [("u", "user"), ("a", "assistant")]
    assert result.rows[0][3] == long_text


def test_thinking_images_and_system_messages_are_left_out() -> None:
    result = extract(
        session(
            message(
                "assistant",
                ThinkingBlock(text="secret plan"),
                ImageBlock(media_type="image/png", data_b64="AA"),
                mid="a",
            ),
            message("system", TextBlock(text="injected caveat"), mid="s"),
            message("user", TextBlock(text="   "), mid="blank"),
        )
    )
    assert result.rows == []


def test_tool_inputs_and_outputs_are_capped() -> None:
    call = ToolCallBlock(call_id="t", name="Bash", input={"command": "x" * 5000})
    output = ToolResultBlock(call_id="t", output="y" * 9000)
    result = extract(session(message("assistant", call, mid="a"), message("tool", output, mid="r")))
    rows = {r[0]: r[3] for r in result.rows}
    assert rows["a"].startswith("Bash ")
    assert len(rows["a"]) == TOOL_INPUT_MAX_CHARS
    assert len(rows["r"]) == DEFAULT_TOOL_OUTPUT_MAX_CHARS


def test_the_output_cap_is_a_setting_and_zero_means_no_cap() -> None:
    output = ToolResultBlock(call_id="t", output="y" * 9000)
    assert len(extract(session(message("tool", output)), tool_output_max_chars=100).rows[0][3]) == 100
    assert len(extract(session(message("tool", output)), tool_output_max_chars=0).rows[0][3]) == 9000


def test_a_result_made_of_blocks_contributes_its_text() -> None:
    output = ToolResultBlock(
        call_id="t", output=[TextBlock(text="one"), ImageBlock(media_type="image/png"), TextBlock(text="two")]
    )
    assert extract(session(message("tool", output))).rows[0][3] == "one\ntwo"


def test_a_message_without_a_time_takes_the_sessions_and_times_are_sortable_text() -> None:
    result = extract(session(message("user", TextBlock(text="hi"), when=None)))
    assert result.rows[0][2] == "2026-12-01T10:00:00.000000Z"


def test_the_size_estimate_counts_every_character_but_thinking() -> None:
    result = extract(
        session(
            message("user", TextBlock(text="a" * 400), mid="u"),
            message("tool", ToolResultBlock(call_id="t", output="b" * 8000), mid="r"),
            message("assistant", ThinkingBlock(text="c" * 4000), mid="a"),
        )
    )
    assert result.est_tokens == (400 + 8000) // 4, "the estimate is not capped, unlike the searchable text"


def test_the_preview_is_the_first_user_message_with_its_whitespace_collapsed() -> None:
    result = extract(
        session(
            message("system", TextBlock(text="injected caveat"), mid="s"),
            message("assistant", TextBlock(text="hello, I am first to speak"), mid="a"),
            message("user", TextBlock(text="  Fix   the\nflaky test  "), mid="u1"),
            message("user", TextBlock(text="a second question"), mid="u2"),
        )
    )
    assert result.preview == "Fix the flaky test"


def test_a_long_first_message_is_cut_to_160_characters() -> None:
    result = extract(session(message("user", TextBlock(text="word " * 200), mid="u")))
    assert result.preview is not None
    assert len(result.preview) == 160
    assert result.preview.startswith("word word")


def test_a_session_with_no_user_text_has_no_preview() -> None:
    assert extract(session(message("assistant", TextBlock(text="hi"), mid="a"))).preview is None
    assert extract(session(message("user", TextBlock(text="   "), mid="u"))).preview is None
    assert extract(session()).preview is None
