"""The messages of an Antigravity conversation, from the transcript it writes beside each one (docs/formats/
antigravity.md): `brain/<id>/.system_generated/logs/`, one JSON object per step.

A result carries no id. It answers the oldest call of the planner response before it that has none yet.
"""

from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

from tether.adapters.sdk.jsonl import read_jsonl
from tether.domain.uir import (
    Block,
    RawRecord,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    Usage,
)

RECORD = "antigravity-step"
NAMES = ("transcript_full.jsonl", "transcript.jsonl")
"""The second cuts long texts short."""
_OPEN, _CLOSE = "<USER_REQUEST>", "</USER_REQUEST>"


def path_of(app: Path, native_id: str) -> Path | None:
    """The conversation's transcript, or None when Antigravity wrote none."""
    logs = app / "brain" / native_id / ".system_generated" / "logs"
    return next((logs / name for name in NAMES if (logs / name).is_file()), None)


def typed(content: str) -> str:
    """What the person typed: the app puts its own notes around it."""
    start, end = content.find(_OPEN), content.rfind(_CLOSE)
    return content[start + len(_OPEN) : end].strip() if 0 <= start < end else content


def _when(record: dict[str, Any]) -> datetime | None:
    value = record.get("created_at")
    try:
        return datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _text(record: dict[str, Any], key: str) -> str:
    value = record.get(key)
    return value if isinstance(value, str) else ""


def _count(record: dict[str, Any], key: str) -> int | None:
    value = record.get(key)
    return value if isinstance(value, int) else None


def _usage(record: dict[str, Any]) -> Usage | None:
    taken, given = _count(record, "input_tokens"), _count(record, "output_tokens")
    cached = _count(record, "cache_read_tokens")
    if taken is None and given is None and cached is None:
        return None
    return Usage(input_tokens=taken, output_tokens=given, cache_read_tokens=cached)


def _planned(record: dict[str, Any], step: str, waiting: deque[str]) -> list[Block]:
    blocks: list[Block] = []
    if thinking := _text(record, "thinking"):
        blocks.append(ThinkingBlock(text=thinking))
    if said := _text(record, "content"):
        blocks.append(TextBlock(text=said))
    calls = record.get("tool_calls")
    for at, call in enumerate(calls if isinstance(calls, list) else []):
        if not isinstance(call, dict):
            continue
        given, call_id = call.get("args"), f"{step}-{at}"
        arguments = given if isinstance(given, dict) else {}
        blocks.append(ToolCallBlock(call_id=call_id, name=_text(call, "name"), input=arguments))
        waiting.append(call_id)
    return blocks


def read(app: Path, native_id: str) -> list[UIRMessage] | None:
    """The messages, or None when there is no transcript to read them from."""
    path = path_of(app, native_id)
    if path is None:
        return None
    messages: list[UIRMessage] = []
    waiting: deque[str] = deque()  # calls with no result yet
    planner = -1  # the message that made them
    for line in read_jsonl(path):
        record = line.data
        if record is None:
            continue
        kind, source = _text(record, "type"), _text(record, "source")
        step = f"step-{record.get('step_index', line.line_no)}"
        native = RawRecord(format=RECORD, data=record, line=line.line_no)
        content = _text(record, "content")
        common: dict[str, Any] = {"id": step, "timestamp": _when(record), "native": native}
        if kind == "USER_INPUT":
            messages.append(UIRMessage(role="user", blocks=[TextBlock(text=typed(content))], **common))
        elif kind == "PLANNER_RESPONSE":
            waiting.clear()
            if blocks := _planned(record, step, waiting):
                planner = len(messages)
                model = _text(record, "model") or None
                messages.append(
                    UIRMessage(role="assistant", model=model, usage=_usage(record), blocks=blocks, **common)
                )
        elif kind == "ERROR_MESSAGE":
            if failed := _text(record, "error"):
                messages.append(UIRMessage(role="system", blocks=[TextBlock(text=failed)], **common))
        elif source == "MODEL" and waiting:
            result = ToolResultBlock(
                call_id=waiting.popleft(), output=content, is_error=_text(record, "status") == "ERROR"
            )
            blocks = [*messages[planner].blocks, result]
            messages[planner] = messages[planner].model_copy(update={"blocks": blocks})
        elif content:
            messages.append(UIRMessage(role="system", blocks=[TextBlock(text=content)], **common))
    for at in range(1, len(messages)):  # one conversation, in order
        messages[at] = messages[at].model_copy(update={"parent_id": messages[at - 1].id})
    return messages
