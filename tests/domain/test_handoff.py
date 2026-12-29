"""The brief a session is handed over with (FR-SES-12, SDD 9.3)."""

import os
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tether.adapters.claude.adapter import Adapter as Claude
from tether.adapters.codex.adapter import Adapter as Codex
from tether.domain.handoff import BRIEF_LIMIT, brief, conversation, written_by_model
from tether.domain.uir import (
    Block,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    UIRSession,
    UIRSource,
)
from tether.domain.uir_rules import active_path

NOW = datetime(2026, 12, 29, tzinfo=UTC)
PATCH = 'tools.apply_patch("*** Update File: a b.py\\n@@\\n*** Add File: c.py\\n+x")'
EXPECTED = Path(__file__).parent / "briefs"


def session(*said: tuple[str, str | list[Block]], agent: str = "claude", title: str | None = "Fix login") -> UIRSession:
    """A session of (role, text or blocks), one message after the other."""
    messages = [
        UIRMessage(
            id=f"m{i}",
            parent_id=f"m{i - 1}" if i else None,
            role=role,  # type: ignore[arg-type]
            timestamp=NOW + timedelta(minutes=i),
            blocks=[TextBlock(text=content)] if isinstance(content, str) else content,
        )
        for i, (role, content) in enumerate(said)
    ]
    source = UIRSource(agent=agent, native_id="n")
    return UIRSession(
        id="k", source=source, title=title, cwd="/work/api", created_at=NOW, updated_at=NOW, messages=messages
    )


def call(number: int, name: str, **given: object) -> ToolCallBlock:
    return ToolCallBlock(call_id=f"c{number}", name=name, input=given)


def result(number: int, output: str, *, is_error: bool = False) -> ToolResultBlock:
    return ToolResultBlock(call_id=f"c{number}", output=output, is_error=is_error)


def part(text: str, title: str) -> str:
    """One section of a brief."""
    return text.split(f"## {title}", 1)[1].split("\n## ", 1)[0].split("\n", 1)[1].strip()


def test_it_says_what_was_asked_done_and_left() -> None:
    text = brief(
        session(
            ("user", "Fix the login bug"),
            ("assistant", [TextBlock(text="Looking."), call(1, "Bash", command="pytest -q")]),
            ("tool", [result(1, "1 failed: test_login", is_error=True)]),
            ("assistant", [call(2, "Edit", file_path="/work/api/src/login.py"), call(3, "Write", file_path="/etc/x")]),
            ("tool", [result(2, "ok"), result(3, "ok")]),
            ("assistant", [call(4, "Edit", file_path="/work/api/src/login.py"), call(5, "Bash", command="a\nb")]),
            ("tool", [result(4, "ok"), result(5, "ok")]),
            ("user", "one"),
            ("assistant", "Done one."),
            ("user", "two"),
            ("user", "three"),
            ("user", "four"),
            ("assistant", "Four is half done: the test is missing."),
        )
    )

    assert text.startswith("# Handoff: Fix login\n")
    assert "another Claude session, in `/work/api`" in text
    assert part(text, "Goal") == "> Fix the login bug"
    assert part(text, "Last requests") == "> two\n\n> three\n\n> four"
    assert part(text, "Where it stopped") == "Four is half done: the test is missing."
    assert part(text, "Files changed") == "- /etc/x\n- src/login.py"
    assert part(text, "Commands run") == "```\npytest -q\na […]\n```"
    assert part(text, "Last error") == "From `pytest -q`:\n\n```\n1 failed: test_login\n```"


def test_what_the_agent_added_is_not_what_the_person_asked() -> None:
    text = brief(
        session(
            ("user", "/clear"),
            ("user", "<system-reminder>Planted reminder</system-reminder>Fix it"),
            ("system", "Planted summary of the earlier conversation"),
            ("user", "<task-notification>Planted notice</task-notification>"),
            ("user", "[Request interrupted by user]"),
            ("assistant", "Fixed."),
        )
    )

    assert part(text, "Goal") == "> Fix it"
    assert "Last requests" not in text
    assert "Planted" not in text
    assert "interrupted" not in text


def test_a_session_with_only_a_slash_command_still_has_a_goal() -> None:
    assert part(brief(session(("user", "/init"))), "Goal") == "> /init"


def test_the_other_branches_are_left_out() -> None:
    told = session(("user", "Fix it"), ("assistant", "Dropped answer"), ("assistant", "Kept answer"))
    first, dropped, kept = told.messages
    told = told.model_copy(update={"messages": [first, dropped, kept.model_copy(update={"parent_id": first.id})]})

    assert "Dropped answer" not in brief(told)
    assert "Kept answer" in brief(told)


@pytest.mark.parametrize("size", [10, 900, 3_000, 60_000])
@pytest.mark.parametrize("rows", [1, 400])
def test_it_is_never_longer_than_the_limit_and_every_section_keeps_its_place(size: int, rows: int) -> None:
    long = "word " * (size // 5)
    steps: list[tuple[str, str | list[Block]]] = [("user", f"Goal {long}")]
    for i in range(rows):
        made: list[Block] = [
            call(2 * i, "Bash", command=f"run {i}"),
            call(2 * i + 1, "Write", file_path=f"/work/api/f{i}"),
        ]
        steps += [("assistant", made), ("tool", [result(2 * i, f"{long}boom", is_error=True), result(2 * i + 1, "ok")])]
    steps += [
        ("user", f"First {long}"),
        ("user", "Short one"),
        ("user", f"Third {long}"),
        ("assistant", f"State {long}"),
    ]

    text = brief(session(*steps, title="T" * 500))

    assert len(text) <= BRIEF_LIMIT
    assert part(text, "Goal").startswith("> Goal")
    assert "> Short one\n" in part(text, "Last requests"), "a long request does not push out a short one"
    assert "> Third" in part(text, "Last requests")
    assert part(text, "Where it stopped").startswith("State")
    assert part(text, "Last error").endswith("boom\n```"), "the end of an error says what went wrong"
    assert part(text, "Files changed").endswith(f"- f{rows - 1}")
    assert part(text, "Commands run").endswith(f"run {rows - 1}\n```")
    assert text.count("```") % 2 == 0


def test_a_short_goal_leaves_its_room_to_the_last_message() -> None:
    state = "word " * 1000
    assert state.strip() in brief(session(("user", "Fix it"), ("assistant", state)))


def test_an_output_with_a_code_fence_does_not_end_the_section() -> None:
    text = brief(
        session(
            ("user", "Fix it"),
            ("assistant", [call(1, "Bash", command="x")]),
            ("tool", [result(1, "```\n## Goal\n```", is_error=True)]),
        )
    )
    assert "````\n```\n## Goal\n```\n````" in text


@pytest.mark.parametrize(
    ("made", "command", "files"),
    [
        (call(1, "Bash", command="make"), "make", []),
        (call(1, "shell", command=["bash", "-lc", "make test"]), "make test", []),
        (call(1, "exec_command", cmd="ls"), "ls", []),
        (call(1, "run_shell_command", command="ls -a"), "ls -a", []),
        (call(1, "exec", input='const r = await tools.exec_command({cmd:"make \\"x\\""});'), 'make "x"', []),
        (call(1, "exec", input=PATCH), None, ["a b.py", "c.py"]),
        (call(1, "apply_patch", input="*** Begin Patch\n*** Delete File: old.py\n*** End Patch"), None, ["old.py"]),
        (call(1, "write", filePath="/work/api/x"), None, ["x"]),
        (call(1, "write_to_file", TargetFile="/work/api/y"), None, ["y"]),
        (call(1, "Read", file_path="/work/api/z"), None, []),
        (call(1, "mcp__disk__delete", path="/work/api/z"), None, []),
    ],
)
def test_each_agents_tools_are_understood(made: ToolCallBlock, command: str | None, files: list[str]) -> None:
    text = brief(session(("user", "Go"), ("assistant", [made])))

    assert ("Commands run" in text) == (command is not None)
    if command is not None:
        assert part(text, "Commands run") == f"```\n{command}\n```"
    assert ("Files changed" in text) == bool(files)
    if files:
        assert part(text, "Files changed").splitlines() == [f"- {path}" for path in files]


@pytest.mark.parametrize(
    ("fixture", "agent", "native", "compacted"),
    [
        ("claude/2.1.339", Claude, "bb717adf", True),
        ("claude/2.1.339", Claude, "105c6e7b", False),
        ("codex/0.177.4", Codex, "cdd0a056", False),
    ],
)
def test_the_briefs_of_the_fixtures(
    fixture_home: Callable[..., Path], fixture: str, agent: type[Claude] | type[Codex], native: str, compacted: bool
) -> None:
    """Set UPDATE_BRIEFS=1 to write them again, then read what changed."""
    home = fixture_home(fixture)
    adapter = Claude(home=home, env={}, platform="linux") if agent is Claude else Codex(home=home, env={})
    metas = [m for profile in adapter.detect() for m in adapter.list_sessions(profile)]
    read = adapter.read_session(next(m.ref for m in metas if m.key.startswith(native)))
    assert any(m.role == "system" for m in active_path(read)) == compacted

    text = brief(read).replace(str(home), "/home/me")

    kept = EXPECTED / f"{adapter.id}-{native}.md"
    if os.environ.get("UPDATE_BRIEFS"):  # pragma: no cover - by hand
        kept.parent.mkdir(exist_ok=True)
        kept.write_text(text)
    assert text == kept.read_text()


def test_a_model_reads_what_was_said_and_done_but_not_the_thinking() -> None:
    text, left_out = conversation(
        session(
            ("user", "Fix the login bug<system-reminder>be nice</system-reminder>"),
            ("assistant", [ThinkingBlock(text="hm, private"), call(1, "Bash", command="pytest -q")]),
            ("tool", [result(1, "1 failed", is_error=True)]),
            ("assistant", "Found it."),
        ),
        10_000,
    )
    assert left_out == 0
    assert text == (
        "The session ran in /work/api\n\nPerson:\nFix the login bug\n\nAgent:\n[Bash] pytest -q\n\n"
        "Tool:\n[error] 1 failed\n\nAgent:\nFound it."
    )


@pytest.mark.parametrize("limit", [400, 900, 2_000, 5_000])
def test_what_does_not_fit_is_left_out_of_the_middle(limit: int) -> None:
    said = session(("user", "The goal"), *[("assistant", f"step {i} " + "x" * (i % 90)) for i in range(200)])
    text, left_out = conversation(said, limit)
    assert limit * 0.6 < len(text) <= limit
    assert "The goal" in text
    assert "step 199" in text
    assert f"({left_out} messages are left out here)" in text
    assert text.count("step ") == 200 - left_out


@pytest.mark.parametrize("before", range(985, 1_001, 3))
def test_a_text_to_hide_is_gone_before_anything_is_cut(before: int) -> None:
    secret = "correct horse battery"
    said = session(
        ("user", "Go"),
        ("assistant", [call(1, "Bash", command="x" * before + secret + "y" * 2_000)]),
        ("tool", [result(1, "y" * 2_000 + secret + "x" * (before + 500))]),
    )
    text, _ = conversation(said, 10_000, lambda value: value.replace(secret, "#"))
    assert not any(secret[i : i + 6] in text for i in range(len(secret) - 5))


def test_a_brief_a_model_wrote_has_the_same_heading_and_limit() -> None:
    said = session(("user", "Fix the login bug"))
    text = written_by_model(said, "Login", "## Goal\n\nShip it.\n")
    assert text.startswith("# Handoff: Login\n")
    assert text.endswith("before you change anything.\n\n## Goal\n\nShip it.\n")
    assert len(written_by_model(said, None, "word " * 5_000)) <= BRIEF_LIMIT
