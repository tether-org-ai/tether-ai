"""One OpenCode session as the neutral model (docs/formats/opencode.md).

A row of `session_message` is one message, and its JSON depends on its `type`. OpenCode 2.5 keeps the parts of a reply
(text, reasoning, tool calls) as rows of `session_part`; older versions and `session import` keep them inside the
message. When a message has part rows they are its content.
"""

import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from tether.adapters.sdk.sqlite import table_names
from tether.domain.identity import Surface
from tether.domain.uir import (
    Block,
    ImageBlock,
    RawRecord,
    ResultContent,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    Usage,
)

FORMAT = "opencode-row"
Role = Literal["user", "assistant", "system"]


@dataclass(frozen=True)
class MessageRow:
    """A message with its content in one place, wherever the database keeps it."""

    id: str
    type: str
    seq: int
    created: int
    text: str
    """Its `data` as it is stored."""
    data: dict[str, Any] | None
    """The same as JSON, with the parts in `content`; None when it is not JSON."""
    parts: list[sqlite3.Row] = field(default_factory=list)
    size: int = 0


def when(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def as_object(text: str) -> dict[str, Any] | None:
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def message_rows(db: sqlite3.Connection, native: str) -> list[MessageRow]:
    """The messages of a session in their order."""
    parts: dict[str, list[sqlite3.Row]] = defaultdict(list)
    if "session_part" in table_names(db):
        for part in db.execute(
            "SELECT * FROM session_part WHERE session_id = ? ORDER BY message_id, ordinal", (native,)
        ):
            parts[part["message_id"]].append(part)
    found: list[MessageRow] = []
    for row in db.execute(
        "SELECT id, type, seq, time_created, data FROM session_message WHERE session_id = ? ORDER BY seq", (native,)
    ):
        own = parts.get(row["id"], [])
        data = as_object(row["data"])
        if data is not None and own:
            data["content"] = [content for p in own if (content := as_object(p["data"])) is not None]
        size = len(row["data"].encode()) + sum(len(p["data"].encode()) for p in own)
        found.append(MessageRow(row["id"], row["type"], row["seq"], row["time_created"], row["data"], data, own, size))
    return found


def _dicts(value: object) -> list[dict[str, Any]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _file(item: dict[str, Any]) -> ImageBlock | None:
    """An attached picture. Another kind of file stays in the record only."""
    mime, data = item.get("mime"), item.get("data")
    if not isinstance(mime, str) or not mime.startswith("image/") or not isinstance(data, str):
        return None
    return ImageBlock(media_type=mime, data_b64=data)


def _result(call_id: str, state: dict[str, Any]) -> ToolResultBlock | None:
    """What a finished call gave back; a call that was interrupted has nothing."""
    failed = state.get("status") == "error"
    if not failed and state.get("status") != "completed":
        return None
    given: list[ResultContent] = []
    for item in _dicts(state.get("content")):
        block = TextBlock(text=item["text"]) if isinstance(item.get("text"), str) else _file(item)
        if block is not None:
            given.append(block)
    if not given and failed:
        error = state.get("error")
        given = [TextBlock(text=_text(error.get("message")) if isinstance(error, dict) else _text(error))]
    if len(given) == 1 and isinstance(given[0], TextBlock):
        return ToolResultBlock(call_id=call_id, output=given[0].text, is_error=failed)
    return ToolResultBlock(call_id=call_id, output=given or "", is_error=failed)


def _reply(content: object) -> list[Block]:
    blocks: list[Block] = []
    for part in _dicts(content):
        kind = part.get("type")
        if kind == "text" and _text(part.get("text")):
            blocks.append(TextBlock(text=part["text"]))
        elif kind == "reasoning" and _text(part.get("text")):
            blocks.append(ThinkingBlock(text=part["text"], signed=bool(part.get("native"))))
        elif kind == "tool" and isinstance(part.get("id"), str):
            state = part.get("state")
            state = state if isinstance(state, dict) else {}
            given = state.get("input")
            call = part["id"]
            blocks.append(
                ToolCallBlock(
                    call_id=call, name=_text(part.get("name")), input=given if isinstance(given, dict) else {}
                )
            )
            if (result := _result(call, state)) is not None:
                blocks.append(result)
    return blocks


def blocks_of(row: MessageRow) -> tuple[Role, list[Block]] | None:
    """Who said a message and what is in it, or None for a row that is no message: how a turn ended, a switch of the
    model, a notice about its instructions, a compaction that failed, a reply that never came, or a type this version of
    Tether.ai does not know."""
    data = row.data
    if data is None:
        return None
    blocks: list[Block]
    role: Role = "system"
    if row.type == "user":
        role = "user"
        blocks = [TextBlock(text=data["text"])] if _text(data.get("text")) else []
        blocks += [image for item in _dicts(data.get("files")) if (image := _file(item)) is not None]
    elif row.type == "assistant":
        role = "assistant"
        blocks = _reply(data.get("content"))
    elif row.type == "synthetic":  # what OpenCode told the model, such as a sub-agent's answer
        blocks = [TextBlock(text=data["text"])] if _text(data.get("text")) else []
    elif row.type == "compaction":  # only a finished one has a summary
        blocks = [TextBlock(text=data["summary"])] if _text(data.get("summary")) else []
    else:
        return None
    return (role, blocks) if blocks else None


def model_of(row: MessageRow) -> str | None:
    model = row.data.get("model") if row.data and row.type == "assistant" else None
    return _text(model.get("id")) or None if isinstance(model, dict) else None


def surface_of(row: MessageRow) -> Surface | None:
    """Where a prompt was typed. The desktop app records how it showed the prompt; the CLI never does."""
    if row.type != "user" or row.data is None:
        return None
    metadata = row.data.get("metadata")
    return "desktop" if isinstance(metadata, dict) and "displayText" in metadata else "cli"


def _usage(data: dict[str, Any]) -> Usage | None:
    tokens = data.get("tokens")
    if not isinstance(tokens, dict):
        return None
    cache = tokens.get("cache")
    cache = cache if isinstance(cache, dict) else {}

    def count(value: object) -> int | None:
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    return Usage(
        input_tokens=count(tokens.get("input")),
        output_tokens=count(tokens.get("output")),
        cache_read_tokens=count(cache.get("read")),
        cache_write_tokens=count(cache.get("write")),
    )


def _is_picture(item: dict[str, Any]) -> bool:
    return str(item.get("mime", "")).startswith("image/")


def raw(row: MessageRow) -> RawRecord:
    """The row as it can be written again: with the parts inside the message, as OpenCode's own export has it.

    An attached file that is not a picture loses its contents here. They are base64 text, in which nobody sees a secret
    and a search for the text to hide in a shared session finds nothing."""
    data: Any = row.text
    if row.data is not None:
        data = dict(row.data)
        if files := _dicts(data.get("files")):
            data["files"] = [f if _is_picture(f) else {k: v for k, v in f.items() if k != "data"} for f in files]
    record = {"id": row.id, "type": row.type, "time_created": row.created, "data": data}
    return RawRecord(format=FORMAT, data=record, line=row.seq)


def conversation(rows: list[MessageRow]) -> tuple[list[UIRMessage], list[RawRecord]]:
    """The messages, each following the one before it, and the rows that are not messages."""
    messages: list[UIRMessage] = []
    others: list[RawRecord] = []
    surface: Surface | None = None
    for row in rows:
        surface = surface_of(row) or surface
        turn = blocks_of(row)
        if turn is None:
            others.append(raw(row))
            continue
        role, blocks = turn
        messages.append(
            UIRMessage(
                id=row.id,
                parent_id=messages[-1].id if messages else None,
                role=role,
                timestamp=when(row.created),
                model=model_of(row),
                surface=surface,
                blocks=blocks,
                usage=_usage(row.data or {}) if role == "assistant" else None,
                native=raw(row),
            )
        )
    return messages, others
