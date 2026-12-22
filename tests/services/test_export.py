from datetime import UTC, datetime
from pathlib import Path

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
from tether.services import export

GOLDEN = Path(__file__).parent / "golden"
T0 = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
T1 = datetime(2026, 12, 14, 9, 5, tzinfo=UTC)


def sample() -> UIRSession:
    return UIRSession(
        id="abcdef0123456789",
        source=UIRSource(agent="claude", native_id="n1"),
        title="Fix the <login> bug",
        cwd="/home/user/app",
        created_at=T0,
        updated_at=T1,
        messages=[
            UIRMessage(id="m1", role="user", timestamp=T0, blocks=[TextBlock(text="Why does login fail?")]),
            UIRMessage(
                id="m2",
                parent_id="m1",
                role="assistant",
                timestamp=T0,
                model="claude-sonnet-5-5",
                blocks=[
                    ThinkingBlock(text="Let me look at the file."),
                    TextBlock(text="I'll read it."),
                    ToolCallBlock(call_id="c1", name="Read", input={"path": "auth.py"}),
                ],
            ),
            UIRMessage(
                id="m3",
                parent_id="m2",
                role="tool",
                blocks=[ToolResultBlock(call_id="c1", output="def login():\n    ```\n    pass")],
            ),
            UIRMessage(
                id="m4",
                parent_id="m3",
                role="assistant",
                timestamp=T1,
                blocks=[ImageBlock(media_type="image/png", data_b64="AAAA"), TextBlock(text="Fixed.")],
            ),
            UIRMessage(id="side", parent_id="m1", role="assistant", timestamp=T0, blocks=[TextBlock(text="old try")]),
        ],
    )


def test_markdown_of_a_session_matches_the_golden_file() -> None:
    expected = (GOLDEN / "export_basic.md").read_text()
    assert export.to_markdown(sample()) == expected


def test_a_code_fence_is_longer_than_any_backticks_in_its_content() -> None:
    text = export.to_markdown(sample())
    assert "````\ndef login():\n    ```\n    pass\n````" in text, "the result's own fence cannot close ours"


def test_a_session_without_messages_or_title_still_exports() -> None:
    empty = UIRSession(id="k", source=UIRSource(agent="x", native_id="n"), created_at=T0, updated_at=T0)
    text = export.to_markdown(empty)
    assert text.startswith("# Untitled session\n")
    assert text.endswith("\n")


def test_uir_json_round_trips_to_the_same_session() -> None:
    session = sample()
    again = UIRSession.model_validate_json(export.to_uir_json(session))
    assert again == session


def test_file_names_are_safe_ascii() -> None:
    session = sample().model_copy(update={"title": '../../etc/passwd: "quote" é 😀'})
    name = export.file_name(session, "abcdef0123456789", "md")
    assert name == "etc-passwd-quote-abcdef.md"
    assert (
        export.file_name(sample().model_copy(update={"title": None}), "123456789", "uir.json")
        == "session-123456.uir.json"
    )


def test_a_session_without_a_name_is_exported_under_the_title_the_list_shows() -> None:
    unnamed = sample().model_copy(update={"title": None})
    assert export.to_markdown(export.titled(unnamed, "First prompt")).startswith("# First prompt\n")
    assert export.titled(sample(), "First prompt").title == "Fix the <login> bug"
    assert export.titled(unnamed, None).title is None
