"""Reading a Claude transcript into UIR: the scrubbed fixture and hand-built transcripts for each rule."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tether.adapters.claude.adapter import Adapter
from tether.adapters.sdk.jsonl import read_jsonl
from tether.domain.identity import SessionRef
from tether.domain.uir import (
    ImageBlock,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRSession,
)
from tether.domain.uir_rules import active_path, problems

FIXTURE = "claude/2.1.339"
SID = "11111111-2222-3333-4444-555555555555"
PICTURE = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}}
USAGE = {"input_tokens": 3, "output_tokens": 5, "cache_read_input_tokens": 7, "cache_creation_input_tokens": 9}


def build(home: Path, records: list[dict[str, Any]]) -> UIRSession:
    path = home / ".claude" / "projects" / "-p" / f"{SID}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")
    adapter = Adapter(home=home, env={}, platform="linux")
    profile = adapter.detect()[0]
    return adapter.read_session(SessionRef(agent="claude", profile_id=profile.id, native_id=SID))


def user(uuid: str, parent: str | None, content: Any, **more: Any) -> dict[str, Any]:
    return {
        "type": "user",
        "uuid": uuid,
        "parentUuid": parent,
        "message": {"role": "user", "content": content},
        "timestamp": "2026-12-01T10:00:00Z",
        "entrypoint": "cli",
        **more,
    }


def assistant(uuid: str, parent: str | None, content: Any, message_id: str = "m", **message: Any) -> dict[str, Any]:
    return {
        "type": "assistant",
        "uuid": uuid,
        "parentUuid": parent,
        "message": {"role": "assistant", "id": message_id, "model": "claude-sonnet-5-5", "content": content, **message},
        "timestamp": "2026-12-01T10:01:00Z",
        "entrypoint": "cli",
    }


def test_every_fixture_session_reads_into_a_valid_tree_that_keeps_every_native_record(
    fixture_home: Callable[..., Path],
) -> None:
    home = fixture_home(FIXTURE)
    adapter = Adapter(home=home, env={}, platform="linux")
    profile = adapter.detect()[0]
    for meta in adapter.list_sessions(profile):
        session = adapter.read_session(meta.ref)
        assert problems(session) == []
        assert len(active_path(session)) == len(session.messages), "no message hangs off a dead branch"
        visible = [m for m in session.messages if m.role in {"user", "assistant"}]
        assert len(visible) == meta.message_count
        total = sum(1 for r in read_jsonl(meta.sources[0].path) if r.data is not None)
        kept = sum(1 for m in session.messages if m.native) + len(session.passthrough)
        assert kept == total, "every record is a message or in passthrough: nothing is dropped"
        assert session.source.agent == "claude"
        assert session.source.agent_version
        assert session.title == meta.title or meta.title


def test_the_viewer_gets_text_thinking_tool_calls_and_results(fixture_home: Callable[..., Path]) -> None:
    home = fixture_home(FIXTURE)
    adapter = Adapter(home=home, env={}, platform="linux")
    seen: set[str] = set()
    for meta in adapter.list_sessions(adapter.detect()[0]):
        for message in adapter.read_session(meta.ref).messages:
            seen.update(block.type for block in message.blocks)
    assert {"text", "thinking", "tool_call", "tool_result"} <= seen


def test_a_session_started_in_desktop_and_continued_in_the_cli_labels_each_message(
    fixture_home: Callable[..., Path],
) -> None:
    home = fixture_home(FIXTURE)
    adapter = Adapter(home=home, env={}, platform="linux")
    meta = next(m for m in adapter.list_sessions(adapter.detect()[0]) if len(m.surfaces) == 2)
    surfaces = [m.surface for m in adapter.read_session(meta.ref).messages if m.surface]
    assert surfaces[0] == "desktop"
    assert "cli" in surfaces


def test_blocks_map_to_uir(isolated_home: Path) -> None:
    session = build(
        isolated_home,
        [
            user(
                "u1",
                None,
                [
                    {"type": "text", "text": "look"},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}},
                ],
            ),
            assistant(
                "a1",
                "u1",
                [
                    {"type": "thinking", "thinking": "hm", "signature": "sig"},
                    {"type": "text", "text": "ok"},
                    {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}},
                    {"type": "something_new", "x": 1},
                ],
                usage={
                    "input_tokens": 3,
                    "output_tokens": 5,
                    "cache_read_input_tokens": 7,
                    "cache_creation_input_tokens": 9,
                },
            ),
            user("u2", "a1", [{"type": "tool_result", "tool_use_id": "t1", "content": "a.txt", "is_error": True}]),
        ],
    )
    first, reply, result = session.messages
    assert first.blocks == [TextBlock(text="look"), ImageBlock(media_type="image/png", data_b64="AAAA")]
    assert reply.blocks == [
        ThinkingBlock(text="hm", signed=True),
        TextBlock(text="ok"),
        ToolCallBlock(call_id="t1", name="Bash", input={"command": "ls"}),
    ]
    assert reply.usage is not None
    assert (reply.usage.input_tokens, reply.usage.output_tokens) == (3, 5)
    assert (reply.usage.cache_read_tokens, reply.usage.cache_write_tokens) == (7, 9)
    assert result.role == "tool"
    assert result.blocks == [ToolResultBlock(call_id="t1", output="a.txt", is_error=True)]
    assert reply.native is not None
    assert reply.native.data["message"]["content"][3] == {"type": "something_new", "x": 1}, (
        "unknown blocks stay in native"
    )
    assert problems(session) == []


def test_a_reply_written_as_several_records_is_one_message(isolated_home: Path) -> None:
    session = build(
        isolated_home,
        [
            user("u1", None, "go"),
            assistant("a1", "u1", [{"type": "thinking", "thinking": "plan", "signature": "s"}], message_id="msg_1"),
            assistant("a2", "a1", [{"type": "text", "text": "doing it"}], message_id="msg_1"),
            assistant("a3", "a2", [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}], message_id="msg_1"),
            user("u2", "a3", [{"type": "tool_result", "tool_use_id": "t1", "content": "done"}]),
        ],
    )
    assert [m.role for m in session.messages] == ["user", "assistant", "tool"]
    assert [b.type for b in session.messages[1].blocks] == ["thinking", "text", "tool_call"]
    assert session.messages[2].parent_id == "a1", "a result whose parent was a merged record points at the message"
    assert len(session.passthrough) == 2, "the merged records stay available"
    assert active_path(session)[-1].id == "u2"


def test_the_tree_is_followed_through_records_that_are_not_messages(isolated_home: Path) -> None:
    attach = {"type": "attachment", "uuid": "x1", "parentUuid": "u1", "attachment": {"type": "hook_success"}}
    system = {"type": "system", "uuid": "x2", "parentUuid": "x1", "subtype": "turn_duration"}
    session = build(isolated_home, [user("u1", None, "hi"), attach, system, user("u2", "x2", "again")])
    assert [(m.id, m.parent_id) for m in session.messages] == [("u1", None), ("u2", "u1")]
    assert [r.data["type"] for r in session.passthrough] == ["attachment", "system"]


def test_parallel_tool_calls_are_one_turn_not_two_branches(isolated_home: Path) -> None:
    session = build(
        isolated_home,
        [
            user("u1", None, "run both"),
            assistant("a1", "u1", [{"type": "tool_use", "id": "t1", "name": "A", "input": {}}], message_id="m1"),
            assistant("a2", "a1", [{"type": "tool_use", "id": "t2", "name": "B", "input": {}}], message_id="m1"),
            user("r1", "a1", [{"type": "tool_result", "tool_use_id": "t1", "content": "one"}]),
            user("r2", "a2", [{"type": "tool_result", "tool_use_id": "t2", "content": "two"}]),
            assistant("a3", "r2", [{"type": "text", "text": "both done"}], message_id="m2"),
        ],
    )
    assert problems(session) == []
    assert [m.id for m in active_path(session)] == ["u1", "a1", "r1", "r2", "a3"]


def test_a_real_rewind_stays_a_fork(isolated_home: Path) -> None:
    session = build(
        isolated_home,
        [
            user("u1", None, "first"),
            assistant("a1", "u1", [{"type": "text", "text": "old answer"}], message_id="m1"),
            {
                **assistant("a2", "u1", [{"type": "text", "text": "new answer"}], message_id="m2"),
                "timestamp": "2026-12-01T11:00:00Z",
            },
        ],
    )
    path = [m.id for m in active_path(session)]
    assert path == ["u1", "a2"], "the newest branch is the active one"
    assert {m.id for m in session.messages} == {"u1", "a1", "a2"}, "the other branch is kept"


def boundary(uuid: str, logical_parent: str) -> dict[str, Any]:
    """What Claude Code writes when it compacts: no `parentUuid`, and a `logicalParentUuid` to what came before."""
    return {
        "type": "system",
        "subtype": "compact_boundary",
        "uuid": uuid,
        "parentUuid": None,
        "logicalParentUuid": logical_parent,
        "timestamp": "2026-12-01T10:02:00Z",
    }


def summary(uuid: str, parent: str) -> dict[str, Any]:
    text = "This session is being continued."
    return user(uuid, parent, text, isCompactSummary=True, timestamp="2026-12-01T10:03:00Z")


def test_a_compaction_does_not_cut_off_the_messages_before_it(isolated_home: Path) -> None:
    session = build(
        isolated_home,
        [
            user("u1", None, "first"),
            assistant("a1", "u1", [{"type": "text", "text": "answer"}], message_id="m1"),
            boundary("b1", "a1"),
            summary("s1", "b1"),
            user("u2", "s1", "second", timestamp="2026-12-01T10:04:00Z"),
        ],
    )
    assert [m.id for m in active_path(session)] == ["u1", "a1", "s1", "u2"]
    assert problems(session) == []


def test_the_summary_of_a_compaction_is_not_a_person_typing(isolated_home: Path) -> None:
    session = build(isolated_home, [user("u1", None, "first"), boundary("b1", "u1"), summary("s1", "b1")])
    assert [m.role for m in session.messages] == ["user", "system"]


def test_a_compaction_pointing_at_a_record_that_is_gone_continues_from_the_message_before_it(
    isolated_home: Path,
) -> None:
    session = build(
        isolated_home,
        [
            user("u1", None, "first"),
            assistant("a1", "u1", [{"type": "text", "text": "answer"}], message_id="m1"),
            boundary("b1", "gone"),
            summary("s1", "b1"),
        ],
    )
    assert [m.id for m in active_path(session)] == ["u1", "a1", "s1"]


def test_a_transcript_that_starts_with_a_compaction_does_not_loop_back_on_itself(isolated_home: Path) -> None:
    """A continued session can open with the boundary and name, as its logical parent, a message written after it."""
    session = build(
        isolated_home,
        [
            boundary("b1", "a1"),
            summary("s1", "b1"),
            assistant("a1", "s1", [{"type": "text", "text": "kept"}], message_id="m1"),
            user("u2", "a1", "next", timestamp="2026-12-01T10:04:00Z"),
        ],
    )
    assert [m.id for m in active_path(session)] == ["s1", "a1", "u2"]
    assert session.messages[0].parent_id is None


def test_system_injected_user_text_is_not_a_person_typing(isolated_home: Path) -> None:
    session = build(isolated_home, [user("u1", None, "<caveat>", isMeta=True), user("u2", "u1", "real prompt")])
    assert [m.role for m in session.messages] == ["system", "user"]


def test_a_half_written_last_record_is_ignored_and_the_title_comes_from_the_transcript(isolated_home: Path) -> None:
    path = isolated_home / ".claude" / "projects" / "-p" / f"{SID}.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(user("u1", None, "hi"))
        + "\n"
        + json.dumps({"type": "custom-title", "customTitle": "My title"})
        + "\n"
        + '{"type": "assi'
    )
    adapter = Adapter(home=isolated_home, env={}, platform="linux")
    session = adapter.read_session(SessionRef(agent="claude", profile_id=adapter.detect()[0].id, native_id=SID))
    assert session.title == "My title"
    assert len(session.messages) == 1


def test_resume_command_adds_the_config_folder_only_for_non_default_profiles(isolated_home: Path) -> None:
    for folder in (".claude", ".claude-work"):
        transcript = isolated_home / folder / "projects" / "-p" / f"{SID}.jsonl"
        transcript.parent.mkdir(parents=True)
        transcript.write_text(json.dumps(user("u1", None, "hi")) + "\n")
    adapter = Adapter(home=isolated_home, env={}, platform="linux")
    default, work = adapter.detect()
    ref = SessionRef(agent="claude", profile_id=default.id, native_id=SID)
    assert adapter.resume_command(ref) == f"claude --resume {SID}"
    assert adapter.resume_command(ref.model_copy(update={"profile_id": work.id})) == (
        f"CLAUDE_CONFIG_DIR={isolated_home}/.claude-work claude --resume {SID}"
    )
