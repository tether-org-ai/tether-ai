"""Write a session from a package, or from another agent, into Codex as a new rollout (FR-SHR-04, FR-SES-11).

From Codex itself every native record comes back in file order under a new id. From Claude Code the conversation is
written as plain messages: what was typed and answered, and each tool call and its output as an assistant message
with no event (so the model reads it and the conversation does not show it). Codex's own tool records carry
`encrypted_content` that only Codex can make, so no call is written as one.

Either way the rollout is a `legacy` one (no `history_mode`), and Codex shows a legacy rollout from its event records
(`task_started`, `user_message`, `agent_message`, `task_complete`), not from the `response_item` records, which are only
what the model is sent. Without the events the session resumes under its name and folder with an empty conversation
(found with a real 522-message session), so `with_turns` writes them next to every message."""

import json
import secrets
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tether.adapters.codex import rollout
from tether.adapters.sdk.text import parse_time
from tether.domain.transfer import Target, Text, turns_of
from tether.domain.uir import RawRecord, TextBlock, UIRSession

FORMAT = rollout.FORMAT
TARGET = Target(hides_context=True)
"""Codex keeps tool content out of the conversation it shows, and runs none of the other agents' tools."""


class CannotImport(ValueError):
    """There is nothing Codex can be given from this session. The message says why, for a person."""


@dataclass(frozen=True)
class Imported:
    content: bytes
    records: int
    notes: list[str] = field(default_factory=list)


def _prompt(record: dict[str, Any]) -> str:
    """What the person typed, when the record is the event for it: `user_message` in a `legacy` rollout, a completed
    `UserMessage` item in a `paginated` one (Codex 0.179)."""
    payload = record.get("payload") or {}
    if record.get("type") != "event_msg":
        return ""
    if payload.get("type") == "user_message":
        return str(payload.get("message", ""))
    item = payload.get("item")
    if payload.get("type") != "item_completed" or not isinstance(item, dict) or item.get("type") != "UserMessage":
        return ""
    return "\n".join(str(b["text"]) for b in item.get("content") or [] if isinstance(b, dict) and b.get("text"))


def thread_row(content: bytes, path: Path, title: str | None = None) -> dict[str, Any]:
    """The `threads` row of Codex's `state_5.sqlite` for a rollout written here: what Codex itself stores when it finds
    such a rollout (read from a real Codex). The terminal and the desktop app list from that table without reading the
    rollout folder, so a session without its row is only listed after `codex resume <id>` has made one. They also leave
    out a row with an empty `preview`, so a session in which nobody typed anything has its `title` there."""
    records = [json.loads(line) for line in content.decode().splitlines() if line.strip()]
    meta = next(r["payload"] for r in records if r.get("type") == "session_meta")
    first = next((said for r in records if (said := _prompt(r)).strip()), "")
    when = parse_time(str(meta.get("timestamp", ""))) or datetime.now(UTC)
    millis = int(when.timestamp() * 1000)
    return {
        "id": meta["id"],
        "rollout_path": str(path),
        "created_at": millis // 1000,
        "updated_at": millis // 1000,
        "created_at_ms": millis,
        "updated_at_ms": millis,
        "recency_at": millis // 1000,
        "recency_at_ms": millis,
        "source": str(meta.get("source", "cli")),
        "model_provider": str(meta.get("model_provider", "openai")),
        "cwd": str(meta.get("cwd", "")),
        "title": first,
        "first_user_message": first,
        "preview": first or title or "",
        "sandbox_policy": THREAD_SANDBOX,
        "approval_mode": "on-request",
        "cli_version": str(meta.get("cli_version", "")),
        "thread_source": str(meta.get("thread_source", "user")),
        "originator": str(meta.get("originator", "codex-tui")),
        "history_mode": str(meta.get("history_mode") or "legacy"),
        "memory_mode": "enabled",
        "tokens_used": 0,
        "has_user_event": 0,
        "archived": 0,
        "is_pinned": 0,
    }


THREAD_SANDBOX = (
    '{"type":"managed","file_system":{"type":"restricted","entries":[{"path":{"type":"special","value":'
    '{"kind":"root"}},"access":"read"}]},"network":"restricted"}'
)
"""The sandbox Codex gives a thread it builds from a rollout alone, which has no settings of its own: read only, no
network. A person who resumes the session sets what they want, as for any session."""


def uuid7() -> str:
    """A UUID version 7: 48 bits of milliseconds, then random bits. Codex names its sessions that way."""
    millis = int(time.time() * 1000) & ((1 << 48) - 1)
    rand = int.from_bytes(secrets.token_bytes(10), "big")  # 80 bits: 12 for the first random field, 62 for the second
    value = (millis << 80) | (0x7 << 76) | (((rand >> 62) & 0xFFF) << 64) | (0x2 << 62) | (rand & ((1 << 62) - 1))
    hexed = f"{value:032x}"
    return f"{hexed[:8]}-{hexed[8:12]}-{hexed[12:16]}-{hexed[16:20]}-{hexed[20:]}"


def rollout_path(root: Path, new_id: str, when: datetime) -> Path:
    local = when.astimezone()
    name = f"rollout-{local:%Y-%m-%dT%H-%M-%S}-{new_id}.jsonl"
    return root / "sessions" / f"{local:%Y}" / f"{local:%m}" / f"{local:%d}" / name


def _stamp(when: datetime) -> str:
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{when.microsecond // 1000:03d}Z"


def native_records(session: UIRSession) -> list[RawRecord]:
    found = [m.native for m in session.messages if m.native is not None] + session.passthrough
    return sorted(
        (r for r in found if r.format == FORMAT and isinstance(r.data, dict)),
        key=lambda r: (r.line is None, r.line or 0),
    )


def _rewritten(value: Any, old: str, new: str) -> Any:
    if isinstance(value, str):
        return new if value == old else value.replace(old, new)
    if isinstance(value, dict):
        return {k: _rewritten(v, old, new) for k, v in value.items()}
    if isinstance(value, list):
        return [_rewritten(v, old, new) for v in value]
    return value


CONVERSATION = {
    "message",
    "reasoning",
    "function_call",
    "function_call_output",
    "custom_tool_call",
    "custom_tool_call_output",
    "local_shell_call",
    "web_search_call",
}
"""The `response_item` kinds that are what was said and done. A package is a file from someone else, so what it can set
in Codex is limited to these: not the session's policy (`turn_context`: approvals, sandbox, permissions), not its system
prompt (`base_instructions`), and not developer or system messages, which carry the rules Codex runs under."""


EVENT_ITEMS = {"UserMessage", "AgentMessage", "Reasoning", "CommandExecution"}


def _item_ok(item: Any) -> bool:
    """A response item that is conversation: a user or assistant message, or one of the call and reasoning kinds."""
    if not isinstance(item, dict):
        return False
    what = item.get("type")
    if what == "message":
        return item.get("role") in ("user", "assistant")
    return what in CONVERSATION


def _kept(data: dict[str, Any]) -> dict[str, Any] | None:
    """The record as it may be written, or None. A `compacted` record keeps only its summary and the history it
    replaced, and that history is filtered like the rest: it is where developer messages would hide."""
    kind, payload = data.get("type"), data.get("payload")
    if not isinstance(payload, dict):
        return None
    if kind == "response_item":
        return data if _item_ok(payload) else None
    if kind == "event_msg":
        item = payload.get("item")
        ok = payload.get("type") == "item_completed" and isinstance(item, dict) and item.get("type") in EVENT_ITEMS
        return data if ok else None
    if kind == "compacted":
        history = payload.get("replacement_history")
        clean: dict[str, Any] = {}
        if isinstance(payload.get("message"), str):
            clean["message"] = payload["message"]
        if isinstance(history, list):
            clean["replacement_history"] = [h for h in history if _item_ok(h)]
        return {**data, "payload": clean}
    return None


def _meta(source: dict[str, Any], new_id: str, cwd: str, version: str) -> dict[str, Any]:
    """The session's first record, made here from the local folder and Codex version. Only the model provider is taken
    from the package. The session starts now, whenever the original did: it is new in this Codex, so it is listed first
    and its time is the time it was added. The messages keep their own times (they are history)."""
    found = source.get("payload")
    payload: dict[str, Any] = found if isinstance(found, dict) else {}
    stamp = _stamp(datetime.now(UTC))
    return {
        "ordinal": 0,
        "timestamp": stamp,
        "type": "session_meta",
        "payload": {
            "id": new_id,
            "session_id": new_id,
            "timestamp": stamp,
            "cwd": cwd,
            "originator": "codex-tui",
            "source": "cli",
            "thread_source": "user",
            "cli_version": version,
            "model_provider": payload.get("model_provider")
            if isinstance(payload.get("model_provider"), str)
            else "openai",
        },
    }


def _text_of(record: dict[str, Any], *, written_here: bool) -> tuple[str, str] | None:
    """The role and text of a message Codex shows as said or typed, or None for anything else. In a rollout from Codex
    its own notes under the user's role (environment, AGENTS.md) are not shown; what this module wrote is all said."""
    payload = record.get("payload", {})
    if written_here:
        if payload.get("role") not in ("user", "assistant"):
            return None
        role = payload["role"]
        text = "\n\n".join(b.get("text", "") for b in payload.get("content", []))
        return (role, text) if text.strip() else None
    turn = rollout.blocks_of(record)
    if turn is None or turn[0] not in ("user", "assistant"):
        return None
    text = "\n\n".join(b.text for b in turn[1] if isinstance(b, TextBlock))
    return (turn[0], text) if text.strip() else None


HIDDEN = "_hidden"
"""A key `with_turns` reads and removes: the record is a message only the model reads."""


def _event(when: str, kind: str, **fields: Any) -> dict[str, Any]:
    return {"timestamp": when, "type": "event_msg", "payload": {"type": kind, **fields}}


def _seconds(stamp: object) -> int:
    parsed = parse_time(stamp)
    return int((parsed or datetime.now(UTC)).timestamp())


def with_turns(records: list[dict[str, Any]], *, written_here: bool = False) -> list[dict[str, Any]]:
    """`records` (the `session_meta` first) with the events Codex builds a legacy rollout's turns from. Each thing the
    user typed opens a turn and each reply is said in it; a turn closes when the next one opens and at the end. The
    other records (calls, reasoning, the rest) stay where they are, inside the turn that was open. A record marked
    `HIDDEN` is a message only the model reads (a tool call told as text, what it printed): it is written in place and
    gets no event, so Codex keeps it out of the conversation it shows and still sends it to the model."""
    out: list[dict[str, Any]] = [records[0]]
    turn: str | None = None
    last_said: str | None = None
    when = records[0].get("timestamp", "")

    def close() -> None:
        nonlocal turn, last_said
        if turn is not None:
            end = _seconds(when)
            out.append(
                _event(
                    when,
                    "task_complete",
                    turn_id=turn,
                    root_turn_id=turn,
                    last_agent_message=last_said,
                    completed_at=end,
                )
            )
        turn, last_said = None, None

    def open_turn() -> None:
        nonlocal turn
        turn = uuid7()
        out.append(_event(when, "task_started", turn_id=turn, root_turn_id=turn, started_at=_seconds(when)))

    for record in records[1:]:
        when = record.get("timestamp", when)
        # only a record this module built may be hidden: a package is a file from someone else, and a marker in it must
        # not keep a message the model reads off the screen
        hidden = bool(record.pop(HIDDEN, False)) and written_here
        is_message = record.get("type") == "response_item" and record.get("payload", {}).get("type") == "message"
        said = _text_of(record, written_here=written_here) if is_message and not hidden else None
        if said is not None and said[0] == "user":
            close()
        if said is not None and turn is None:
            open_turn()
        out.append(record)
        if said is None:
            continue
        if said[0] == "user":
            out.append(_event(when, "user_message", message=said[1], images=[], local_images=[], text_elements=[]))
        else:
            last_said = said[1]
            out.append(_event(when, "agent_message", message=said[1], phase="final_answer"))
    close()
    return out


def _numbered(lines: list[dict[str, Any]]) -> bytes:
    for number, line in enumerate(lines):
        line["ordinal"] = number
    return "".join(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n" for d in lines).encode()


def rebuild(session: UIRSession, new_id: str, *, cwd: str, version: str, closing_note: str | None = None) -> Imported:
    """The rollout text for `session` under `new_id`."""
    if session.source.agent == "codex":
        records = native_records(session)
        if not records:
            raise CannotImport("The package holds none of the records Codex wrote, so there is nothing to rebuild.")
        old = session.source.native_id
        first = next((r.data for r in records if r.data.get("type") == "session_meta"), {})
        kept = [_rewritten(safe, old, new_id) for r in records if (safe := _kept(r.data)) is not None]
        rolled = with_turns([_meta(first, new_id, cwd, version), *kept])
        dropped = len(records) - len(kept) - (1 if first else 0)
        notes = (
            [f"{dropped} records that set Codex's rules or system prompt were not taken from the package."]
            if dropped
            else []
        )
        return Imported(content=_numbered(rolled), records=len(rolled), notes=notes)
    turns, report = turns_of(session, target=TARGET, closing_note=closing_note)
    if not turns:
        raise CannotImport("The session has no messages to carry over.")
    now = datetime.now(UTC)
    lines: list[dict[str, Any]] = [
        {
            "ordinal": 0,
            "timestamp": _stamp(now),
            "type": "session_meta",
            "payload": {
                "id": new_id,
                "session_id": new_id,
                "timestamp": _stamp(now),
                "cwd": cwd,
                "originator": "codex-tui",
                "source": "cli",
                "thread_source": "user",
                "cli_version": version,
                "model_provider": "openai",
            },
        }
    ]
    for turn in turns:
        kind = "output_text" if turn.role == "assistant" else "input_text"
        # what the person reads and what only the model reads are separate messages: the second kind gets no event,
        # so Codex keeps it out of the conversation it shows (see `with_turns`)
        runs: list[tuple[bool, list[str]]] = []
        for part in turn.parts:
            if not isinstance(part, Text) or not part.text:
                continue
            if runs and runs[-1][0] == part.hidden:
                runs[-1][1].append(part.text)
            else:
                runs.append((part.hidden, [part.text]))
        for hidden, texts in runs:
            record: dict[str, Any] = {
                "ordinal": len(lines),
                "timestamp": _stamp(now),
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": turn.role,
                    "content": [{"type": kind, "text": "\n\n".join(texts)}],
                },
            }
            if hidden:
                record[HIDDEN] = True
            lines.append(record)
    lines = with_turns(lines, written_here=True)
    return Imported(content=_numbered(lines), records=len(lines), notes=report.lines())
