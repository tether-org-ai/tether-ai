"""Build a forked Claude Code transcript: the same records in a new file under a new session id, minus what the person
removed (FR-SES-09, FR-SES-10). The original is only read.

Works on the native records, not on UIR, so every record Claude Code wrote (attachments, titles, bookkeeping) is kept
as it was, apart from `sessionId` and the `parentUuid` links that pointed at a removed record. A reply Claude Code wrote
as several records (one `message.id`) is one message here too, as in `reader.py`.

When something is removed, Claude Code's own copies of it go too: the records that keep the conversation a second time
are dropped, and the words are erased from the other bookkeeping.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tether.adapters.sdk.forking import PLACEHOLDER, UnknownSelection, erase, estimate_tokens, longest_first, words_of
from tether.adapters.sdk.jsonl import read_jsonl

TITLES = frozenset({"ai-title", "custom-title"})
"""Earlier names of the session. The last one counts, and an earlier one may be a prompt that was removed."""

COPIES = frozenset(
    {"api-request", "api-request-blob", "api-request-shape", "call-started", "last-prompt", "queue-operation"}
)
"""Records in which Claude Code keeps the conversation a second time. It writes new ones as the session goes on."""


@dataclass(frozen=True)
class Forked:
    content: bytes
    words: list[str]
    """Every text that was taken out, longest first."""
    removed_messages: int
    trimmed_outputs: int
    tokens_before: int
    tokens_after: int


def _blocks(data: dict[str, Any]) -> list[dict[str, Any]]:
    message = data.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def _calls(data: dict[str, Any]) -> set[str]:
    """The tool call ids a record opens or answers."""
    found: set[str] = set()
    for block in _blocks(data):
        key = "id" if block.get("type") == "tool_use" else "tool_use_id" if block.get("type") == "tool_result" else None
        if key and isinstance(block.get(key), str):
            found.add(block[key])
    return found


def _size(data: dict[str, Any]) -> int:
    message = data.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return len(json.dumps(content, ensure_ascii=False)) if content is not None else 0


def message_heads(records: list[dict[str, Any]]) -> dict[str, str]:
    """Each message record's uuid -> the uuid of the message it belongs to. A reply Claude Code wrote as several records
    (one `message.id`, in a row) is one message, as `reader.read_transcript` builds it."""
    head_of: dict[str, str] = {}
    last: str | None = None
    last_reply: object = None
    for data in records:
        uuid = data.get("uuid")
        if data.get("type") not in {"user", "assistant"} or not isinstance(data.get("message"), dict):
            continue
        if not isinstance(uuid, str):
            continue
        reply = data["message"].get("id")
        if data.get("type") == "assistant" and last is not None and reply is not None and reply == last_reply:
            head_of[uuid] = last
            continue
        head_of[uuid] = uuid
        last = uuid if data.get("type") == "assistant" else None
        last_reply = reply if data.get("type") == "assistant" else None
    return head_of


def fork_transcript(path: Path, new_id: str, remove: set[str], trim: set[str], title: str | None) -> Forked:
    records = [r.data for r in read_jsonl(path) if r.data is not None]
    head_of = message_heads(records)
    heads = set(head_of.values())
    results = {c for d in records if d.get("type") == "user" for b in _blocks(d) if (c := b.get("tool_use_id"))}
    unknown = sorted((remove - heads) | (trim - results))
    if unknown:
        raise UnknownSelection(unknown)

    dropped_heads = set(remove)
    while True:  # a call and its result go together, and so do all the records of a reply
        calls = {c for d in records if head_of.get(str(d.get("uuid"))) in dropped_heads for c in _calls(d)}
        more = {
            head_of[u]
            for d in records
            if (u := d.get("uuid")) in head_of and head_of[u] not in dropped_heads and _calls(d) & calls
        }
        if not more:
            break
        dropped_heads |= more
    dropped = {u for u, head in head_of.items() if head in dropped_heads}
    parent_of = {d["uuid"]: d.get("parentUuid") for d in records if isinstance(d.get("uuid"), str)}

    def nearest_kept(uuid: object) -> object:
        seen: set[object] = set()
        while uuid in dropped and uuid not in seen:
            seen.add(uuid)
            uuid = parent_of.get(uuid)
        return uuid

    gone: set[str] = set()
    for data in records:
        if data.get("uuid") in dropped:
            gone |= words_of([data["message"].get("content"), data.get("toolUseResult")])
        elif trim & _calls(data):
            gone |= {
                w for b in _blocks(data) if b.get("tool_use_id") in trim for w in words_of(b.get("content"))
            } | words_of(data.get("toolUseResult"))
    words = longest_first(gone)

    out: list[dict[str, Any]] = []
    trimmed = 0
    before = after = 0
    for data in records:
        uuid = data.get("uuid")
        size = _size(data) if head_of.get(str(uuid)) else 0
        before += size
        if uuid in dropped or ((dropped or trim) and data.get("type") in COPIES):
            continue
        if title and (dropped or trim) and data.get("type") in TITLES:
            continue
        data = dict(data) if uuid in head_of or not words else erase(data, words)
        after += size
        if "sessionId" in data:
            data["sessionId"] = new_id
        for key in ("parentUuid", "logicalParentUuid"):
            if data.get(key) in dropped:
                data[key] = nearest_kept(data[key])
        if data.get("type") == "user" and trim & _calls(data):
            message = dict(data["message"])
            blocks = []
            for block in message["content"]:
                if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("tool_use_id") in trim:
                    after -= len(json.dumps(block.get("content"), ensure_ascii=False)) - len(PLACEHOLDER)
                    block = {**block, "content": PLACEHOLDER}
                    trimmed += 1
                blocks.append(block)
            message["content"] = blocks
            data["message"] = message
            data.pop("toolUseResult", None)
        out.append(data)
    if title:
        out.append({"type": "custom-title", "customTitle": title, "sessionId": new_id})
    text = "".join(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n" for d in out)
    return Forked(
        content=text.encode(),
        words=words,
        removed_messages=len(dropped_heads),
        trimmed_outputs=trimmed,
        tokens_before=estimate_tokens(before),
        tokens_after=estimate_tokens(after),
    )


def edit_text(path: Path, message: str, text: str, block: int) -> tuple[bytes, str]:
    """The transcript with one text block of one message replaced, and the role of that message. Every other line keeps
    its bytes. Raises UnknownSelection for an unknown message and ValueError when it has no such text block."""
    raws = path.read_bytes().splitlines(keepends=True)
    parsed: list[dict[str, Any] | None] = []
    for raw in raws:
        try:
            value = json.loads(raw)
        except ValueError:
            value = None
        parsed.append(value if isinstance(value, dict) else None)
    head_of = message_heads([d for d in parsed if d is not None])
    if message not in set(head_of.values()):
        raise UnknownSelection([message])
    seen = 0
    role = ""
    for index, data in enumerate(parsed):
        if data is None or head_of.get(str(data.get("uuid"))) != message:
            continue
        role = str(data.get("type"))
        content = data["message"].get("content")
        if isinstance(content, str):
            if seen == block:
                if content != text:
                    data["message"]["content"] = text
                    raws[index] = _dump(data, raws[index])
                return b"".join(raws), role
            seen += 1
        elif isinstance(content, list):
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                    if seen == block:
                        if item["text"] != text:
                            item["text"] = text
                            raws[index] = _dump(data, raws[index])
                        return b"".join(raws), role
                    seen += 1
    raise ValueError(f"the message has {seen} text blocks, not {block + 1}")


def _dump(data: dict[str, Any], original: bytes) -> bytes:
    line = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    return line + (b"\n" if original.endswith(b"\n") else b"")
