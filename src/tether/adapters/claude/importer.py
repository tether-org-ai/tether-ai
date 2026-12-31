"""Write a session from a package into Claude Code, as a new transcript (FR-SHR-04).

From the same agent the package holds every native record with its line in the file, so the transcript is rebuilt from
them: the same bytes of meaning, in the same order, under a new session id. Nothing is rebuilt from the generic form,
so signed thinking blocks and records Tether.ai does not read come through as they were."""

import json
import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from tether.domain.tools import shell_command
from tether.domain.transfer import Call, Result, Target, Text, turns_of
from tether.domain.uir import RawRecord, ToolCallBlock, UIRSession

FORMAT = "claude-jsonl"
_UNSAFE = re.compile(r"[^A-Za-z0-9]")
_UNSAFE_NAME = re.compile(r"[^A-Za-z0-9_-]")
"""What the API refuses in the name and the id of a call."""


_NO_RESULT = "The earlier conversation has no result for this call."
_CONTEXT = "earlier_context"
"""The call whose result is a note only the model should read. A result is data to the model, not a request: a note in a
session someone shared must not speak as the user, as a record marked `isMeta` would."""
_FAILED = "The call failed and printed nothing."
"""The API refuses a failed result that has no content."""
_PATH = ("file_path", "filePath", "path", "Path", "target_file")
_FILE_TOOLS: dict[str, tuple[str, dict[str, tuple[str, ...]], set[str]]] = {
    "Read": (
        "read|readfile",
        {"file_path": _PATH, "offset": ("offset", "StartLine"), "limit": ("limit",)},
        {"file_path"},
    ),
    "Write": (
        "write|writefile",
        {"file_path": _PATH, "content": ("content", "contents", "Content")},
        {"file_path", "content"},
    ),
    "Edit": (
        "edit|strreplace|searchreplace",
        {
            "file_path": _PATH,
            "old_string": ("old_string", "oldString"),
            "new_string": ("new_string", "newString"),
            "replace_all": ("replace_all", "replaceAll"),
        },
        {"file_path", "old_string", "new_string"},
    ),
    "Grep": (
        "grep",
        {"pattern": ("pattern",), "path": ("path",), "glob": ("glob", "include")},
        {"pattern"},
    ),
    "Glob": (
        "glob",
        {"pattern": ("pattern", "glob_pattern"), "path": ("path", "target_directory")},
        {"pattern"},
    ),
    "WebSearch": ("websearch|searchweb", {"query": ("query",)}, {"query"}),
}
"""Claude Code's tools that other agents have too: their names there (without case and separators), what each argument
may be called, and which are needed."""


def own_call(call: ToolCallBlock) -> tuple[str, dict[str, Any]]:
    """The call as one of Claude Code's tools, or under its own name when it has no tool like it. Claude Code sends the
    model a call to a tool it does not have as it is, and never shows it as something that was said."""
    command = shell_command(call)
    if command is not None:
        return "Bash", {"command": command, "description": "Run a shell command"}
    plain = re.sub(r"[^a-z]", "", call.name.lower())
    for name, (names, arguments, needed) in _FILE_TOOLS.items():
        if plain not in names.split("|"):
            continue
        given = {
            argument: next(call.input[key] for key in keys if key in call.input)
            for argument, keys in arguments.items()
            if any(key in call.input for key in keys)
        }
        last = call.input.get("EndLine")
        first = given.get("offset", 1)
        if name == "Read" and isinstance(last, int) and isinstance(first, int) and last >= first:
            given["limit"] = last - first + 1
        if given.keys() >= needed:
            return name, given
    return _UNSAFE_NAME.sub("_", call.name)[:64] or "tool", call.input


TARGET = Target(hides_context=True, own_call=own_call)
"""Claude Code shows a call folded, or not at all, and sends the model the call and its result."""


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
    """Claude Code records for a conversation another agent had: user and assistant records in one chain. Every tool
    call is a call with its result right after it, as the API wants them, and what only the model should read is the
    result of a call too."""
    turns, report = turns_of(session, target=TARGET, closing_note=closing_note)
    if not turns:
        raise CannotImport("The session has no messages to carry over.")
    if len(turns) > 1 and all(isinstance(p, Text) and p.hidden for p in turns[0].parts):
        turns[:2] = turns[1::-1]  # a conversation starts with what the person said
    lines: list[dict[str, Any]] = []
    common = {"isSidechain": False, "userType": "external", "cwd": cwd, "sessionId": new_id, "version": version}

    def add(role: str, content: str | list[dict[str, Any]], stamp: str | None) -> None:
        message: dict[str, Any] = {"role": role, "content": content}
        if role == "assistant":
            asks = any(isinstance(b, dict) and b["type"] == "tool_use" for b in content)
            message = {
                "id": f"msg_{uuid4().hex[:24]}",
                "type": "message",
                "role": role,
                "model": "<synthetic>",
                "content": content,
                "stop_reason": "tool_use" if asks else "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 0, "output_tokens": 0},
            }
        lines.append(
            {
                "parentUuid": lines[-1]["uuid"] if lines else None,
                **common,
                "type": role,
                "uuid": str(uuid4()),
                "timestamp": _stamp(len(lines), stamp, session.created_at),
                "message": message,
            }
        )

    results: dict[str, deque[tuple[Result, str | None]]] = defaultdict(deque)
    for turn in turns:
        for part in turn.parts:
            if isinstance(part, Result):
                results[part.call_id].append((part, turn.timestamp))
    used: set[str] = set()
    said: list[dict[str, Any]] = []
    answers: list[dict[str, Any]] = []

    def ask(name: str, given: dict[str, Any], call_id: str, result: Result) -> None:
        if not call_id or call_id in used or _UNSAFE_NAME.search(call_id):
            call_id = f"toolu_{uuid4().hex[:24]}"
        used.add(call_id)
        said.append({"type": "tool_use", "id": call_id, "name": name, "input": given})
        text = result.text or (_FAILED if result.is_error else "")
        answers.append({"type": "tool_result", "tool_use_id": call_id, "content": text, "is_error": result.is_error})

    def flush(asked: str | None, answered: str | None) -> None:
        if said:
            add("assistant", [*said], asked)
        if answers:
            add("user", [*answers], answered or asked)
        said.clear()
        answers.clear()

    for turn in turns:
        answered: str | None = None
        for part in turn.parts:
            if isinstance(part, Call):
                waiting = results[part.call_id]
                result, stamp = waiting.popleft() if waiting else (Result("", _NO_RESULT, is_error=True), None)
                answered = stamp or answered
                ask(part.name, part.input, part.call_id, result)
            elif isinstance(part, Text) and part.text.strip():
                if part.hidden:
                    ask(_CONTEXT, {}, "", Result("", part.text))
                elif turn.role == "user":
                    add("user", part.text, turn.timestamp)
                else:
                    if answers:
                        flush(turn.timestamp, answered)
                    said.append({"type": "text", "text": part.text})
        flush(turn.timestamp, answered)
    lines.append(_sent(lines, new_id, cwd, version))
    if title:
        lines.append({"type": "custom-title", "customTitle": title, "sessionId": new_id})
    text = "".join(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n" for d in lines)
    return Imported(content=text.encode(), records=len(lines), notes=report.lines())
