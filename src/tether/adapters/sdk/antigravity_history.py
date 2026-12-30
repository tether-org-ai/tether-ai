"""Edit and fork of an Antigravity conversation. It is kept twice: as steps in its database, which the program and the
model read, and as a transcript, which Tether.ai reads and the program only adds to. Every change is made in both.

What the program keeps about each call of the model (`gen_metadata`, `executor_metadata`) is left out of a fork: it goes
on without, and it may repeat what was removed. So may the model's locked thoughts, which nobody else can read: they go
from a reply that is edited, and from a fork that leaves something out.
"""

import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tether.adapters.sdk import antigravity_steps as steps
from tether.adapters.sdk import antigravity_transcript as transcript
from tether.adapters.sdk import protobuf
from tether.adapters.sdk.antigravity_steps import REPLY, RESULT, USER, Row
from tether.adapters.sdk.antigravity_transcript import Conversation
from tether.adapters.sdk.forking import (
    PLACEHOLDER,
    ImportRefused,
    UnknownSelection,
    erase,
    estimate_tokens,
    longest_first,
    words_of,
)
from tether.adapters.sdk.jsonl import read_jsonl
from tether.domain.paths import PathRewrite

Record = dict[str, Any]
_SAID = ("content", "thinking", "error", "tool_calls")
"""What a line of the transcript holds of the conversation."""


def as_line(record: Mapping[str, Any]) -> bytes:
    return json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"


def records(path: Path) -> list[Record]:
    """The lines of a transcript. One that is still being written is left out."""
    return [line.data for line in read_jsonl(path) if line.data is not None]


def _untruncated(record: Record) -> Record:
    """A line whose text was replaced: what was cut from the old one no longer matters."""
    return {k: v for k, v in record.items() if k != "truncated_fields"}


# --- edit ---------------------------------------------------------------------------------------


def _new_prompt(record: Record, text: str) -> Record:
    """The person's words in a line, with the program's notes around them kept."""
    content = str(record.get("content") or "")
    start, end = content.find(transcript.OPEN), content.rfind(transcript.CLOSE)
    noted = 0 <= start < end
    new = f"{content[: start + len(transcript.OPEN)]}\n{text}\n{content[end:]}" if noted else text
    return _untruncated({**record, "content": new})


def _edited_step(row: Row, text: str) -> Row:
    said = steps.body(row)
    if row["step_type"] == REPLY:
        # what the person sees and what the model said: the program keeps both
        said = protobuf.replaced(protobuf.replaced(said, 1, text.encode()), 8, text.encode())
        return steps.without_thoughts(steps.with_body(row, said))
    out: list[protobuf.Field] = []
    put = False
    for number, value in protobuf.replaced(said, 2, text.encode()):
        if number == 3 and isinstance(value, bytes) and protobuf.first(protobuf.fields(value), 1) is not None:
            if put:  # the prompt in pieces: the first one holds all of it now
                continue
            value, put = protobuf.encode(protobuf.replaced(protobuf.fields(value), 1, text.encode())), True
        out.append((number, value))
    return steps.with_body(row, out)


@dataclass(frozen=True)
class Edited:
    role: str
    index: int
    row: Row
    line: Callable[[Record], Record]
    """The change to make in each line that holds the message."""


def edit(rows: list[Row], conversation: Conversation, message: str, text: str, block: int) -> Edited:
    """One text of one message replaced."""
    found = next((m for m in conversation.messages if m.id == message), None)
    if found is None:
        raise UnknownSelection([message])
    index = conversation.steps[message][0]
    row = next((r for r in rows if r["idx"] == index), None)
    kind = {"user": USER, "assistant": REPLY}.get(found.role)
    if row is None or kind is None or row["step_type"] != kind:
        raise ValueError("Only what you typed or what the assistant said can be changed.")
    texts = sum(b.type == "text" for b in found.blocks)
    if block >= texts:
        raise ValueError(f"the message has {texts} text blocks, not {block + 1}")

    def line(record: Record) -> Record:
        return _new_prompt(record, text) if kind == USER else _untruncated({**record, "content": text})

    return Edited(found.role, index, _edited_step(row, text), line)


def edited_file(path: Path, index: int, change: Callable[[Record], Record]) -> bytes | None:
    """A transcript with this step changed and every other byte kept, or None when it has no such step."""
    out: list[bytes] = []
    hit = False
    for line in read_jsonl(path):
        if line.data is not None and line.data.get("step_index") == index:
            out.append(as_line(change(line.data)))
            hit = True
        else:
            out.append(line.raw)
    return b"".join(out) if hit else None


# --- fork ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Forked:
    rows: list[Row]
    transcripts: dict[str, bytes]
    """By file name, for each one the original has."""
    words: list[str]
    tokens_before: int
    tokens_after: int


def _size(lines: Iterable[Record]) -> int:
    return sum(len(v if isinstance(v, str) else json.dumps(v)) for r in lines for k in _SAID if (v := r.get(k)))


def _changed_text(row: Row, change: Callable[[str], str]) -> Row:
    return {
        **row,
        **{
            name: protobuf.map_text(value, change)
            for name in ("metadata", "step_payload", "error_details", "task_details", "render_info")
            if isinstance(value := row[name], bytes)
        },
    }


def _words(line: Record) -> set[str]:
    content = line.get("content")
    typed = transcript.typed(content) if isinstance(content, str) else ""
    return words_of([typed, *(line.get(key) for key in _SAID)])


def fork(
    rows: list[Row],
    transcripts: Mapping[str, list[Record]],
    conversation: Conversation,
    remove: set[str],
    trim: set[str],
    rewrite: PathRewrite | None = None,
) -> Forked:
    """The steps and transcript lines of a second conversation: the same, minus what was removed. The steps are not
    yet placed in it."""
    if unknown := sorted((remove - conversation.steps.keys()) | (trim - conversation.results.keys())):
        raise UnknownSelection(unknown)
    if remove and any(r["step_type"] == steps.SUMMARY for r in rows):
        raise ImportRefused(
            "Antigravity has made a summary of the start of this conversation, and it repeats what was said there. "
            "Messages can't be removed from it. Shorten tool outputs instead, or fork all of it."
        )
    gone = {index for message in remove for index in conversation.steps[message]}
    cut = {conversation.results[call] for call in trim} - gone
    number = {old: new for new, old in enumerate(r["idx"] for r in rows if r["idx"] not in gone)}
    full = next(iter(transcripts.values()), [])
    removed = longest_first({w for r in full if r.get("step_index") in gone for w in _words(r)})
    trimmed = {w for r in full if r.get("step_index") in cut for w in words_of(r.get("content"))}

    def text(value: str) -> str:
        return value if rewrite is None else str(rewrite(value))

    def without(value: str) -> str:
        return str(erase(value, removed, "text"))

    kept: list[Row] = []
    for row in rows:
        if row["idx"] in gone:
            continue
        if row["idx"] in cut:
            row = steps.shortened(row, PLACEHOLDER)
        elif removed and row["step_type"] not in (USER, REPLY, RESULT):  # a note may repeat what was removed
            row = _changed_text(row, without)
        if remove or trim:
            row = steps.without_thoughts(row)
        kept.append(row if rewrite is None else _changed_text(row, text))

    lines: dict[str, list[Record]] = {}
    for name, found in transcripts.items():
        lines[name] = []
        for record in found:
            index = record.get("step_index")
            if index not in number:
                continue
            if index in cut:
                record = _untruncated({**record, "content": PLACEHOLDER})
            elif removed and record.get("source") not in ("USER_EXPLICIT", "MODEL"):
                record = erase(record, removed)
            record = record if rewrite is None else rewrite(record)
            lines[name].append({**record, "step_index": number[index]})
    return Forked(
        kept,
        {name: b"".join(map(as_line, found)) for name, found in lines.items()},
        longest_first({*removed, *trimmed}),
        estimate_tokens(_size(full)),
        estimate_tokens(_size(next(iter(lines.values()), []))),
    )
