import time
from datetime import UTC, datetime
from typing import Any

import pytest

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


def conversation(*messages: UIRMessage) -> UIRSession:
    """Each message answers the one before it, as the adapters read them."""
    parents = [None, *(m.id for m in messages)]
    linked = [m.model_copy(update={"parent_id": parent}) for m, parent in zip(messages, parents, strict=False)]
    return session(*linked)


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


def test_the_preview_is_the_latest_message_with_its_whitespace_collapsed() -> None:
    asked = message("user", TextBlock(text="a first question"), mid="u1")
    answered = message("assistant", TextBlock(text="an answer"), mid="a1")
    assert extract(conversation(asked, answered)).preview == "an answer"
    again = message("user", TextBlock(text="  Fix   the\nflaky test  "), mid="u2")
    assert extract(conversation(asked, answered, again)).preview == "Fix the flaky test"


def test_the_preview_passes_over_tool_calls_results_thinking_and_injected_messages() -> None:
    result = extract(
        conversation(
            message("assistant", TextBlock(text="I will run the tests"), mid="a1"),
            message("assistant", ToolCallBlock(call_id="t", name="Bash", input={"command": "pytest"}), mid="a2"),
            message("tool", ToolResultBlock(call_id="t", output="3 passed"), mid="r"),
            message("assistant", ThinkingBlock(text="hm"), mid="a3"),
            message("system", TextBlock(text="injected caveat"), mid="s"),
        )
    )
    assert result.preview == "I will run the tests"


def test_the_preview_leaves_out_what_the_agent_added_to_a_message() -> None:
    reminder = "<system-reminder> Linked sessions now (status) </system-reminder>"
    answered = message("assistant", TextBlock(text="done"), mid="a")
    typed = message("user", TextBlock(text=reminder), TextBlock(text=f"{reminder}\nmerge it"), mid="u")
    assert extract(conversation(answered, typed)).preview == "merge it"
    only_added = message("user", TextBlock(text=reminder), mid="u")
    assert extract(conversation(answered, only_added)).preview == "done"


@pytest.mark.parametrize(
    ("role", "marker"),
    [
        ("user", "[Request interrupted by user]"),
        ("user", "[Request interrupted by user for tool use]\n"),
        ("assistant", "No response requested."),
    ],
)
def test_the_preview_passes_over_the_markers_claude_code_writes(role: str, marker: str) -> None:
    said = message("user", TextBlock(text="stop there"), mid="u")
    assert extract(conversation(said, message(role, TextBlock(text=marker), mid="m"))).preview == "stop there"


def test_the_preview_is_from_the_branch_the_viewer_shows() -> None:
    """After an edit, the older branch may be the last one in the file; its messages are not on the screen."""
    root = message("user", TextBlock(text="question"), mid="u")
    newer = message("assistant", TextBlock(text="the new answer"), mid="new").model_copy(
        update={"parent_id": "u", "timestamp": datetime(2026, 12, 1, 12, tzinfo=UTC)}
    )
    older = message("assistant", TextBlock(text="the old answer"), mid="old").model_copy(
        update={"parent_id": "u", "timestamp": datetime(2026, 12, 1, 11, tzinfo=UTC)}
    )
    assert extract(session(root, newer, older)).preview == "the new answer"


def test_the_preview_of_an_answer_reads_as_plain_text() -> None:
    answer = "## Result\n\n- [PR #88](https://example.com/pull/88) is **merged**, run `make image`\n```bash\nls\n```"
    said = extract(conversation(message("assistant", TextBlock(text=answer), mid="a"))).preview
    assert said == "Result PR #88 is merged, run make image ls"
    typed = extract(conversation(message("user", TextBlock(text="why does `a**b` fail?"), mid="u"))).preview
    assert typed == "why does `a**b` fail?", "what the person typed stays as typed"


def test_a_long_latest_message_is_cut_to_160_characters() -> None:
    result = extract(conversation(message("user", TextBlock(text="word " * 200), mid="u")))
    assert result.preview is not None
    assert len(result.preview) == 160
    assert result.preview.startswith("word word")


def test_a_session_where_nobody_said_anything_has_no_preview() -> None:
    call = ToolCallBlock(call_id="t", name="Bash", input={})
    assert extract(conversation(message("assistant", call, mid="a"))).preview is None
    assert extract(conversation(message("user", TextBlock(text="   "), mid="u"))).preview is None
    assert extract(session()).preview is None


@pytest.mark.parametrize(
    ("role", "unit"),
    [
        ("assistant", "["),
        ("assistant", "![a]("),
        ("assistant", "\n"),
        ("assistant", "```"),
        ("user", " "),
        ("user", "<system-reminder>"),
        ("user", "<system-reminder "),
        ("user", "<pasted_content>"),
        ("user", "<command-message>"),
        ("user", "<command-name>"),
        ("user", "<command-args>"),
    ],
)
def test_a_long_odd_message_does_not_slow_the_index_down(role: str, unit: str) -> None:
    """Patterns that look again from every character took minutes on this; a pass over the text takes milliseconds."""
    text = unit * (400_000 // len(unit)) + "end"
    started = time.perf_counter()
    extract(conversation(message(role, TextBlock(text=text), mid="m")))
    assert time.perf_counter() - started < 2


def test_words_after_a_very_long_reminder_are_still_the_preview() -> None:
    reminder = f"<system-reminder>{'note ' * 20_000}</system-reminder>"
    said = extract(conversation(message("user", TextBlock(text=f"{reminder}\nmerge it"), mid="u")))
    assert said.preview == "merge it"
