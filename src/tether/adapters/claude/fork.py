"""Build a forked Claude Code transcript: the same records in a new file under a new session id, minus what the person
removed (FR-SES-09, FR-SES-10). The original is only read.

Works on the native records, not on UIR, so every record Claude Code wrote (attachments, titles, bookkeeping) is kept
as it was, apart from `sessionId` and the `parentUuid` links that pointed at a removed record. A reply Claude Code wrote
as several records (one `message.id`) is one message here too, as in `reader.py`.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tether.adapters.sdk.forking import PLACEHOLDER, UnknownSelection, estimate_tokens
from tether.adapters.sdk.jsonl import read_jsonl


@dataclass(frozen=True)
class Forked:
    content: bytes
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


def fork_transcript(path: Path, new_id: str, remove: set[str], trim: set[str], title: str | None) -> Forked:
    records = [r.data for r in read_jsonl(path) if r.data is not None]
    head_of: dict[str, str] = {}  # a message record's uuid -> the uuid of the message it belongs to
    heads: set[str] = set()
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
        head_of[uuid] = last = uuid
        heads.add(uuid)
        last_reply = reply if data.get("type") == "assistant" else None
        if data.get("type") != "assistant":
            last = None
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

    out: list[dict[str, Any]] = []
    trimmed = 0
    before = after = 0
    for data in records:
        uuid = data.get("uuid")
        size = _size(data) if head_of.get(str(uuid)) else 0
        before += size
        if uuid in dropped:
            continue
        data = dict(data)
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
        removed_messages=len(dropped_heads),
        trimmed_outputs=trimmed,
        tokens_before=estimate_tokens(before),
        tokens_after=estimate_tokens(after),
    )
