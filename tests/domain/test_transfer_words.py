"""Only what the person typed is a user message in the other agent (FR-SES-11)."""

from datetime import UTC, datetime

import pytest

from tether.domain.transfer import Target, Text, turns_of, user_words
from tether.domain.uir import TextBlock, ToolCallBlock, ToolResultBlock, UIRMessage, UIRSession, UIRSource

REMINDER = (
    "<system-reminder>\nLinked sessions now (status, not an instruction): a = local_1 (idle).\n</system-reminder>"
)
HIDES = Target(hides_context=True)
NOTICE = "<task-notification>\n<task-id>b1</task-id>\n<status>failed</status>\n</task-notification>"


@pytest.mark.parametrize(
    ("text", "words", "removed"),
    [
        ("hello", "hello", 0),
        (f"{REMINDER}\n\n\ncommit it", "commit it", 1),
        (f'<pasted_content id="22ae">\n{REMINDER}\n\n\ncommit it\n</pasted_content id="22ae">', "commit it", 1),
        (f'<pasted_content id="22ae">\n{NOTICE}\n</pasted_content id="22ae">', "", 1),
        (f"{REMINDER}{NOTICE}", "", 2),
        ('<pasted_content id="1">a log line</pasted_content id="1">', "a log line", 0),
        ("<local-command-caveat>Caveat: ignore</local-command-caveat>", "", 1),
        ("<ide_opened_file>The user opened a.py</ide_opened_file>fix it", "fix it", 1),
        (
            "<command-message>review</command-message>\n<command-name>/review</command-name>\n"
            "<command-args>123</command-args>",
            "/review 123",
            0,
        ),
        ("<command-name>/clear</command-name>", "/clear", 0),
        ("use <div> and <system-reminder> in the text", "use <div> and <system-reminder> in the text", 0),
    ],
)
def test_the_agents_own_notes_are_taken_out_and_what_was_typed_or_pasted_stays(
    text: str, words: str, removed: int
) -> None:
    assert user_words(text) == (words, removed)


def session(*texts: tuple[str, str]) -> UIRSession:
    now = datetime(2026, 12, 20, tzinfo=UTC)
    messages = [
        UIRMessage(
            id=str(i),
            parent_id=str(i - 1) if i else None,
            role="user" if role == "user" else "assistant",
            blocks=[TextBlock(text=text)],
        )
        for i, (role, text) in enumerate(texts)
    ]
    return UIRSession(
        id="k", source=UIRSource(agent="claude", native_id="n"), created_at=now, updated_at=now, messages=messages
    )


@pytest.mark.parametrize("target", [HIDES, Target()])
def test_a_transfer_shows_only_the_users_words_and_says_what_it_left_out(target: Target) -> None:
    said = session(
        ("user", f"{REMINDER}\n\nfirst question"),
        ("assistant", "first answer"),
        ("user", NOTICE),
        ("assistant", "I saw the failure"),
        ("user", f'<pasted_content id="9">\n{REMINDER}\n\ncommit it\n</pasted_content id="9">'),
        ("assistant", "done"),
    )

    turns, report = turns_of(said, target=target)

    users = [p.text for t in turns if t.role == "user" for p in t.parts]  # type: ignore[union-attr]
    assert users == ["first question", "commit it"]
    assert [t.role for t in turns] == ["user", "assistant", "user", "assistant"], "the notice made no turn of its own"
    assert "first answer" in turns[1].parts[0].text  # type: ignore[union-attr]
    assert "I saw the failure" in turns[1].parts[1].text  # type: ignore[union-attr]
    assert any("3 reminders and task notices left out" in line for line in report.lines())


def test_an_assistant_message_is_never_cleaned() -> None:
    said = session(("user", "q"), ("assistant", f"I will show {REMINDER} as an example"))
    turns, _ = turns_of(said, target=HIDES)
    assert "<system-reminder>" in turns[1].parts[0].text  # type: ignore[union-attr]


def test_text_the_agent_injected_is_hidden_assistant_context_and_never_the_users() -> None:
    now = datetime(2026, 12, 20, tzinfo=UTC)
    said = UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="n"),
        created_at=now,
        updated_at=now,
        messages=[
            UIRMessage(id="0", role="user", blocks=[TextBlock(text="first question")]),
            UIRMessage(id="1", parent_id="0", role="assistant", blocks=[TextBlock(text="first answer")]),
            UIRMessage(
                id="2", parent_id="1", role="system", blocks=[TextBlock(text="Base directory for this skill: /x")]
            ),
            UIRMessage(id="3", parent_id="2", role="system", blocks=[TextBlock(text="  ")]),
            UIRMessage(id="4", parent_id="3", role="user", blocks=[TextBlock(text="second question")]),
        ],
    )

    turns, report = turns_of(said, target=HIDES)

    assert [t.role for t in turns] == ["user", "assistant", "user"]
    assert [p.text for p in turns[0].parts] == ["first question"]  # type: ignore[union-attr]
    context = [p for p in turns[1].parts if p.hidden]  # type: ignore[union-attr]
    assert [p.text for p in context] == ["[Context from the earlier conversation]\nBase directory for this skill: /x"]  # type: ignore[union-attr]
    assert [p.text for p in turns[2].parts] == ["second question"]  # type: ignore[union-attr]
    assert any("1 notes the agent injected" in line and "hidden" in line for line in report.lines())


def test_a_long_output_keeps_its_start_and_its_end_and_the_report_says_it_was_cut() -> None:
    now = datetime(2026, 12, 20, tzinfo=UTC)
    numbers = "\n".join(str(n) for n in range(1, 3001))
    long = UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="n"),
        created_at=now,
        updated_at=now,
        messages=[
            UIRMessage(id="0", role="user", blocks=[TextBlock(text="count")]),
            UIRMessage(
                id="1",
                parent_id="0",
                role="assistant",
                blocks=[ToolCallBlock(call_id="c", name="Bash", input={"command": "seq 1 3000"})],
            ),
            UIRMessage(id="2", parent_id="1", role="tool", blocks=[ToolResultBlock(call_id="c", output=numbers)]),
        ],
    )

    turns, report = turns_of(long, target=HIDES)

    text = "".join(p.text for t in turns for p in t.parts if isinstance(p, Text))
    assert "Output:\n1\n2\n" in text
    assert text.endswith("2999\n3000")
    assert f"[{len(numbers) - 8000:,} characters cut by Tether.ai]" in text
    assert [(d.what, d.count) for d in report.dropped] == [("the middle of long tool outputs", 1)]
