"""A session from a package, or from another agent, as a Cursor CLI conversation (FR-SHR-04, FR-SES-11).

The prompts and replies are written twice, as the CLI keeps them: as turns, which the person sees, and as messages,
which the model gets. What only the model should read is a message and no turn.
"""

import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tether.adapters.cursor_cli.history import empty_prompt, message_bytes, put
from tether.adapters.sdk import protobuf
from tether.adapters.sdk.protobuf import Field
from tether.adapters.sdk.text import parse_time
from tether.domain.tools import shell_command
from tether.domain.transfer import Call, Result, Target, turns_of
from tether.domain.uir import ToolCallBlock, UIRSession

_DID = "[What the assistant did here, from the earlier conversation. The user did not type this.]"
_NO_RESULT = "The earlier conversation has no result for this call."
_SHELL, _GLOB, _GREP, _READ, _CHANGE = 1, 4, 5, 8, 12
"""The kinds of tool a step names (docs/formats/cursor.md). A step with none shows as a tool without a name."""

_TOOLS: dict[str, tuple[str, dict[str, str], set[str]]] = {
    "Read": ("Read", {"file_path": "path", "offset": "offset", "limit": "limit"}, {"path"}),
    "Edit": (
        "StrReplace",
        {"file_path": "path", "old_string": "old_string", "new_string": "new_string", "replace_all": "replace_all"},
        {"path", "old_string", "new_string"},
    ),
    "Write": ("Write", {"file_path": "path", "content": "contents"}, {"path", "contents"}),
    "Grep": ("Grep", {"pattern": "pattern", "path": "path", "glob": "glob"}, {"pattern"}),
    "Glob": ("Glob", {"pattern": "glob_pattern", "path": "target_directory"}, {"glob_pattern"}),
}
"""Claude Code's tools that the CLI has too: its name there, what each argument is called, and which are needed."""


def own_call(call: ToolCallBlock) -> tuple[str, dict[str, Any]] | None:
    command = shell_command(call)
    if command is not None:
        return "Shell", {"command": command}
    if call.name not in _TOOLS:
        return None
    name, arguments, needed = _TOOLS[call.name]
    given = {arguments[k]: v for k, v in call.input.items() if k in arguments}
    return (name, given) if given.keys() >= needed else None


TARGET = Target(hides_context=True, own_call=own_call)
CURSOR = Target(hides_context=True, own_call=lambda call: (call.name, call.input))
"""From a Cursor conversation every call is one of its own."""


class CannotImport(ValueError):
    """There is nothing the CLI can be given from this session. The message says why, for a person."""


@dataclass(frozen=True)
class Imported:
    root: str
    blobs: dict[str, bytes]
    notes: list[str] = field(default_factory=list)


def _message(*given: tuple[int, int | bytes | str]) -> bytes:
    return protobuf.encode((n, v.encode() if isinstance(v, str) else v) for n, v in given)


def _step_of(name: str, given: dict[str, Any], output: str | None, failed: bool, cwd: str) -> list[Field]:
    """The kind of a tool step with its arguments and result, where the CLI's screen is known to read them."""
    path, command = str(given.get("path") or ""), str(given.get("command") or "")
    if name == "Shell":
        arguments, result = _message((1, command)), _message((1, command), (2, cwd), (5, output or ""))
        kind = _SHELL
    elif name in ("Read", "StrReplace", "Write"):
        arguments, result, kind = _message((1, path)), b"", _READ if name == "Read" else _CHANGE
    elif name == "Grep":
        arguments, result, kind = _message((1, str(given.get("pattern") or "")), (2, path)), b"", _GREP
    elif name == "Glob":
        arguments, result, kind = _message((1, _message((2, str(given.get("glob_pattern") or ""))))), b"", _GLOB
    else:
        return []
    said: list[Field] = [(1, arguments)]
    if failed:
        said.append((2, _message((2, _message((1, output or ""))))))
    elif result:
        said.append((2, _message((1, result))))
    return [(kind, protobuf.encode(said))]


@dataclass
class _Builder:
    cwd: str
    model: str
    at: int
    blobs: dict[str, bytes] = field(default_factory=dict)
    messages: list[bytes] = field(default_factory=list)
    turns: list[bytes] = field(default_factory=list)
    prompt: tuple[bytes, str] | None = None
    """The prompt of the open turn: its blob and message id."""
    steps: list[bytes] = field(default_factory=list)
    content: list[dict[str, Any]] = field(default_factory=list)
    """The parts of the reply the model has not been given yet."""
    calls: dict[str, tuple[str, dict[str, Any], int]] = field(default_factory=dict)
    """Calls without a result: name, arguments and where their step is."""
    results: list[dict[str, Any]] = field(default_factory=list)
    hidden: list[str] = field(default_factory=list)
    request: str = field(default_factory=lambda: str(uuid.uuid4()))

    def _say(self, message: dict[str, Any]) -> None:
        self.messages.append(put(self.blobs, message_bytes(message)))

    def _reply(self) -> None:
        if self.content:
            self._say({"role": "assistant", "content": self.content, "id": f"msg-{uuid.uuid4().hex}"})
        self.content = []

    def _answered(self) -> None:
        for part in self.results:
            self._say({"role": "tool", "id": part["toolCallId"], "content": [part]})
        self.results = []

    def _close_calls(self) -> None:
        for call in list(self.calls):
            self.result(Result(call, _NO_RESULT, is_error=True))

    def end_hidden(self) -> None:
        if self.hidden:
            self._flush()
            text = "\n\n".join([_DID, *self.hidden])
            self.content = [{"type": "text", "text": text}]
            self._reply()
        self.hidden = []

    def _flush(self) -> None:
        self._close_calls()
        self._reply()
        self._answered()

    def end_turn(self) -> None:
        self.end_hidden()
        self._flush()
        if self.prompt or self.steps:
            uid = self.prompt[1] if self.prompt else str(uuid.uuid4())
            inner = [(1, self.prompt[0] if self.prompt else put(self.blobs, empty_prompt(uid)))]
            inner += [(2, step) for step in self.steps]
            timing = _message((1, self.request), (2, 2), (3, self.at), (4, self.at))
            inner += [(3, self.request.encode()), (10, uid.encode()), (17, timing)]
            inner += [(1000, _message((1, uid), (2, self.model)))]
            self.turns.append(put(self.blobs, protobuf.encode([(1, protobuf.encode(inner))])))
        self.prompt, self.steps, self.request = None, [], str(uuid.uuid4())

    def ask(self, text: str) -> None:
        self.end_turn()
        uid = str(uuid.uuid4())
        user = put(self.blobs, _message((1, text), (2, uid), (4, 1), (25, self.at)))
        self.prompt = (user, uid)
        self._say(
            {
                "role": "user",
                "content": [{"type": "text", "text": f"<user_query>\n{text}\n</user_query>"}],
                "providerOptions": {"cursor": {"requestId": self.request}},
            }
        )

    def say(self, text: str) -> None:
        self.end_hidden()
        if self.results:  # what is said after a result is the next reply
            self._flush()
        self.content.append({"type": "text", "text": text})
        said = _message((1, text), (2, self.at), (3, self.at))
        self.steps.append(put(self.blobs, _message((1, said))))

    def _step(self, call: str, name: str, given: dict[str, Any], output: str | None, failed: bool) -> bytes:
        kind = _step_of(name, given, output, failed, self.cwd)
        inside = [*kind, (_CALL_ID, call.encode()), (59, self.at), (60, self.at)]
        return put(self.blobs, protobuf.encode([(2, protobuf.encode(inside))]))

    def call(self, call: Call) -> None:
        self.end_hidden()
        if self.results:
            self._flush()
        part = {"type": "tool-call", "toolCallId": call.call_id, "toolName": call.name, "args": call.input}
        self.content.append(part)
        self.calls[call.call_id] = (call.name, call.input, len(self.steps))
        self.steps.append(self._step(call.call_id, call.name, call.input, None, False))

    def result(self, result: Result) -> None:
        found = self.calls.pop(result.call_id, None)
        if found is None:
            return
        name, given, place = found
        self.steps[place] = self._step(result.call_id, name, given, result.text, result.is_error)
        self._reply()
        self.results.append(
            {"type": "tool-result", "toolCallId": result.call_id, "toolName": name, "result": result.text}
        )


_CALL_ID = 57


def rebuild(session: UIRSession, now: int, cwd: str, closing_note: str | None = None) -> Imported:
    target = CURSOR if session.source.agent in ("cursor", "cursor-cli") else TARGET
    turns, report = turns_of(session, target=target, closing_note=closing_note)
    if not turns:
        raise CannotImport("The session has no messages to carry over.")
    model = next((m.model for m in reversed(session.messages) if m.model), session.source.agent)
    built = _Builder(cwd, model, 0)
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
                built.hidden.append(part.text)
            elif turn.role == "assistant":
                built.say(part.text)
            else:
                built.ask(part.text)
    built.end_turn()
    root: list[Field] = [*((1, m) for m in built.messages), *((8, t) for t in built.turns)]
    root.append((9, Path(cwd).as_uri().encode()))
    return Imported(put(built.blobs, protobuf.encode(root)).hex(), built.blobs, report.lines())
