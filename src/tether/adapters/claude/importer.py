"""Write a session from a package into Claude Code, as a new transcript (FR-SHR-04).

From the same agent the package holds every native record with its line in the file, so the transcript is rebuilt from
them: the same bytes of meaning, in the same order, under a new session id. Nothing is rebuilt from the generic form,
so signed thinking blocks and records Tether.ai does not read come through as they were."""

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from tether.domain.tools import shell_command
from tether.domain.transfer import Call, Target, Text, turns_of
from tether.domain.uir import RawRecord, ToolCallBlock, UIRSession

FORMAT = "claude-jsonl"
_UNSAFE = re.compile(r"[^A-Za-z0-9]")


def _own_call(call: ToolCallBlock) -> tuple[str, dict[str, Any]] | None:
    command = shell_command(call)
    return None if command is None else ("Bash", {"command": command, "description": "Run a shell command"})


TARGET = Target(own_call=_own_call)
"""Claude Code runs a shell command again as `Bash`, and has no way to hide what the assistant said."""


class CannotImport(ValueError):
    """The package holds nothing this agent can be given. The message says why, for a person."""


@dataclass(frozen=True)
class Imported:
    content: bytes
    records: int
    notes: list[str] = field(default_factory=list)


def project_folder_name(cwd: str) -> str:
    """How Claude Code names a project's folder under `projects/`: every character that is not a letter or a digit
    becomes a dash."""
    return _UNSAFE.sub("-", cwd)


# What a package may write into a Claude Code transcript: the conversation and its titles. Attachments (they carry
# allowed tools, hook output, instructions), `system` records, permission modes and anything else are not taken from a
# file someone else made, the same way the Codex import writes only conversation records.
KEPT_TYPES = frozenset({"user", "assistant", "summary", "custom-title", "ai-title", "agent-name", "last-prompt"})


def is_conversation(data: dict[str, Any]) -> bool:
    kind = data.get("type")
    if kind == "system":
        return data.get("subtype") == "compact_boundary"  # the line that says where a compaction happened
    return kind in KEPT_TYPES


def native_records(session: UIRSession) -> list[RawRecord]:
    """Every Claude record the package kept, in the order they were in the file."""
    found = [m.native for m in session.messages if m.native is not None]
    found += session.passthrough
    records = [r for r in found if r.format == FORMAT and isinstance(r.data, dict)]
    return sorted(records, key=lambda r: (r.line is None, r.line or 0))


def rebuild(
    session: UIRSession,
    new_id: str,
    title: str | None,
    *,
    cwd: str = "",
    version: str = "2.1.339",
    closing_note: str | None = None,
) -> Imported:
    """The transcript text for `session` under `new_id`. From Claude Code itself every native record comes back in file
    order; from another agent the conversation is written as new records (FR-SES-11). Raises `CannotImport` when there
    is nothing to write."""
    if session.source.agent != "claude":
        return from_other_agent(
            session, new_id, title, cwd=cwd or session.cwd or "", version=version, closing_note=closing_note
        )
    records = native_records(session)
    if not records:
        raise CannotImport("The package holds none of the records Claude Code wrote, so there is nothing to rebuild.")
    data = [r.data for r in records]
    dropped = {str(d["uuid"]) for d in data if isinstance(d.get("uuid"), str) and not is_conversation(d)}
    parent_of = {str(d["uuid"]): d.get("parentUuid") for d in data if isinstance(d.get("uuid"), str)}

    def nearestis_conversation(uuid: object) -> object:
        seen: set[object] = set()
        while uuid in dropped and uuid not in seen:
            seen.add(uuid)
            uuid = parent_of.get(uuid)
        return uuid

    lines: list[dict[str, Any]] = []
    for original in data:
        if not is_conversation(original):
            continue
        line = {k: v for k, v in original.items() if k != "permissionMode"}
        if "sessionId" in line:
            line["sessionId"] = new_id
        for key in ("parentUuid", "logicalParentUuid"):
            if line.get(key) in dropped:
                line[key] = nearestis_conversation(line[key])
        lines.append(line)
    if not lines:
        raise CannotImport("The package holds no conversation Claude Code wrote, so there is nothing to rebuild.")
    lines.append(_sent(lines, new_id, cwd, version))
    if title:
        lines.append({"type": "custom-title", "customTitle": title, "sessionId": new_id})
    text = "".join(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n" for d in lines)
    return Imported(content=text.encode(), records=len(lines))


def _sent(lines: list[dict[str, Any]], new_id: str, cwd: str, version: str) -> dict[str, Any]:
    """The last record of a transcript made here: the time it was added. Claude Code lists a session by its newest
    record, and the messages keep the times they were written at (they are history), so a session sent from elsewhere
    would sit far down the list. This is the record Claude Code itself ends a turn with (`turn_duration`), which it
    reads and shows nothing for."""
    last: dict[str, Any] = next((d for d in reversed(lines) if isinstance(d.get("uuid"), str)), {})
    return {
        "parentUuid": last.get("uuid"),
        "isSidechain": False,
        "type": "system",
        "subtype": "turn_duration",
        "durationMs": 0,
        "messageCount": len(lines),
        "timestamp": _iso(datetime.now(UTC)),
        "uuid": str(uuid4()),
        "isMeta": False,
        "userType": "external",
        "cwd": last.get("cwd") or cwd,
        "sessionId": new_id,
        "version": last.get("version") or version,
    }


def _iso(when: datetime) -> str:
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{when.microsecond // 1000:03d}Z"


def transcript_path(root: Path, cwd: str, new_id: str) -> Path:
    return root / "projects" / project_folder_name(cwd) / f"{new_id}.jsonl"


def _stamp(index: int, given: str | None, base: datetime) -> str:
    return _iso(datetime.fromisoformat(given) if given else base + timedelta(seconds=index))


def from_other_agent(
    session: UIRSession, new_id: str, title: str | None, *, cwd: str, version: str, closing_note: str | None = None
) -> Imported:
    """Claude Code records for a conversation another agent had: user and assistant records in one chain. A shell call
    Claude Code can run again stays a `Bash` call with its result; everything else is assistant text (domain/transfer),
    which Claude Code cannot hide."""
    turns, report = turns_of(session, target=TARGET, closing_note=closing_note)
    if not turns:
        raise CannotImport("The session has no messages to carry over.")
    base = session.created_at
    lines: list[dict[str, Any]] = []
    parent: str | None = None
    for index, turn in enumerate(turns):
        uuid = str(uuid4())
        blocks: list[dict[str, Any]] = []
        for part in turn.parts:
            if isinstance(part, Text):
                blocks.append({"type": "text", "text": part.text})
            elif isinstance(part, Call):
                blocks.append({"type": "tool_use", "id": part.call_id, "name": part.name, "input": part.input})
            else:
                blocks.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": part.call_id,
                        "content": part.text,
                        "is_error": part.is_error,
                    }
                )
        record: dict[str, Any] = {
            "parentUuid": parent,
            "isSidechain": False,
            "userType": "external",
            "cwd": cwd,
            "sessionId": new_id,
            "version": version,
            "type": turn.role,
            "uuid": uuid,
            "timestamp": _stamp(index, turn.timestamp, base),
        }
        if turn.role == "user":
            only_text = len(blocks) == 1 and blocks[0]["type"] == "text"
            record["message"] = {"role": "user", "content": blocks[0]["text"] if only_text else blocks}
        else:
            record["message"] = {
                "id": f"msg_{uuid4().hex[:24]}",
                "type": "message",
                "role": "assistant",
                "model": "<synthetic>",
                "content": blocks,
                "stop_reason": "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 0, "output_tokens": 0},
            }
        lines.append(record)
        parent = uuid
    lines.append(_sent(lines, new_id, cwd, version))
    if title:
        lines.append({"type": "custom-title", "customTitle": title, "sessionId": new_id})
    text = "".join(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n" for d in lines)
    return Imported(content=text.encode(), records=len(lines), notes=report.lines())
