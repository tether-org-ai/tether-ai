"""A session written into Codex must show its conversation when Codex opens it (found sending a real 522-message
Claude Code session to Codex: `codex resume` opened it empty).

Codex does not build what it shows from the `response_item` records, which are only what the model is sent. It builds
the turns from event records: `task_started`, `user_message`, `agent_message` and `task_complete`. A rollout with
messages and no events resumes with the right name and folder and no history."""

import json
import shutil
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from tests.adapters.codex.rollouts import Rollout
from tether.adapters.codex import rollout
from tether.adapters.codex.importer import rebuild
from tether.domain.uir import (
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    UIRSession,
    UIRSource,
)

NOW = datetime(2026, 12, 19, 21, 36, tzinfo=UTC)


def claude_session(pairs: int) -> UIRSession:
    """What a Claude Code session of `pairs` exchanges is made of: replies that hold tool calls and thinking, and the
    tool results that come back as their own messages."""
    messages: list[UIRMessage] = []
    parent: str | None = None

    def add(role: str, *blocks: Any) -> None:
        nonlocal parent
        mid = f"m{len(messages)}"
        messages.append(UIRMessage(id=mid, parent_id=parent, role=role, blocks=list(blocks)))  # type: ignore[arg-type]
        parent = mid

    for n in range(pairs):
        add("user", TextBlock(text=f"question {n}"))
        add(
            "assistant",
            ThinkingBlock(text="hm"),
            TextBlock(text=f"let me look {n}"),
            ToolCallBlock(call_id=f"c{n}", name="Bash", input={"command": "ls"}),
        )
        add("tool", ToolResultBlock(call_id=f"c{n}", output=f"files {n}"))
        add("assistant", TextBlock(text=f"answer {n}"))
    return UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="old"),
        cwd="/work/app",
        created_at=NOW,
        updated_at=NOW,
        messages=messages,
    )


def records_of(text: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in text.splitlines()]


def kinds(records: list[dict[str, Any]]) -> list[str]:
    return [r["type"] if r["type"] != "event_msg" else r["payload"]["type"] for r in records]


def test_every_message_of_a_claude_session_comes_with_the_events_codex_builds_its_turns_from() -> None:
    built = rebuild(claude_session(3), "new-id", cwd="/work/app", version="0.179.0")
    records = records_of(built.content.decode())
    events = [r["payload"] for r in records if r["type"] == "event_msg"]
    asked = [e["message"] for e in events if e["type"] == "user_message"]
    assert asked == ["question 0", "question 1", "question 2"]  # only what was typed: no tool output as a user message
    said = [e["message"] for e in events if e["type"] == "agent_message"]
    assert said == ["let me look 0", "answer 0", "let me look 1", "answer 1", "let me look 2", "answer 2"]
    # one Codex turn for each thing typed, opened before it and closed after the last reply
    assert kinds(records).count("task_started") == kinds(records).count("task_complete") == 3
    assert kinds(records)[:4] == ["session_meta", "task_started", "response_item", "user_message"]
    assert kinds(records)[-1] == "task_complete"


def test_a_tool_call_and_its_output_are_assistant_messages_the_model_reads_and_no_event_shows() -> None:
    records = records_of(rebuild(claude_session(2), "new-id", cwd="/w", version="0.179.0").content.decode())
    said = {r["payload"]["message"] for r in records if r["type"] == "event_msg" and "message" in r["payload"]}
    hidden = [
        r for r in records if r["type"] == "response_item" and "I called Bash" in r["payload"]["content"][0]["text"]
    ]
    assert len(hidden) == 2
    for record in hidden:
        assert record["payload"]["role"] == "assistant"
        text = record["payload"]["content"][0]["text"]
        assert "Output:\nfiles" in text  # the call and what it printed are one message
        assert text not in said
    assert not [
        r for r in records if r["type"] == "response_item" and r["payload"]["role"] == "user" and "Output" in str(r)
    ]
    assert all("_hidden" not in r for r in records)
    # the model reads the call before the answer that follows it, inside the same turn
    first_turn = records[: kinds(records).index("task_complete")]
    order = [r["payload"]["content"][0]["text"][:13] for r in first_turn if r["type"] == "response_item"]
    assert order == ["question 0", "let me look 0", "I called Bash", "answer 0"]


def test_a_turn_that_holds_only_hidden_content_still_opens_and_closes_cleanly() -> None:
    session = claude_session(1).model_copy(update={"messages": claude_session(1).messages[:3]})
    # a question, a reply that only runs a tool, and its output
    records = records_of(rebuild(session, "new-id", cwd="/w", version="0.179.0").content.decode())
    assert kinds(records)[-1] == "task_complete"
    assert kinds(records).count("task_started") == 1
    complete = records[-1]["payload"]
    assert complete["last_agent_message"] == "let me look 0"


def test_a_turn_is_opened_before_its_messages_and_closed_by_the_same_id() -> None:
    records = records_of(rebuild(claude_session(4), "new-id", cwd="/w", version="0.179.0").content.decode())
    open_turn: str | None = None
    ids: list[str] = []
    for r in records:
        payload = r["payload"]
        if r["type"] == "event_msg" and payload["type"] == "task_started":
            assert open_turn is None, "a turn was opened inside another"
            open_turn = payload["turn_id"]
            ids.append(open_turn)
        elif r["type"] == "event_msg" and payload["type"] == "task_complete":
            assert payload["turn_id"] == open_turn
            open_turn = None
        elif r["type"] in ("response_item", "event_msg"):
            assert open_turn is not None, "a message outside any turn"
    assert open_turn is None
    assert len(set(ids)) == 4  # one turn for each question, whatever tools ran inside it


def test_the_ordinals_run_without_a_gap_and_the_first_record_names_no_history_mode() -> None:
    records = records_of(rebuild(claude_session(2), "new-id", cwd="/w", version="0.179.0").content.decode())
    assert [r["ordinal"] for r in records] == list(range(len(records)))
    assert "history_mode" not in records[0]["payload"]  # a rollout with these events is a `legacy` one


def test_the_events_add_no_message_when_tether_reads_the_rollout_again(tmp_path: Path) -> None:
    built = rebuild(claude_session(2), "01a2903b-bfdb-7715-af32-52b30a9fbe7e", cwd="/w", version="0.179.0")
    path = tmp_path / "rollout-2026-12-19T21-36-04-01a2903b-bfdb-7715-af32-52b30a9fbe7e.jsonl"
    path.write_bytes(built.content)
    session = rollout.read_rollout(path, "k", None)
    assert [m.role for m in session.messages] == ["user", "assistant"] * 2
    assert rollout.scan_rollout(path).first_prompt == "question 0"


def test_a_codex_session_gets_the_events_for_what_was_typed_and_said_and_not_for_codexs_own_notes(
    tmp_path: Path,
) -> None:
    source = (
        Rollout(tmp_path)
        .injected("user", "<environment_context>\n  <cwd>/x</cwd>\n</environment_context>")
        .user("add goodbye()")
        .reply("Done.")
        .user("thanks")
        .reply("Welcome.")
    )
    session = rollout.read_rollout(source.path, "k", None)
    records = records_of(rebuild(session, "new-id", cwd="/work/here", version="0.179.0").content.decode())
    events = [r["payload"] for r in records if r["type"] == "event_msg"]
    assert [e["message"] for e in events if e["type"] == "user_message"] == ["add goodbye()", "thanks"]
    assert [e["message"] for e in events if e["type"] == "agent_message"] == ["Done.", "Welcome."]
    assert kinds(records).count("task_started") == 2


def _resume(home: Path, thread: str) -> tuple[int, list[tuple[str, str]]]:
    """What a real Codex shows for the thread: it is asked, as the terminal and the desktop app ask it, to resume it,
    and then for its turns."""
    process = subprocess.Popen(  # noqa: S603 - the Codex found on PATH, with a throwaway home
        [shutil.which("codex") or "codex", "app-server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={"PATH": "/usr/bin:/bin", "HOME": str(home), "CODEX_HOME": str(home)},
        text=True,
    )
    assert process.stdin is not None
    assert process.stdout is not None

    def ask(number: int, method: str, params: dict[str, Any]) -> dict[str, Any]:
        process.stdin.write(json.dumps({"id": number, "method": method, "params": params}) + "\n")  # type: ignore[union-attr]
        process.stdin.flush()  # type: ignore[union-attr]
        deadline = time.time() + 60
        while time.time() < deadline:
            line = process.stdout.readline()  # type: ignore[union-attr]
            reply = json.loads(line)
            if reply.get("id") == number:
                assert "error" not in reply, reply
                return reply["result"]  # type: ignore[no-any-return]
        raise AssertionError("Codex did not answer")

    try:
        ask(
            1,
            "initialize",
            {"clientInfo": {"name": "tether-test", "version": "0"}, "capabilities": {"experimentalApi": True}},
        )
        process.stdin.write(json.dumps({"method": "initialized"}) + "\n")
        process.stdin.flush()
        ask(2, "thread/resume", {"threadId": thread})
        turns: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            page = ask(
                3 + len(turns),
                "thread/turns/list",
                {"threadId": thread, "itemsView": "full", "sortDirection": "asc", "limit": 100, "cursor": cursor},
            )
            turns += page["data"]
            cursor = page.get("nextCursor")
            if not cursor:
                break
        shown: list[tuple[str, str]] = []
        for turn in turns:
            for item in turn["items"]:
                text = (
                    item["text"]
                    if item["type"] == "agentMessage"
                    else "".join(c.get("text", "") for c in item["content"])
                )
                shown.append((item["type"], text))
        return len(turns), shown
    finally:
        process.terminate()
        process.wait(timeout=10)
        process.stdin.close()
        process.stdout.close()


@pytest.mark.skipif(shutil.which("codex") is None, reason="needs a Codex on PATH; run on a machine that has one")
def test_a_real_codex_resumes_a_big_transferred_session_with_its_history(tmp_path: Path) -> None:
    """The check that was missing: the file was only ever tried with a model recalling the first message, which it
    does from the `response_item` records, and not with what Codex puts on the screen."""
    thread = "01a2903b-bfdb-7715-af32-52b30a9fbe7e"
    built = rebuild(claude_session(120), thread, cwd=str(tmp_path), version="0.179.0")
    folder = tmp_path / "sessions" / "2026" / "12" / "19"
    folder.mkdir(parents=True)
    (folder / f"rollout-2026-12-19T21-36-04-{thread}.jsonl").write_bytes(built.content)
    turns, shown = _resume(tmp_path, thread)
    assert turns == 120  # one for each question
    # what the person reads is what was typed and what was answered, and nothing the tools did
    assert [t for k, t in shown if k == "userMessage"] == [f"question {n}" for n in range(120)]
    assert [t for k, t in shown if k == "agentMessage"] == [
        x for n in range(120) for x in (f"let me look {n}", f"answer {n}")
    ]
    assert not [t for _, t in shown if "Output:" in t or "I called" in t]
    # while the model still gets them: the rollout keeps every call and what it printed
    written = (folder / f"rollout-2026-12-19T21-36-04-{thread}.jsonl").read_text()
    assert written.count("Output:\\nfiles") == 120
    assert written.count('"role":"assistant"') >= 360


def test_a_new_session_id_is_a_version_7_uuid_whatever_the_random_bits() -> None:
    """The version digit was overwritten by random bits, so ids came out like `01a2904b-1f9b-f555-...`."""
    from uuid import UUID

    from tether.adapters.codex.importer import uuid7

    for _ in range(500):
        made = UUID(uuid7())
        assert (made.version, made.variant) == (7, "specified in RFC 4122")


def test_a_package_cannot_hide_a_message_from_the_screen_with_a_marker_of_its_own(tmp_path: Path) -> None:
    """The marker that keeps a tool call off the screen is made here; one inside a package is only data, and dropped."""
    source = Rollout(tmp_path).user("add goodbye()").reply("Done.")
    session = rollout.read_rollout(source.path, "k", None)
    for raw in session.passthrough + [m.native for m in session.messages if m.native]:
        if raw.data.get("type") == "response_item":
            raw.data["_hidden"] = True
    built = rebuild(session, "new-id", cwd="/w", version="0.179.0").content.decode()
    records = records_of(built)
    assert "_hidden" not in built
    said = [r["payload"]["message"] for r in records if r["type"] == "event_msg" and "message" in r["payload"]]
    assert said == ["add goodbye()", "Done."]


def test_a_closing_note_is_one_more_assistant_message_with_its_own_turn_events() -> None:
    note = "This conversation was transferred from Claude Code to Codex. The working folder changed."
    records = records_of(
        rebuild(claude_session(1), "new-id", cwd="/w", version="0.179.0", closing_note=note).content.decode()
    )
    last_said = [r for r in records if r["type"] == "response_item"][-1]["payload"]
    assert last_said["role"] == "assistant"
    assert last_said["content"][0]["text"] == note
    events = [r["payload"] for r in records if r["type"] == "event_msg"]
    assert [e["message"] for e in events if e["type"] == "agent_message"][-1] == note
    assert kinds(records)[-3:] == ["response_item", "agent_message", "task_complete"]  # said inside the open turn
    # the answer before it keeps its own message: the note is not joined to it
    assert [e["message"] for e in events if e["type"] == "agent_message"][-2] == "answer 0"
    without = records_of(rebuild(claude_session(1), "new-id", cwd="/w", version="0.179.0").content.decode())
    assert note not in json.dumps(without)


def test_a_session_added_from_a_codex_package_starts_now_and_keeps_the_times_of_its_messages(tmp_path: Path) -> None:
    source = Rollout(tmp_path).user("add goodbye()").reply("Done.")  # written on 13 December 2026
    session = rollout.read_rollout(source.path, "k", None)
    assert (session.updated_at.year, session.updated_at.day) == (2026, 13)

    built = rebuild(session, "new-id", cwd="/work/here", version="0.179.0")

    records = records_of(built.content.decode())
    assert abs(datetime.fromisoformat(records[0]["timestamp"]) - datetime.now(UTC)) < timedelta(seconds=30)
    assert any(r["timestamp"].startswith("2026-12-13") for r in records[1:]), "the messages are history"
    path = tmp_path / "rollout-2026-12-20T10-00-00-01a29000-0000-7000-8000-000000000001.jsonl"
    path.write_bytes(built.content)
    again = rollout.read_rollout(path, "k", None)
    assert abs(again.updated_at - datetime.now(UTC)) < timedelta(seconds=30)
