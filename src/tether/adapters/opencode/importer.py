"""A session from a package, or from another agent, as OpenCode's messages (FR-SHR-04, FR-SES-11).

From OpenCode itself the records come back in their order under new ids. A package is a file from someone else, so only
the conversation is taken from it: no `system` record (the rules OpenCode gave the model), and a note that only the
model would read is given a line the person sees.

From another agent the prompts and replies are messages. A tool call that OpenCode has a tool for stays a call with its
result; what the assistant did otherwise is a `synthetic` message without a description, which OpenCode sends to the
model and does not show.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from tether.adapters.opencode.messages import FORMAT
from tether.adapters.opencode.writing import NewMessage, message_id
from tether.adapters.sdk.text import parse_time
from tether.domain.tools import shell_command
from tether.domain.transfer import Call, Result, Target, turns_of
from tether.domain.uir import RawRecord, ToolCallBlock, UIRSession

CONVERSATION = frozenset({"user", "assistant", "synthetic", "compaction", "idle", "model-switched"})
SAID = frozenset({"user", "assistant", "synthetic", "compaction"})
PROVIDERS = {"claude": "anthropic", "codex": "openai"}
"""What OpenCode calls the company behind an agent's models."""
NOTE = "Carried over from the shared session"
_DID = "[What the assistant did here, from the earlier conversation. The user did not type this.]"

_FILE_TOOLS: dict[str, tuple[str, dict[str, str]]] = {
    "Read": ("read", {"file_path": "path", "offset": "offset", "limit": "limit"}),
    "Edit": (
        "edit",
        {"file_path": "path", "old_string": "oldString", "new_string": "newString", "replace_all": "replaceAll"},
    ),
    "Write": ("write", {"file_path": "path", "content": "content"}),
    "Grep": ("grep", {"pattern": "pattern", "path": "path", "glob": "include"}),
    "Glob": ("glob", {"pattern": "pattern", "path": "path"}),
}
"""Claude Code's tools that OpenCode has too, and what each argument is called there."""
_NEEDED = {
    "read": {"path"},
    "edit": {"path", "oldString", "newString"},
    "write": {"path", "content"},
    "grep": {"pattern"},
    "glob": {"pattern"},
}


def own_call(call: ToolCallBlock) -> tuple[str, dict[str, Any]] | None:
    command = shell_command(call)
    if command is not None:
        return "shell", {"command": command}
    if call.name not in _FILE_TOOLS:
        return None
    name, arguments = _FILE_TOOLS[call.name]
    given = {arguments[k]: v for k, v in call.input.items() if k in arguments}
    return (name, given) if given.keys() >= _NEEDED[name] else None


TARGET = Target(hides_context=True, own_call=own_call)


class CannotImport(ValueError):
    """There is nothing OpenCode can be given from this session. The message says why, for a person."""


@dataclass(frozen=True)
class Imported:
    messages: list[NewMessage]
    ids: list[str]
    notes: list[str] = field(default_factory=list)


def new_ids(messages: Sequence[NewMessage]) -> list[str]:
    return [message_id(m.created, number) for number, m in enumerate(messages, 1)]


def renamed(value: Any, names: dict[str, str]) -> Any:
    """`value` with every text that is exactly the id of a message replaced: a compaction names the ones it kept."""
    if isinstance(value, str):
        return names.get(value, value)
    if isinstance(value, dict):
        return {k: renamed(v, names) for k, v in value.items()}
    return [renamed(v, names) for v in value] if isinstance(value, list) else value


def native_records(session: UIRSession) -> list[RawRecord]:
    """Every OpenCode record the session holds, in the order they had."""
    found = [m.native for m in session.messages if m.native is not None] + session.passthrough
    return sorted(
        (r for r in found if r.format == FORMAT and isinstance(r.data, dict)),
        key=lambda r: (r.line is None, r.line or 0),
    )


def _whole(kind: object, data: dict[str, Any]) -> bool:
    """Whether a record has what OpenCode needs to show it: one it can't read would keep the session from opening."""
    if kind not in CONVERSATION:
        return False
    time = data.get("time")
    if not isinstance(time, dict) or not isinstance(time.get("created"), int):
        return False
    if kind in ("user", "synthetic"):
        return isinstance(data.get("text"), str)
    if kind == "assistant":
        return isinstance(data.get("content"), list) and isinstance(data.get("model"), dict)
    return True


def _from_records(records: list[RawRecord]) -> Imported:
    messages: list[NewMessage] = []
    names: list[str] = []
    left = files = 0
    for record in records:
        kind, data = record.data.get("type"), record.data.get("data")
        if not isinstance(data, dict) or not _whole(kind, data):
            left += 1
            continue
        data = dict(data)
        if kind == "synthetic" and not data.get("description"):
            data["description"] = NOTE
        if isinstance(data.get("files"), list):
            kept = [f for f in data["files"] if isinstance(f, dict) and isinstance(f.get("data"), str)]
            files += len(data["files"]) - len(kept)
            data["files"] = kept
        messages.append(NewMessage(str(kind), data["time"]["created"], data))
        names.append(str(record.data.get("id", "")))
    if not any(m.type in SAID for m in messages):
        raise CannotImport("The package holds no conversation OpenCode wrote, so there is nothing to add.")
    ids = new_ids(messages)
    of_old = {old: new for old, new in zip(names, ids, strict=True) if old}
    notes = []
    if left:
        notes.append(f"{left} record{'s' if left > 1 else ''} that are not part of the conversation were left out.")
    if files:
        notes.append(f"{files} attached file{'s' if files > 1 else ''} left out: only pictures are in a package.")
    return Imported([NewMessage(m.type, m.created, renamed(m.data, of_old)) for m in messages], ids, notes)


@dataclass
class _Builder:
    """The messages of a conversation that another agent had."""

    model: dict[str, str]
    messages: list[NewMessage] = field(default_factory=list)
    content: list[dict[str, Any]] = field(default_factory=list)
    calls: dict[str, dict[str, Any]] = field(default_factory=dict)
    hidden: list[str] = field(default_factory=list)
    at: int = 0

    def _add(self, kind: str, **data: Any) -> None:
        self.messages.append(NewMessage(kind, self.at, {"time": {"created": self.at}, **data}))

    def end_hidden(self) -> None:
        if self.hidden:
            self._add("synthetic", text="\n\n".join([_DID, *self.hidden]))
        self.hidden = []

    def end_reply(self) -> None:
        if self.content:
            self._add(
                "assistant",
                agent="build",
                model=self.model,
                content=self.content,
                finish="tool-calls" if any(p["type"] == "tool" for p in self.content) else "stop",
                cost=0,
                tokens={"input": 0, "output": 0, "reasoning": 0, "cache": {"read": 0, "write": 0}},
            )
            self.messages[-1].data["time"]["completed"] = self.at
        self.content = []

    def end_turn(self) -> None:
        self.end_reply()
        self.end_hidden()
        if self.messages and self.messages[-1].type not in ("user", "idle"):
            self._add("idle", outcome="succeeded")

    def say(self, text: str) -> None:
        self.end_hidden()
        if any(part["type"] == "tool" for part in self.content):
            self.end_reply()  # what is said after a call is the next reply
        self.content.append({"type": "text", "text": text})

    def call(self, call: Call) -> None:
        self.end_hidden()
        part = {
            "type": "tool",
            "id": call.call_id,
            "name": call.name,
            "executed": False,
            "state": {
                "status": "error",
                "input": call.input,
                "error": {"type": "tool.execution", "message": "The earlier conversation has no result for this call."},
            },
            "time": {"created": self.at, "ran": self.at, "completed": self.at},
        }
        self.content.append(part)
        self.calls[call.call_id] = part

    def result(self, result: Result) -> None:
        part = self.calls.get(result.call_id)
        if part is None:
            return
        given = part["state"]["input"]
        if result.is_error:
            error = {"type": "tool.execution", "message": result.text}
            part["state"] = {"status": "error", "input": given, "error": error}
        else:
            content = [{"type": "text", "text": result.text}]
            part["state"] = {"status": "completed", "input": given, "content": content, "metadata": {}}


def _from_other_agent(session: UIRSession, now: int, closing_note: str | None) -> Imported:
    turns, report = turns_of(session, target=TARGET, closing_note=closing_note)
    if not turns:
        raise CannotImport("The session has no messages to carry over.")
    agent = session.source.agent
    used = next((m.model for m in reversed(session.messages) if m.model), None)
    built = _Builder({"id": used or agent, "providerID": PROVIDERS.get(agent, agent)})
    for turn in turns:
        when = parse_time(turn.timestamp) if turn.timestamp else None
        built.at = max(built.at, int(when.timestamp() * 1000)) if when else built.at or now
        for part in turn.parts:
            if isinstance(part, Call):
                built.call(part)
            elif isinstance(part, Result):
                built.result(part)
            elif not part.text:
                continue
            elif part.hidden:
                built.end_reply()
                built.hidden.append(part.text)
            elif turn.role == "assistant":
                built.say(part.text)
            else:
                built.end_turn()
                built._add("user", text=part.text, files=[])
    built.end_turn()
    return Imported(built.messages, new_ids(built.messages), report.lines())


def rebuild(session: UIRSession, now: int, closing_note: str | None = None) -> Imported:
    records = native_records(session) if session.source.agent == "opencode" else []
    if not records and session.messages:
        return _from_other_agent(session, now, closing_note)
    built = _from_records(records)
    if closing_note is None:
        return built
    end = _Builder({"id": "tether", "providerID": "tether"}, at=max(now, built.messages[-1].created))
    end.say(closing_note)
    end.end_turn()
    return Imported([*built.messages, *end.messages], [*built.ids, *new_ids(end.messages)], built.notes)
