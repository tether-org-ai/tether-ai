"""Build a forked Codex rollout: the same lines in a new file under a new thread id, minus what the person removed
(FR-SES-09, FR-SES-10). The original is only read.

Messages are the ones `rollout.read_rollout` builds, so what the viewer shows as one message is one unit here. A tool
call and its output share a `call_id` and go together. Every other line (events, turn context, token counts) stays.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tether.adapters.codex.rollout import read_rollout
from tether.adapters.sdk.forking import PLACEHOLDER, UnknownSelection, estimate_tokens
from tether.adapters.sdk.jsonl import read_jsonl


@dataclass(frozen=True)
class Forked:
    content: bytes
    removed_messages: int
    trimmed_outputs: int
    tokens_before: int
    tokens_after: int


def _call_id(data: dict[str, Any]) -> str | None:
    payload = data.get("payload")
    call = payload.get("call_id") if isinstance(payload, dict) else None
    return call if isinstance(call, str) else None


def _is_output(data: dict[str, Any]) -> bool:
    payload = data.get("payload")
    return (
        data.get("type") == "response_item"
        and isinstance(payload, dict)
        and str(payload.get("type", "")).endswith("_output")
    )


def _size(data: dict[str, Any]) -> int:
    payload = data.get("payload")
    if data.get("type") != "response_item" or not isinstance(payload, dict):
        return 0
    return len(json.dumps({k: v for k, v in payload.items() if k != "type"}, ensure_ascii=False))


def fork_rollout(path: Path, new_id: str, remove: set[str], trim: set[str]) -> Forked:
    lines: dict[str, list[int]] = {}
    read_rollout(path, "", None, lines)
    records = {r.line_no: r.data for r in read_jsonl(path) if r.data is not None}
    outputs = {c for d in records.values() if _is_output(d) and (c := _call_id(d))}
    unknown = sorted((remove - set(lines)) | (trim - outputs))
    if unknown:
        raise UnknownSelection(unknown)

    dropped = {n for message in remove for n in lines[message]}
    calls = {c for n in dropped if (c := _call_id(records[n]))}
    dropped |= {n for n, d in records.items() if _call_id(d) in calls}
    removed = {m for m, numbers in lines.items() if set(numbers) & dropped}

    out: list[dict[str, Any]] = []
    trimmed = before = after = 0
    for number, data in records.items():
        size = _size(data)
        before += size
        if number in dropped:
            continue
        after += size
        data = dict(data)
        payload = data.get("payload")
        if data.get("type") == "session_meta" and isinstance(payload, dict):
            data["payload"] = {**payload, **{k: new_id for k in ("id", "session_id") if k in payload}}
        elif _is_output(data) and _call_id(data) in trim and isinstance(payload, dict):
            after -= len(json.dumps(payload.get("output"), ensure_ascii=False)) - len(PLACEHOLDER)
            data["payload"] = {**payload, "output": PLACEHOLDER}
            trimmed += 1
        out.append(data)
    text = "".join(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n" for d in out)
    return Forked(text.encode(), len(removed), trimmed, estimate_tokens(before), estimate_tokens(after))


def edit_text(path: Path, message: str, text: str, block: int) -> tuple[bytes, str]:
    """The rollout with one text block of one message replaced, and that message's role. Every other line keeps its
    bytes. Raises UnknownSelection for an unknown message and ValueError when it has no such text block."""
    lines: dict[str, list[int]] = {}
    session = read_rollout(path, "", None, lines)
    if message not in lines:
        raise UnknownSelection([message])
    role = next(m.role for m in session.messages if m.id == message)
    raws = path.read_bytes().splitlines(keepends=True)
    seen = 0
    for number in lines[message]:
        data = json.loads(raws[number - 1])
        payload = data.get("payload")
        content = payload.get("content") if isinstance(payload, dict) else None
        for item in content if isinstance(content, list) else []:
            if isinstance(item, dict) and item.get("type") in {"input_text", "output_text"} and "text" in item:
                if seen == block:
                    if item["text"] != text:
                        item["text"] = text
                        line = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
                        raws[number - 1] = line + (b"\n" if raws[number - 1].endswith(b"\n") else b"")
                    return b"".join(raws), role
                seen += 1
    raise ValueError(f"the message has {seen} text blocks, not {block + 1}")
