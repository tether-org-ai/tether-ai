"""A session from a package, or from another agent, as an Antigravity conversation (FR-SHR-04, FR-SES-11): its steps,
and the transcript lines that go with them.

What only the model should read is a system message, which it gets and the screen does not show. A tool call arrives as
a call with its result; one of a tool the program does not have keeps its own name, and the model goes on from it.
"""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from tether.adapters.sdk import antigravity_steps as steps
from tether.adapters.sdk.antigravity_history import Record, as_line
from tether.adapters.sdk.antigravity_steps import REPLY, RESULT, SYSTEM, USER, Row
from tether.adapters.sdk.antigravity_transcript import CLOSE, OPEN
from tether.adapters.sdk.forking import ImportRefused
from tether.adapters.sdk.text import parse_time
from tether.domain.tools import shell_command
from tether.domain.transfer import Call, Result, Target, turns_of
from tether.domain.uir import ToolCallBlock, UIRSession

_DID = "[What the assistant did here, from the earlier conversation. The user did not type this.]"
_NO_RESULT = "The earlier conversation has no result for this call."
SHORT, FULL = "transcript.jsonl", "transcript_full.jsonl"


def _read_file(given: dict[str, Any]) -> dict[str, Any]:
    first, count = given.get("offset"), given.get("limit")
    lines: dict[str, Any] = {}
    if isinstance(first, int) and first > 0:
        lines["StartLine"] = first
    if isinstance(count, int) and count > 0:
        lines["EndLine"] = lines.get("StartLine", 1) + count - 1
    return {"Path": given["file_path"], **lines}


def own_call(call: ToolCallBlock) -> tuple[str, dict[str, Any]]:
    """Claude Code's tools that both programs have too, under their names there. Any other keeps its own."""
    command = shell_command(call)
    if command is not None:
        return "run_command", {"CommandLine": command}
    given = call.input
    if call.name == "Read" and isinstance(given.get("file_path"), str):
        return "read_file", _read_file(given)
    if call.name == "Write" and isinstance(given.get("file_path"), str) and isinstance(given.get("content"), str):
        return "write_file", {"Path": given["file_path"], "Content": given["content"], "Overwrite": True}
    return call.name or "tool", given


TARGET = Target(hides_context=True, own_call=own_call)
ANTIGRAVITY = Target(hides_context=True, own_call=lambda call: (call.name or "tool", call.input))
"""From an Antigravity conversation every call is one of its own."""


@dataclass(frozen=True)
class Imported:
    rows: list[Row]
    transcripts: dict[str, bytes]
    notes: list[str]


def _clock(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _short(record: Record) -> Record:
    """A line as the shorter transcript has it: there each argument is JSON of its own."""
    calls = record.get("tool_calls")
    if not calls:
        return record
    given = [{**c, "args": {k: json.dumps(v, ensure_ascii=False) for k, v in c["args"].items()}} for c in calls]
    return {**record, "tool_calls": given}


@dataclass
class _Builder:
    model: str | None
    at: int
    rows: list[Row] = field(default_factory=list)
    lines: list[Record] = field(default_factory=list)
    text: str = ""
    """What the open reply says."""
    calls: list[Call] = field(default_factory=list)
    """The calls of the open reply."""
    results: dict[str, Result] = field(default_factory=dict)
    hidden: list[str] = field(default_factory=list)

    def _add(self, kind: int, body: bytes, call: bytes | None = None, **line: Any) -> None:
        self.rows.append(steps.step(kind, body, self.at, call))
        source, name = {
            USER: ("USER_EXPLICIT", "USER_INPUT"),
            REPLY: ("MODEL", "PLANNER_RESPONSE"),
            SYSTEM: ("SYSTEM", "SYSTEM_MESSAGE"),
            RESULT: ("MODEL", "GENERIC"),
        }[kind]
        head = {"step_index": len(self.lines), "source": source, "type": name, "status": "DONE"}
        self.lines.append({**head, "created_at": _clock(self.at), **line})

    def _close_reply(self) -> None:
        """Write the open reply, then a result for each of its calls in their order: a result names no call in the
        transcript, and the model is given no call without one."""
        if self.text or self.calls:
            asked = [(7, steps.call_field(c.call_id, c.name, c.input)) for c in self.calls]
            said = self.text or None
            line: Record = {"model": self.model} if self.model else {}
            if said:
                line["content"] = said
            if self.calls:
                line["tool_calls"] = [{"name": c.name, "args": c.input} for c in self.calls]
            self._add(REPLY, steps.message((1, said), *asked, (8, said), (12, 2)), **line)
        for call in self.calls:
            got = self.results.get(call.call_id) or Result(call.call_id, _NO_RESULT, is_error=True)
            field_of = steps.call_field(call.call_id, call.name, call.input)
            failed = {"status": "ERROR"} if got.is_error else {}
            self._add(RESULT, steps.result(call.input, got.text), field_of, **failed, content=got.text)
        self.text, self.calls, self.results = "", [], {}

    def flush(self) -> None:
        self._close_reply()
        if self.hidden:
            text = "\n\n".join([_DID, *self.hidden])
            shown = steps.message((1, "Earlier conversation"), (4, 1), (10, steps.message((1, text))))
            self._add(SYSTEM, steps.message((1, text), (2, shown)), content=text)
        self.hidden = []

    def ask(self, text: str) -> None:
        self.flush()
        body = steps.message((2, text), (3, steps.message((1, text))))
        self._add(USER, body, content=f"{OPEN}\n{text}\n{CLOSE}")

    def say(self, text: str) -> None:
        self.flush()
        self.text = text

    def call(self, call: Call) -> None:
        if self.hidden or self.results:  # what is asked after a result is the next reply
            self.flush()
        self.calls.append(call)

    def hide(self, text: str) -> None:
        self._close_reply()
        self.hidden.append(text)


def rebuild(session: UIRSession, now: int, closing_note: str | None = None) -> Imported:
    ours = session.source.agent in ("antigravity", "antigravity-cli")
    turns, report = turns_of(session, target=ANTIGRAVITY if ours else TARGET, closing_note=closing_note)
    if not turns:
        raise ImportRefused("The session has no messages to carry over.")
    model = next((m.model for m in reversed(session.messages) if m.model), None)
    built = _Builder(model, 0)
    for turn in turns:
        when = parse_time(turn.timestamp) if turn.timestamp else None
        at = max(built.at, int(when.timestamp() * 1000)) if when else built.at or now
        for part in turn.parts:
            if isinstance(part, Result):
                built.results[part.call_id] = part
                continue
            if at != built.at and not isinstance(part, Call):
                built.flush()  # what is still open is from before
            built.at = at
            if isinstance(part, Call):
                built.call(part)
            elif not part.text:
                continue
            elif part.hidden:
                built.hide(part.text)
            elif turn.role == "assistant":
                built.say(part.text)
            else:
                built.ask(part.text)
    built.flush()
    return Imported(
        built.rows,
        {
            FULL: b"".join(map(as_line, built.lines)),
            SHORT: b"".join(as_line(_short(line)) for line in built.lines),
        },
        report.lines(),
    )
