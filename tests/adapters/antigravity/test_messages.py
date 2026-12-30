"""Messages come from the plain-JSON transcript Antigravity writes beside each conversation."""

import json
from collections.abc import Callable
from pathlib import Path

from tether.adapters.sdk import antigravity_transcript as transcript
from tether.domain.uir import TextBlock, ThinkingBlock, ToolCallBlock, ToolResultBlock

PLAIN = "a1000000-0000-4000-8000-000000000001"
BARE = "a1000000-0000-4000-8000-000000000002"


def app_folder(fixture_home: Callable[..., Path]) -> Path:
    return fixture_home("antigravity/2.39.0") / ".gemini" / "antigravity"


def test_a_conversation_is_read_with_its_tool_calls_and_their_results(fixture_home: Callable[..., Path]) -> None:
    messages = transcript.read(app_folder(fixture_home), PLAIN)

    assert messages is not None
    assert [m.role for m in messages] == ["user", "assistant", "system", "assistant"]
    asked, worked, failed, answered = messages
    assert asked.blocks == [TextBlock(text="Add a greeting to app.py and run it")], "without the app's own notes"
    thinking, read, run, first, second = worked.blocks
    assert thinking == ThinkingBlock(text="I should read the file first.")
    assert isinstance(read, ToolCallBlock)
    assert isinstance(run, ToolCallBlock)
    assert (read.name, run.input["CommandLine"]) == ("read_file", "python app.py")
    assert first == ToolResultBlock(call_id=read.call_id, output="def main():\n    pass\n")
    assert second == ToolResultBlock(call_id=run.call_id, output="hello\n")
    assert failed.blocks == [TextBlock(text="The model is busy. Trying again.")]
    assert answered.model == "gemini-4-hydrogen-high"
    assert answered.usage is not None
    assert (answered.usage.input_tokens, answered.usage.output_tokens, answered.usage.cache_read_tokens) == (
        120,
        30,
        40,
    )
    assert [m.id for m in messages] == ["step-0", "step-1", "step-4", "step-5"]
    assert [m.parent_id for m in messages] == [None, "step-0", "step-1", "step-4"], "one conversation, in order"


def test_a_conversation_without_a_transcript_has_none(fixture_home: Callable[..., Path]) -> None:
    assert transcript.read(app_folder(fixture_home), BARE) is None


def test_the_full_transcript_is_read_and_the_short_one_when_it_is_missing(fixture_home: Callable[..., Path]) -> None:
    app = app_folder(fixture_home)
    logs = app / "brain" / PLAIN / ".system_generated" / "logs"
    short = [json.loads(line) for line in (logs / "transcript.jsonl").read_text().splitlines()]
    short[-1]["content"] = "Cut short"
    (logs / "transcript.jsonl").write_text("".join(json.dumps(r) + "\n" for r in short))

    assert TextBlock(text="Cut short") not in (transcript.read(app, PLAIN) or [])[-1].blocks

    (logs / "transcript_full.jsonl").unlink()
    assert (transcript.read(app, PLAIN) or [])[-1].blocks == [TextBlock(text="Cut short")]


def test_a_line_still_being_written_and_an_unknown_record_stop_nothing(fixture_home: Callable[..., Path]) -> None:
    app = app_folder(fixture_home)
    full = app / "brain" / PLAIN / ".system_generated" / "logs" / "transcript_full.jsonl"
    with full.open("a") as handle:
        handle.write(json.dumps({"step_index": 6, "source": "SYSTEM", "type": "CONVERSATION_HISTORY"}) + "\n")
        handle.write(json.dumps({"step_index": 7, "source": "MODEL", "type": "VIEW_FILE", "content": "stray"}) + "\n")
        handle.write('{"step_index": 8, "type": "PLANNER_RE')

    messages = transcript.read(app, PLAIN) or []

    assert [m.role for m in messages] == ["user", "assistant", "system", "assistant", "system"]
    assert messages[-1].blocks == [TextBlock(text="stray")], "a result nobody asked for is shown by itself"
