from pathlib import Path

from tests.adapters.codex.rollouts import SESSION, Rollout
from tether.adapters.codex.rollout import read_rollout, scan_rollout
from tether.domain.uir import ImageBlock, TextBlock, ThinkingBlock, ToolCallBlock, ToolResultBlock, UIRSession
from tether.domain.uir_rules import active_path, broken_links, problems


def read(rollout: Rollout) -> UIRSession:
    return read_rollout(rollout.path, "key", None)


def texts(session: UIRSession) -> list[str]:
    return [b.text for m in active_path(session) for b in m.blocks if isinstance(b, TextBlock)]


def test_a_turn_with_tools_reads_as_alternating_messages(tmp_path: Path) -> None:
    rollout = Rollout(tmp_path).add("turn_context", {"model": "gpt-5.5-codex"}).user("add goodbye()")
    rollout.item("reasoning", summary=[{"type": "summary_text", "text": "plan"}], encrypted_content="x")
    rollout.reply("Editing.").call("c1", cmd="cat hello.py").call("c2", cmd="ls").output("c1", "print()")
    rollout.output("c2", [{"type": "input_text", "text": "hello.py"}]).reply("Done.")

    session = read(rollout)

    assert [m.role for m in session.messages] == ["user", "assistant", "tool", "assistant"]
    assistant = session.messages[1]
    assert [type(b) for b in assistant.blocks] == [ThinkingBlock, TextBlock, ToolCallBlock, ToolCallBlock]
    assert assistant.model == "gpt-5.5-codex"
    assert assistant.blocks[0] == ThinkingBlock(text="plan", signed=True)
    assert assistant.blocks[2] == ToolCallBlock(call_id="c1", name="exec_command", input={"cmd": "cat hello.py"})
    assert session.messages[2].blocks[0] == ToolResultBlock(call_id="c1", output="print()")
    assert session.messages[2].blocks[1] == ToolResultBlock(call_id="c2", output=[TextBlock(text="hello.py")])
    assert problems(session) == []


def test_free_text_and_shell_calls(tmp_path: Path) -> None:
    rollout = Rollout(tmp_path).user("go")
    rollout.item("custom_tool_call", call_id="c1", name="apply_patch", input="*** Begin Patch")
    rollout.item("local_shell_call", call_id="c2", action={"type": "exec", "command": ["ls"]})
    rollout.item("custom_tool_call_output", call_id="c1", output={"content": "no", "success": False})
    rollout.output("c2")

    calls, results = read(rollout).messages[1:]

    assert calls.blocks == [
        ToolCallBlock(call_id="c1", name="apply_patch", input={"input": "*** Begin Patch"}),
        ToolCallBlock(call_id="c2", name="shell", input={"type": "exec", "command": ["ls"]}),
    ]
    assert results.blocks[0] == ToolResultBlock(call_id="c1", output="no", is_error=True)


def test_injected_instructions_are_kept_aside_and_typed_text_is_not(tmp_path: Path) -> None:
    rollout = Rollout(tmp_path)
    rollout.injected("developer", "<permissions instructions>sandbox</permissions instructions>")
    rollout.injected("user", "<environment_context><cwd>/work</cwd></environment_context>")
    rollout.injected("user", "# AGENTS.md instructions for /work\n\nbe brief")
    rollout.user("<environment_context> is this tag yours?", metadata={"user_input_order": 0})
    rollout.user("<html> is not one of Codex's tags")

    session = read(rollout)

    assert texts(session) == ["<environment_context> is this tag yours?", "<html> is not one of Codex's tags"]
    assert len([r for r in session.passthrough if r.data["type"] == "response_item"]) == 3


def test_a_compaction_is_shown_and_the_earlier_messages_stay(tmp_path: Path) -> None:
    rollout = Rollout(tmp_path).user("one").reply("two").add("compacted", {"message": "summary"}).user("three")

    session = read(rollout)

    assert texts(session) == ["one", "two", "summary", "three"]
    assert session.messages[2].role == "system"


def test_a_rollback_leaves_the_dropped_turns_as_a_branch(tmp_path: Path) -> None:
    rollout = Rollout(tmp_path).user("one").reply("two").user("wrong").reply("off")
    rollout.event("thread_rolled_back", num_turns=1).user("three").reply("four")

    session = read(rollout)

    assert texts(session) == ["one", "two", "three", "four"]
    assert len(session.messages) == 6


def test_unknown_records_and_a_half_written_line_are_tolerated(tmp_path: Path) -> None:
    rollout = Rollout(tmp_path).add("brand_new", {"a": 1}).item("web_search_call", status="completed").user("hi")
    rollout.item("reasoning", summary=[], encrypted_content="only encrypted")
    with rollout.path.open("a", encoding="utf-8") as handle:
        handle.write('{"ordinal": 9, "type": "respo')

    session = read(rollout)

    assert texts(session) == ["hi"]
    assert {r.data["type"] for r in session.passthrough} >= {"session_meta", "brand_new", "response_item"}
    assert len(session.passthrough) + len(session.messages) == 5


def test_images_and_message_ids(tmp_path: Path) -> None:
    rollout = Rollout(tmp_path)
    rollout.item(
        "message",
        id="msg_1",
        role="user",
        content=[{"type": "input_image", "image_url": "data:image/png;base64,iVBORw0KGgo="}],
    )
    rollout.reply("seen", id="msg_1")

    first, second = read(rollout).messages

    assert first.id == "msg_1"
    assert first.blocks == [ImageBlock(media_type="image/png", data_b64="iVBORw0KGgo=")]
    assert second.id == "line-3"
    assert second.parent_id == "msg_1"


def test_an_id_that_was_hidden_when_the_session_was_shared_is_not_an_id(tmp_path: Path) -> None:
    """A session added to Codex from a package that an older version damaged has every record, so it can be shared."""
    hidden = "[hidden by sharer]"
    rollout = Rollout(tmp_path).user("go")
    rollout.item("custom_tool_call", id=hidden, call_id="c1", name="exec", input="x")
    rollout.item("custom_tool_call_output", id=hidden, call_id="c1", output="ok")
    rollout.reply("done", id="msg_1")

    session = read(rollout)

    assert [m.id for m in active_path(session)] == ["line-2", "line-3", "line-4", "msg_1"]
    assert broken_links(session) == []


def test_usage_goes_to_the_reply_it_counts(tmp_path: Path) -> None:
    usage = {"input_tokens": 100, "cached_input_tokens": 60, "output_tokens": 7, "cache_write_input_tokens": 0}
    rollout = Rollout(tmp_path).user("hi").reply("yo").event("token_count", info={"last_token_usage": usage})

    reply = read(rollout).messages[1]

    assert reply.usage
    assert (reply.usage.input_tokens, reply.usage.cache_read_tokens, reply.usage.output_tokens) == (40, 60, 7)


def test_the_session_says_where_it_came_from(tmp_path: Path) -> None:
    session = read(Rollout(tmp_path, originator="Codex Desktop").user("hi"))

    assert session.source.agent == "codex"
    assert session.source.native_id == SESSION
    assert session.source.agent_version == "0.177.4"
    assert session.cwd == "/work/app"
    assert session.account
    assert session.account.account_uuid == "acc-1"
    assert session.messages[0].surface == "desktop"


def test_the_listing_counts_the_same_messages_as_the_reader(tmp_path: Path) -> None:
    rollout = Rollout(tmp_path).injected("developer", "<tools>x</tools>").user("first prompt").reply("a")
    rollout.call("c1").output("c1").reply("b").add("turn_context", {"model": "m1"})

    scan = scan_rollout(rollout.path)

    assert scan.messages == len(read(rollout).messages) == 4
    assert scan.first_prompt == "first prompt"
    assert scan.models == ["m1"]


def test_a_desktop_shell_call_as_codex_0_178_writes_it(tmp_path: Path) -> None:
    """Task 10.1.2: the shell is a `custom_tool_call` named `exec` with a JavaScript `input`, and its output is a list
    of `input_text` parts (docs/formats/codex.md, 19 December 2026)."""
    script = 'const r = await tools.exec_command({cmd:"python3 hello.py",workdir:"/work/app"});\ntext(r.output);\n'
    rollout = Rollout(tmp_path, originator="Codex Desktop", source="vscode", cli_version="0.178.0-alpha.5").user(
        "run it"
    )
    rollout.item(
        "custom_tool_call", call_id="call_1", name="exec", input=script, status="completed", encrypted_content="gAAA"
    )
    rollout.item(
        "custom_tool_call_output",
        call_id="call_1",
        output=[
            {"type": "input_text", "text": "Script completed\nWall time 0.4 seconds\nOutput:\n"},
            {"type": "input_text", "text": "bye\n"},
        ],
    )

    session = read(rollout)

    assert [m.role for m in session.messages] == ["user", "assistant", "tool"]
    assert session.messages[1].blocks == [ToolCallBlock(call_id="call_1", name="exec", input={"input": script})]
    (result,) = session.messages[2].blocks
    assert isinstance(result, ToolResultBlock)
    assert result.call_id == "call_1"
    assert [b.text for b in result.output if isinstance(b, TextBlock)] == [
        "Script completed\nWall time 0.4 seconds\nOutput:\n",
        "bye\n",
    ]
    assert problems(session) == []


def test_a_session_read_from_a_rollout_can_be_written_back_as_a_new_one(tmp_path: Path) -> None:
    """The importer takes the records the reader made: a package from Codex was found empty because the two named the
    record format differently (found importing a real Codex session)."""
    from tether.adapters.codex.importer import rebuild

    rollout = Rollout(tmp_path).user("add goodbye()").reply("Done.")
    built = rebuild(read(rollout), "new-id", cwd="/work/here", version="0.179.0")
    text = built.content.decode()
    assert "add goodbye()" in text
    assert "Done." in text
    assert '"cwd":"/work/here"' in text
