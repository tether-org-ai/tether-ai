"""Forking a Claude transcript: what is removed, what stays linked, and that the original is only read."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from tether.adapters.claude.fork import fork_transcript
from tether.adapters.claude.reader import read_transcript
from tether.adapters.sdk.forking import PLACEHOLDER, UnknownSelection
from tether.domain.uir_rules import active_path, validate

SESSION = "11111111-1111-4111-8111-111111111111"
NEW = "22222222-2222-4222-8222-222222222222"


def record(kind: str, uuid: str, parent: str | None, content: Any, **extra: Any) -> dict[str, Any]:
    message: dict[str, Any] = {"role": kind, "content": content}
    message.update(extra.pop("message", {}))
    return {
        "type": kind,
        "uuid": uuid,
        "parentUuid": parent,
        "sessionId": SESSION,
        "timestamp": "2026-12-01T10:00:00.000Z",
        "cwd": "/work",
        "message": message,
        **extra,
    }


def write(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in records))


@pytest.fixture
def transcript(tmp_path: Path) -> Path:
    """ask -> reply with a call -> its result -> final answer -> a second question -> its answer."""
    path = tmp_path / f"{SESSION}.jsonl"
    big = "x" * 4000
    write(
        path,
        [
            record("user", "u1", None, "list the files"),
            record(
                "assistant",
                "a1",
                "u1",
                [
                    {"type": "text", "text": "Looking."},
                    {"type": "tool_use", "id": "call1", "name": "Bash", "input": {}},
                ],
                message={"id": "msg1"},
            ),
            record(
                "user",
                "r1",
                "a1",
                [{"type": "tool_result", "tool_use_id": "call1", "content": big}],
                toolUseResult={"stdout": big},
            ),
            {"type": "attachment", "uuid": "t1", "parentUuid": "r1", "sessionId": SESSION},
            record("assistant", "a2", "t1", [{"type": "text", "text": "Here they are."}], message={"id": "msg2"}),
            record("user", "u2", "a2", "thanks"),
            record("assistant", "a3", "u2", [{"type": "text", "text": "Welcome."}], message={"id": "msg3"}),
            {"type": "custom-title", "customTitle": "Files", "sessionId": SESSION},
        ],
    )
    return path


def rows(forked: bytes) -> list[dict[str, Any]]:
    return [json.loads(line) for line in forked.splitlines()]


def test_a_plain_fork_copies_every_record_under_the_new_session_id(transcript: Path) -> None:
    forked = fork_transcript(transcript, NEW, set(), set(), "Files (fork)")

    copied = rows(forked.content)
    assert [r.get("uuid") for r in copied][:-1] == ["u1", "a1", "r1", "t1", "a2", "u2", "a3", None]
    assert {r["sessionId"] for r in copied} == {NEW}
    assert copied[-1] == {"type": "custom-title", "customTitle": "Files (fork)", "sessionId": NEW}
    assert (forked.removed_messages, forked.trimmed_outputs) == (0, 0)
    assert forked.tokens_before == forked.tokens_after > 1000


def test_the_original_is_left_exactly_as_it_was(transcript: Path) -> None:
    before = hashlib.sha256(transcript.read_bytes()).hexdigest()

    fork_transcript(transcript, NEW, {"a2"}, {"call1"}, None)

    assert hashlib.sha256(transcript.read_bytes()).hexdigest() == before


def test_removing_a_message_relinks_its_children_to_its_parent(transcript: Path) -> None:
    forked = fork_transcript(transcript, NEW, {"a2"}, set(), None)

    by_uuid = {r.get("uuid"): r for r in rows(forked.content)}
    assert "a2" not in by_uuid
    assert by_uuid["u2"]["parentUuid"] == "t1"  # a2 was u2's parent; the attachment before it is kept
    assert forked.removed_messages == 1


def test_removing_a_call_takes_its_result_and_a_result_takes_its_call(transcript: Path) -> None:
    by_call = fork_transcript(transcript, NEW, {"a1"}, set(), None)
    by_result = fork_transcript(transcript, NEW, {"r1"}, set(), None)

    for forked in (by_call, by_result):
        kept = [r.get("uuid") for r in rows(forked.content)]
        assert "a1" not in kept
        assert "r1" not in kept
        assert forked.removed_messages == 2
    assert {r["uuid"]: r.get("parentUuid") for r in rows(by_call.content) if "uuid" in r}["t1"] == "u1"


def test_trimming_an_output_keeps_the_pair_and_shrinks_the_session(transcript: Path) -> None:
    forked = fork_transcript(transcript, NEW, set(), {"call1"}, None)

    result = next(r for r in rows(forked.content) if r.get("uuid") == "r1")
    assert result["message"]["content"][0]["content"] == PLACEHOLDER
    assert result["message"]["content"][0]["tool_use_id"] == "call1"
    assert "toolUseResult" not in result
    assert forked.trimmed_outputs == 1
    assert forked.tokens_before - forked.tokens_after > 900


def test_the_fork_reads_back_with_every_call_paired(transcript: Path, tmp_path: Path) -> None:
    forked = fork_transcript(transcript, NEW, {"u2"}, {"call1"}, "Files (fork)")
    path = tmp_path / f"{NEW}.jsonl"
    path.write_bytes(forked.content)

    session = read_transcript(path, "key", NEW, None)

    validate(session)
    assert session.title == "Files (fork)"
    assert [m.id for m in active_path(session)] == ["u1", "a1", "r1", "a2", "a3"]


def test_ids_that_name_nothing_are_refused(transcript: Path) -> None:
    with pytest.raises(UnknownSelection) as caught:
        fork_transcript(transcript, NEW, {"nope"}, {"call9"}, None)

    assert caught.value.ids == ["call9", "nope"]


def test_a_reply_written_as_several_records_is_one_message(tmp_path: Path) -> None:
    path = tmp_path / f"{SESSION}.jsonl"
    write(
        path,
        [
            record("user", "u1", None, "go"),
            record(
                "assistant", "a1", "u1", [{"type": "thinking", "thinking": "hm", "signature": "s"}], message={"id": "m"}
            ),
            record("assistant", "a2", "a1", [{"type": "text", "text": "done"}], message={"id": "m"}),
        ],
    )

    forked = fork_transcript(path, NEW, {"a1"}, set(), None)

    assert [r["uuid"] for r in rows(forked.content)] == ["u1"]
    assert forked.removed_messages == 1


def test_edit_replaces_one_text_block_and_keeps_every_other_byte(transcript: Path) -> None:
    from tether.adapters.claude.fork import edit_text

    original = transcript.read_bytes().splitlines(keepends=True)

    content, role = edit_text(transcript, "u1", "list the folders", 0)

    changed = content.splitlines(keepends=True)
    assert role == "user"
    assert changed[1:] == original[1:]
    assert json.loads(changed[0])["message"]["content"] == "list the folders"
    assert json.loads(changed[0])["uuid"] == "u1"


def test_edit_reaches_the_text_of_a_reply_and_says_it_is_the_assistant(transcript: Path) -> None:
    from tether.adapters.claude.fork import edit_text

    content, role = edit_text(transcript, "a1", "Checking.", 0)

    assert role == "assistant"
    assert json.loads(content.splitlines()[1])["message"]["content"][0]["text"] == "Checking."


def test_edit_refuses_a_message_that_is_not_there_and_a_block_that_is_not_there(transcript: Path) -> None:
    from tether.adapters.claude.fork import edit_text

    with pytest.raises(UnknownSelection):
        edit_text(transcript, "nope", "x", 0)
    with pytest.raises(ValueError, match="1 text blocks"):
        edit_text(transcript, "u1", "x", 1)


def test_an_edit_that_changes_nothing_writes_the_same_bytes(transcript: Path) -> None:
    from tether.adapters.claude.fork import edit_text

    content, _ = edit_text(transcript, "u1", "list the files", 0)

    assert content == transcript.read_bytes()


SECRET = "the launch code is PELICAN-7 for tonight"


def _with_copies(path: Path) -> None:
    """A transcript as Claude Code 2.1.355 writes it: the words of a prompt are in five more records."""
    write(
        path,
        [
            {"type": "queue-operation", "operation": "enqueue", "content": SECRET, "sessionId": SESSION},
            record("user", "u1", None, SECRET),
            {
                "type": "attachment",
                "uuid": "t1",
                "parentUuid": "u1",
                "sessionId": SESSION,
                "cwd": "/work",
                "attachment": {"type": "context", "note": f"Asked: {SECRET}."},
            },
            {"type": "api-request-blob", "hash": "h", "message": {"content": [{"type": "text", "text": SECRET}]}},
            {"type": "last-prompt", "lastPrompt": SECRET[:20], "sessionId": SESSION},
            record("assistant", "a1", "t1", [{"type": "text", "text": "OK"}], message={"id": "m1"}),
            record("user", "u2", "a1", "and now list /work"),
            {"type": "last-prompt", "lastPrompt": "and now list /work", "sessionId": SESSION},
        ],
    )


def test_removed_words_are_nowhere_in_the_fork(tmp_path: Path) -> None:
    path = tmp_path / f"{SESSION}.jsonl"
    _with_copies(path)

    forked = fork_transcript(path, NEW, {"u1", "a1"}, set(), None)

    assert b"PELICAN" not in forked.content
    assert b"the launch code" not in forked.content
    kept = {r["uuid"]: r for r in rows(forked.content) if "uuid" in r}
    assert kept["t1"]["attachment"]["note"] == "Asked: [Removed with Tether.ai]."
    assert kept["t1"]["cwd"] == "/work"
    assert kept["u2"]["message"]["content"] == "and now list /work"


def test_a_fork_that_removes_nothing_keeps_the_copies(tmp_path: Path) -> None:
    path = tmp_path / f"{SESSION}.jsonl"
    _with_copies(path)

    assert fork_transcript(path, NEW, set(), set(), None).content.count(b"PELICAN") == 4


def test_a_trimmed_output_is_erased_from_the_other_records(tmp_path: Path) -> None:
    path = tmp_path / f"{SESSION}.jsonl"
    call = {"type": "tool_use", "id": "toolu_0123456789abcdef", "name": "Bash", "input": {"command": "cat notes"}}
    result = {"type": "tool_result", "tool_use_id": "toolu_0123456789abcdef", "content": SECRET}
    write(
        path,
        [
            record("user", "u1", None, "go"),
            record("assistant", "a1", "u1", [call], message={"id": "m"}),
            record("user", "r1", "a1", [result]),
            {"type": "system", "uuid": "s1", "parentUuid": "r1", "toolUseID": call["id"], "content": f"saw {SECRET}"},
        ],
    )

    forked = fork_transcript(path, NEW, set(), {"toolu_0123456789abcdef"}, None)

    assert b"PELICAN" not in forked.content
    assert rows(forked.content)[-1]["toolUseID"] == "toolu_0123456789abcdef"


def test_an_earlier_title_made_from_a_removed_prompt_is_not_kept(tmp_path: Path) -> None:
    from tether.adapters.sdk.forking import repeats

    path = tmp_path / f"{SESSION}.jsonl"
    prompt = SECRET + " and " + "more words " * 20
    old = prompt[:60] + "… (fork)"
    write(
        path,
        [
            record("user", "u1", None, prompt),
            record("user", "u2", "u1", "go on"),
            {"type": "custom-title", "customTitle": old, "sessionId": SESSION},
        ],
    )

    forked = fork_transcript(path, NEW, {"u1"}, set(), "Clean")

    assert b"PELICAN" not in forked.content
    assert [r["customTitle"] for r in rows(forked.content) if r["type"] == "custom-title"] == ["Clean"]
    assert repeats(old, forked.words)
    assert repeats(f"{prompt[:60]}… (fork) (fork)", forked.words)
    assert not repeats("Fix the login bug (fork)", forked.words)
