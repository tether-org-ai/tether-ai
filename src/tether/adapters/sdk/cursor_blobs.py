"""One Cursor conversation as the neutral model, for the desktop app and the CLI (docs/formats/cursor.md).

Both keep the same things: messages as JSON blobs named by their sha256, and a protobuf "root" that lists them. The root
has two lists. Field 1 is what the model gets next, which a compaction shortens. Field 8 is one blob per turn, and keeps
all of them: it is what the person sees, so it is what is read here. A turn names what the person typed and the steps of
the reply. The name, arguments and result of a tool call are in the JSON messages, found by the call's id; only whether
the call failed is in the step.
"""

import base64
import json
import sqlite3
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from tether.adapters.sdk import protobuf
from tether.adapters.sdk.protobuf import Field
from tether.domain.uir import (
    Block,
    ImageBlock,
    RawRecord,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    Usage,
)

TURN, COMPACTION = "cursor-turn", "cursor-compaction"
_KINDS = {1: "Shell", 4: "Glob", 5: "Grep", 8: "Read", 12: "StrReplace", 19: "Task"}
"""The tool kinds of a step, for a call whose own message is gone."""
_NOT_A_KIND = 57
"""A tool step has its call id in this field; its kind is the field with a smaller number."""


@dataclass(frozen=True)
class Blobs:
    """Where a conversation's blobs are."""

    get: Callable[[str], bytes | None]
    """The blob with this sha256, in hex."""
    every: Callable[[], Iterable[bytes]]
    """All blobs that may hold a message of this conversation. Only used for a call of before a compaction."""


def stored_blobs(db: sqlite3.Connection) -> Blobs:
    """The blobs of a `cursorDiskKV` table, where both apps keep them."""

    def as_bytes(value: object) -> bytes:
        return value.encode() if isinstance(value, str) else bytes(value) if isinstance(value, bytes) else b""

    def get(name: str) -> bytes | None:
        row = db.execute("SELECT value FROM cursorDiskKV WHERE key = ?", (f"agentKv:blob:{name}",)).fetchone()
        return None if row is None else as_bytes(row[0])

    def every() -> Iterator[bytes]:
        for row in db.execute("SELECT value FROM cursorDiskKV WHERE key >= 'agentKv:blob:' AND key < 'agentKv:blob;'"):
            yield as_bytes(row[0])

    return Blobs(get, every)


@dataclass
class Conversation:
    messages: list[UIRMessage] = field(default_factory=list)
    others: list[RawRecord] = field(default_factory=list)


def as_message(data: bytes | None) -> dict[str, Any] | None:
    """A blob that is a JSON message."""
    if data is None or not data.startswith(b"{"):
        return None
    try:
        value = json.loads(data)
    except ValueError:
        return None
    return value if isinstance(value, dict) and isinstance(value.get("role"), str) else None


def when(ms: object) -> datetime | None:
    return datetime.fromtimestamp(ms / 1000, tz=UTC) if isinstance(ms, int) and ms > 0 else None


def parts(message: dict[str, Any]) -> list[dict[str, Any]]:
    content = message.get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [p for p in content if isinstance(p, dict)] if isinstance(content, list) else []


def hashes(message: Iterable[Field], number: int) -> list[str]:
    return [
        value.hex() for value in protobuf.repeated(message, number) if isinstance(value, bytes) and len(value) == 32
    ]


@dataclass
class _Calls:
    """The tool calls and results of the JSON messages, by call id."""

    calls: dict[str, tuple[str, dict[str, Any]]] = field(default_factory=dict)
    results: dict[str, str] = field(default_factory=dict)
    searched_all: bool = False

    def add(self, message: dict[str, Any]) -> None:
        for part in parts(message):
            call = part.get("toolCallId")
            if not isinstance(call, str):
                continue
            if part.get("type") == "tool-call":
                given = part.get("args")
                self.calls[call] = (str(part.get("toolName") or ""), given if isinstance(given, dict) else {})
            elif part.get("type") == "tool-result":
                result = part.get("result")
                self.results[call] = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)

    def find(self, call: str, blobs: Blobs) -> None:
        """Look through every blob for a call the listed messages don't have, once."""
        if call in self.calls or self.searched_all:
            return
        self.searched_all = True
        for data in blobs.every():
            if (message := as_message(data)) is not None:
                self.add(message)


def _usage(tokens: list[Field]) -> Usage | None:
    if not tokens:
        return None
    return Usage(
        input_tokens=protobuf.whole(tokens, 1),
        output_tokens=protobuf.whole(tokens, 2),
        cache_read_tokens=protobuf.whole(tokens, 3),
        cache_write_tokens=protobuf.whole(tokens, 4),
    )


def _images(user: list[Field], blobs: Blobs) -> list[ImageBlock]:
    found: list[ImageBlock] = []
    for value in protobuf.repeated(protobuf.sub(user, 3), 1):
        if not isinstance(value, bytes):
            continue
        attached = protobuf.fields(value)
        data = blobs.get(protobuf.blob(attached, 1).hex())
        mime = protobuf.text(attached, 7)
        if data is not None and mime.startswith("image/"):
            found.append(ImageBlock(media_type=mime, data_b64=base64.b64encode(data).decode()))
    return found


def _call(step: list[Field], calls: _Calls, blobs: Blobs) -> tuple[list[Block], int | None]:
    """A tool step as its call and result, and when it started."""
    call = protobuf.text(step, 57)
    kind = next((number for number, _ in step if number < _NOT_A_KIND), 0)
    given = protobuf.sub(protobuf.sub(step, kind), 2) if kind else []
    failed = protobuf.first(given, 2) is not None and protobuf.first(given, 1) is None
    calls.find(call, blobs)
    name, arguments = calls.calls.get(call, (_KINDS.get(kind, "tool"), {}))
    blocks: list[Block] = [ToolCallBlock(call_id=call, name=name, input=arguments)]
    if call in calls.results:
        blocks.append(ToolResultBlock(call_id=call, output=calls.results[call], is_error=failed))
    return blocks, protobuf.whole(step, 59)


def _asked(user_blob: str, record: RawRecord, blobs: Blobs) -> UIRMessage:
    """What the person typed. Raises ValueError or KeyError when it can't be read."""
    typed = blobs.get(user_blob)
    if typed is None:
        raise KeyError(user_blob)
    user = protobuf.fields(typed)
    blocks: list[Block] = [TextBlock(text=text)] if (text := protobuf.text(user, 1)) else []
    return UIRMessage(
        id=protobuf.text(user, 2) or user_blob,
        role="user",
        timestamp=when(protobuf.whole(user, 25)),
        blocks=[*blocks, *_images(user, blobs)],
        native=record,
    )


def _step(name: str, calls: _Calls, blobs: Blobs) -> tuple[list[Block], int | None]:
    """The blocks of one step and when it started. Raises ValueError or KeyError when it can't be read."""
    stored = blobs.get(name)
    if stored is None:
        raise KeyError(name)
    blocks: list[Block] = []
    started: int | None = None
    for number, value in protobuf.fields(stored):
        if not isinstance(value, bytes):
            continue
        step = protobuf.fields(value)
        at: int | None = None
        if number == 1 and (said := protobuf.text(step, 1)):
            blocks.append(TextBlock(text=said))
            at = protobuf.whole(step, 2)
        elif number == 3 and (thought := protobuf.text(step, 1)):
            blocks.append(ThinkingBlock(text=thought))
            at = protobuf.whole(step, 3)
        elif number == 2:
            found, at = _call(step, calls, blobs)
            blocks += found
        started = started or at
    return blocks, started


def _turn(name: str, calls: _Calls, blobs: Blobs) -> tuple[list[UIRMessage], bool]:
    """The messages of one turn, and whether a part of it could not be read. Raises when none of it can."""
    data = blobs.get(name)
    if data is None:
        raise KeyError(name)
    turn = protobuf.sub(protobuf.fields(data), 1)
    record = RawRecord(format=TURN, data={"turn": name})
    messages: list[UIRMessage] = []
    damaged = False
    for user_blob in hashes(turn, 1):
        try:
            asked = _asked(user_blob, record, blobs)
            if asked.blocks:  # a turn of replies only has a prompt with nothing in it
                messages.append(asked)
        except (KeyError, ValueError):
            damaged = True
    blocks: list[Block] = []
    started: int | None = None
    for step_blob in hashes(turn, 2):
        try:
            found, at = _step(step_blob, calls, blobs)
        except (KeyError, ValueError):
            damaged = True
            continue
        blocks += found
        started = started or at
    if blocks:
        spent = protobuf.sub(turn, 1000)
        messages.append(
            UIRMessage(
                id=protobuf.text(turn, 3) or name,
                role="assistant",
                timestamp=when(started or protobuf.whole(protobuf.sub(turn, 17), 3)),
                model=protobuf.text(spent, 2) or None,
                blocks=blocks,
                usage=_usage(protobuf.sub(spent, 3)),
                native=record,
            )
        )
    return messages, damaged


_ADDED = ("<system_reminder>", "<system-reminder>", "<image_files>")
_CONTEXT = ("<user_info>", "[Previous conversation summary]")
"""What Cursor writes into a user message of its own accord."""


def typed_text(text: str) -> str | None:
    """What the person typed in a text part of a user message, or None when Cursor wrote the part."""
    stripped = text.strip()
    if stripped.startswith(_ADDED) or stripped.startswith(_CONTEXT):
        return None
    if stripped.startswith("<user_query>") and stripped.endswith("</user_query>"):
        return stripped.removeprefix("<user_query>").removesuffix("</user_query>").strip("\n")
    return text


def _image(part: dict[str, Any]) -> ImageBlock | None:
    held, mime = part.get("image"), part.get("mimeType")
    if not isinstance(held, dict) or not isinstance(mime, str) or not isinstance(held.get("hex"), str):
        return None
    try:
        data = bytes.fromhex(held["hex"])
    except ValueError:
        return None
    return ImageBlock(media_type=mime, data_b64=base64.b64encode(data).decode())


def _from_messages(listed: list[tuple[str, dict[str, Any]]]) -> list[UIRMessage]:
    """The conversation from the model's messages, for one that has no turns to read."""
    messages: list[UIRMessage] = []
    for name, message in listed:
        role = message["role"]
        blocks: list[Block] = []
        for part in parts(message):
            kind, text = part.get("type"), part.get("text")
            if kind == "text" and isinstance(text, str):
                said = typed_text(text) if role == "user" else text
                if said:
                    blocks.append(TextBlock(text=said))
            elif kind == "reasoning" and isinstance(text, str) and text:
                blocks.append(ThinkingBlock(text=text, signed=bool(part.get("signature"))))
            elif kind == "image" and (image := _image(part)) is not None:
                blocks.append(image)
            elif kind == "tool-call" and isinstance(part.get("toolCallId"), str):
                given = part.get("args")
                arguments = given if isinstance(given, dict) else {}
                call = ToolCallBlock(call_id=part["toolCallId"], name=str(part.get("toolName") or ""), input=arguments)
                blocks.append(call)
            elif kind == "tool-result" and isinstance(part.get("toolCallId"), str):
                result = part.get("result")
                output = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
                blocks.append(ToolResultBlock(call_id=part["toolCallId"], output=output))
        if role == "system" or not blocks:
            continue
        said_by: Literal["user", "assistant"] = "user" if role == "user" else "assistant"
        if said_by == "assistant" and messages and messages[-1].role == "assistant":
            messages[-1] = messages[-1].model_copy(update={"blocks": [*messages[-1].blocks, *blocks]})
            continue
        record = RawRecord(format=TURN, data={"message": name})
        messages.append(UIRMessage(id=name, role=said_by, blocks=blocks, native=record))
    return messages


def read_conversation(root: bytes, blobs: Blobs) -> Conversation:
    """The conversation a root lists. What can't be read is left out and noted with its turn; the rest is read."""
    top = protobuf.fields(root)
    listed = [(name, message) for name in hashes(top, 1) if (message := as_message(blobs.get(name))) is not None]
    calls = _Calls()
    for _, message in listed:
        calls.add(message)
    found = Conversation()
    turns = hashes(top, 8)
    for name in turns:
        try:
            messages, damaged = _turn(name, calls, blobs)
        except (KeyError, ValueError):
            messages, damaged = [], True
        found.messages += messages
        if damaged:
            found.others.append(RawRecord(format=TURN, data={"turn": name, "unreadable": True}))
    if not turns:
        found.messages = _from_messages(listed)
    for name in hashes(top, 6):
        record = blobs.get(name)
        if record is not None:
            summary = protobuf.text(protobuf.fields(record), 1)
            found.others.append(RawRecord(format=COMPACTION, data={"summary": summary}))
    for index in range(1, len(found.messages)):
        found.messages[index] = found.messages[index].model_copy(update={"parent_id": found.messages[index - 1].id})
    return found
