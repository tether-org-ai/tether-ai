"""Build a forked Codex rollout: the same lines in a new file under a new thread id, minus what the person removed
(FR-SES-09, FR-SES-10). The original is only read.

Messages are the ones `rollout.read_rollout` builds, so what the viewer shows as one message is one unit here. A tool
call and its output share a `call_id` and go together. Every other line (events, turn context, token counts) stays, but
without the words that were removed: Codex writes most of a conversation twice, as items and as events.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tether.adapters.codex.rollout import read_rollout
from tether.adapters.sdk.forking import (
    COPY_LENGTH,
    PLACEHOLDER,
    UnknownSelection,
    erase,
    estimate_tokens,
    longest_first,
    words_of,
)
from tether.adapters.sdk.jsonl import read_jsonl


@dataclass(frozen=True)
class Forked:
    content: bytes
    words: list[str]
    """Every text that was taken out, longest first."""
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


_SHOWN_EVENTS = {"agent_message", "item_completed", "user_message"}
"""Events that show one message or one tool call. They go when what they show is removed."""


def _event_kind(data: dict[str, Any]) -> str | None:
    payload = data.get("payload")
    kind = payload.get("type") if data.get("type") == "event_msg" and isinstance(payload, dict) else None
    return kind if kind in _SHOWN_EVENTS else None


def _twins(records: dict[int, dict[str, Any]], dropped: set[int]) -> set[int]:
    """The events that repeat a removed item: those that name it, or else, of those with exactly its words, the nearest
    of each kind. By place and not only by words, since a session may hold many messages that say "OK"."""
    events: dict[str, list[tuple[int, set[str], object]]] = {}
    for number, data in records.items():
        if kind := _event_kind(data):
            item = data["payload"].get("item")
            named = item.get("id") if isinstance(item, dict) else None
            events.setdefault(kind, []).append((number, words_of(data["payload"]), named))
    found: set[int] = set()
    for number in sorted(dropped):
        payload = records[number].get("payload")
        if not isinstance(payload, dict):
            continue
        ids = {i for i in (payload.get("id"), payload.get("call_id")) if i}
        content = payload.get("content")
        blocks = content if isinstance(content, list) else []
        said = {str(b["text"]) for b in blocks if isinstance(b, dict) and b.get("text")}
        for shown in events.values():
            same = [n for n, _, named in shown if named in ids] or [
                n for n, words, _ in shown if n not in found and said & words
            ]
            if same:
                found.add(min(same, key=lambda n: abs(n - number)))
    return found


_MESSAGE_ITEMS = {"AgentMessage", "Reasoning", "UserMessage"}
_INPUT_KEYS = frozenset(
    {
        "action",
        "arguments",
        "changes",
        "command",
        "cwd",
        "duration",
        "exit_code",
        "id",
        "parsed_cmd",
        "process_id",
        "query",
        "readOnlyHint",
        "server",
        "source",
        "status",
        "tool",
        "type",
    }
)
"""What a tool event says about the call. Everything else in it is what came back, under names that differ by tool."""


def _tool_item(data: dict[str, Any]) -> dict[str, Any] | None:
    payload = data.get("payload")
    item = payload.get("item") if data.get("type") == "event_msg" and isinstance(payload, dict) else None
    return item if isinstance(item, dict) and item.get("type") not in _MESSAGE_ITEMS else None


def _plain(text: str) -> str:
    """Without quotes, backslashes and line breaks: a command is escaped in a call's script and not in its event."""
    return re.sub(r"(?:\\[nrt]|[\\\"'\s])+", " ", text)


def _command_of(item: dict[str, Any]) -> str:
    command = item.get("command")
    return _plain(str(command[-1] if isinstance(command, list) and command else command or "")).strip()


def _tool_events(records: dict[int, dict[str, Any]], calls: set[str]) -> set[int]:
    """The events that show what these tool calls ran and printed. An event has an id of its own, so it is known by its
    command and its place. Codex writes it before the call's output, or later, when the command went on in the
    background; then it may stand inside another call, or after them all. When it may be of one of these calls, it
    counts as theirs, even if another call ran the same: a missing event costs less than one that shows what was
    removed."""
    asked: dict[str, str] = {}
    shown: set[tuple[str, str]] = set()
    """The calls whose event for a command has been seen, so that a later event of the same command is not theirs."""
    open_now: list[str] = []
    turn: list[str] = []
    found: set[int] = set()
    for number in sorted(records):
        data = records[number]
        call = _call_id(data)
        payload = data.get("payload")
        if data.get("type") == "event_msg" and isinstance(payload, dict) and payload.get("type") == "task_started":
            open_now, turn = [], []
        elif call and _is_output(data):
            open_now = [c for c in open_now if c != call]
        elif call and data.get("type") == "response_item":
            asked[call] = _plain(" ".join(words_of(payload)))
            open_now.append(call)
            turn.append(call)
        elif (item := _tool_item(data)) is not None:
            ran = _command_of(item)
            whole = re.compile(rf"(?<!\w){re.escape(ran)}(?!\w)") if ran else None
            of_command = [c for c, text in asked.items() if whole and whole.search(text)]
            waiting = [c for c in of_command if (c, ran) not in shown]
            owners = waiting or of_command or open_now or turn or list(asked)
            if len(owners) == 1:
                shown.add((owners[0], ran))
            if calls & set(owners):
                found.add(number)
    return found


def _blank(value: Any) -> Any:
    """What came back with nothing of it left, in the shape Codex reads: numbers and the names of fields may say as
    much as the texts, so only the frame of a tool's result stays. None is for a field to leave out."""
    if isinstance(value, str):
        return PLACEHOLDER if value else value
    if isinstance(value, list):
        return [_blank(v) for v in value if isinstance(v, (str, dict))]
    if not isinstance(value, dict):
        return None
    if "type" in value:
        return {"type": "text", "text": PLACEHOLDER}
    frame = {k: _blank(value[k]) for k in ("Ok", "Err", "content") if k in value}
    if isinstance(value.get("isError"), bool):
        frame["isError"] = value["isError"]
    return frame


def _without_output(data: dict[str, Any]) -> dict[str, Any]:
    fields = data["payload"]["item"].items()
    item = {k: kept for k, v in fields if (kept := v if k in _INPUT_KEYS else _blank(v)) is not None}
    return {**data, "payload": {**data["payload"], "item": item}}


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

    twins = _twins(records, dropped) | _tool_events(records, calls)
    shortened = _tool_events(records, trim)
    gone = longest_first({w for n in dropped for w in words_of(records[n].get("payload"))})
    long = [w for w in gone if len(w) >= COPY_LENGTH]
    cut = longest_first(
        {
            w
            for d in records.values()
            if _is_output(d) and _call_id(d) in trim
            for w in words_of(d["payload"].get("output"))
        }
    )

    out: list[dict[str, Any]] = []
    trimmed = before = after = 0
    for number, data in records.items():
        size = _size(data)
        before += size
        if number in dropped or number in twins:
            continue
        if data.get("type") not in {"response_item", "session_meta"}:
            if _event_kind(data):  # `_twins` has found the short ones by their place: an "OK" elsewhere is kept
                if long and erase(data, long) != data:
                    continue
            elif gone:
                data = erase(data, gone)
            if number in shortened:
                data = _without_output(data)
            if cut:
                data = erase(data, cut)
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
    return Forked(
        text.encode(),
        longest_first({*gone, *cut}),
        len(removed),
        trimmed,
        estimate_tokens(before),
        estimate_tokens(after),
    )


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
