"""A session as one agent's conversation for another (FR-SES-11, SDD 9.2): the active path, reduced to what both agents
understand, and the report of what did not make it across.

Thinking is signed or encrypted by the agent that wrote it and cannot move; images are left out. A tool call is kept as
a call with its result when the target can run it again, and is otherwise carried as what the assistant did and what
came back, in the assistant's own voice: never as a message from the user, so the target shows only what was typed and
answered. Where the target can keep such content out of the conversation it is marked `hidden` (the model reads it, the
person does not)."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from tether.domain.uir import (
    ImageBlock,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRSession,
)
from tether.domain.uir_rules import active_path

RESULT_LIMIT = 8000
"""A tool output longer than this is cut in its middle when it is carried as text, and the report says so."""

_ADDED = (
    "system-reminder",
    "task-notification",
    "local-command-caveat",
    "local-command-stdout",
    "tools-used-before-summary",
    "side-sessions-event",
    "ide_opened_file",
    "ide_selection",
)


def _tags(*names: str) -> re.Pattern[str]:
    """The opening and closing tags of these names. Attributes have a limit, so that a tag that never ends is cheap."""
    return re.compile(rf"<(/?)({'|'.join(names)})(?:\s[^>]{{0,1000}})?>")


_PASTED = _tags("pasted_content")
_ADDED_BLOCK = _tags(*_ADDED)
_COMMAND_MESSAGE = _tags("command-message")
_COMMAND_NAME = _tags("command-name")
_COMMAND_ARGS = _tags("command-args")
_NESTED = 10
"""How many times text is looked over for blocks that only show once another block is gone."""

_CMD = re.compile(r'\bcmd\s*:\s*("(?:[^"\\]|\\.)*")')
_WORKDIR = re.compile(r'\bworkdir\s*:\s*("(?:[^"\\]|\\.)*")')


@dataclass(frozen=True)
class Text:
    text: str
    hidden: bool = False
    """Assistant context for the model (a tool call, what it printed): not part of the conversation the person reads."""


@dataclass(frozen=True)
class Call:
    call_id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class Result:
    call_id: str
    text: str
    is_error: bool = False


Part = Text | Call | Result


@dataclass(frozen=True)
class Target:
    """What the agent that receives a conversation can do with it. Each adapter that takes sessions has its own."""

    hides_context: bool = False
    """It can keep assistant context out of the conversation it shows, so only the model reads tool output."""
    own_call: Callable[[ToolCallBlock], tuple[str, dict[str, Any]] | None] = lambda _call: None
    """A tool call as one of its own tools (name and input), or None when it has no tool that does the same."""


@dataclass
class Turn:
    role: Literal["user", "assistant"]
    parts: list[Part] = field(default_factory=list)
    timestamp: str | None = None


@dataclass(frozen=True)
class Dropped:
    what: str
    count: int
    note: str


@dataclass
class TransferReport:
    """What a transfer did, in numbers a person can read before they apply it."""

    messages: int = 0
    calls_kept: int = 0
    calls_as_context: int = 0
    notes_as_context: int = 0
    """Notes the agent injected (instructions, summaries): assistant context, not the person's words."""
    hidden: bool = False
    """Whether the target keeps tool content out of the conversation it shows."""
    dropped: list[Dropped] = field(default_factory=list)

    def lines(self) -> list[str]:
        out = [f"{self.messages} messages carried over."]
        if self.calls_kept:
            out.append(f"{self.calls_kept} tool calls kept as calls.")
        if self.calls_as_context and self.hidden:
            out.append(
                f"{self.calls_as_context} tool calls carried as hidden assistant context: the model reads them and "
                "the conversation does not show them."
            )
        elif self.calls_as_context:
            out.append(
                f"{self.calls_as_context} tool calls carried as assistant text, which this agent shows "
                "(it has no way to hide them)."
            )
        if self.notes_as_context and self.hidden:
            out.append(
                f"{self.notes_as_context} notes the agent injected (instructions, summaries) carried as hidden "
                "assistant context: the model reads them and the conversation does not show them."
            )
        elif self.notes_as_context:
            out.append(
                f"{self.notes_as_context} notes the agent injected (instructions, summaries) carried as assistant "
                "text, which this agent shows (it has no way to hide them)."
            )
        out += [f"{d.count} {d.what} left out: {d.note}" for d in self.dropped]
        return out


def exec_command(call: ToolCallBlock) -> dict[str, Any] | None:
    """The shell command inside a Codex `exec` call, when its JavaScript is the plain `tools.exec_command({cmd: ...})`
    shape (docs/formats/codex.md). Anything else is not guessed at."""
    script = call.input.get("input")
    if call.name != "exec" or not isinstance(script, str):
        return None
    found = _CMD.search(script)
    if found is None:
        return None
    try:
        command = json.loads(found.group(1))
    except ValueError:
        return None
    if not isinstance(command, str):
        return None
    return {"command": command, "description": "Run a shell command"}


def _replace_blocks(
    text: str,
    pattern: re.Pattern[str],
    replace: Callable[[str], str],
    *,
    trim: Literal["before", "after"] | None = None,
) -> tuple[str, int]:
    """`text` with each `<name>body</name>` as `replace(body)`, and how many there were. `trim` drops the white space on
    that side of it. A block ends at the first closing tag of its name; a tag without one stays.

    It is one pass over the tags: a lazy pattern would look through the rest of the text again from every tag that is
    never closed, and this runs on every message that is indexed."""
    tags = list(pattern.finditer(text))
    closing: dict[str, list[re.Match[str]]] = {}
    for tag in reversed(tags):  # so that the next one is always the last in its list
        if tag.group(1):
            closing.setdefault(tag.group(2), []).append(tag)
    out: list[str] = []
    done = count = 0
    for tag in tags:
        if tag.group(1) or tag.start() < done:
            continue
        ends = closing.get(tag.group(2), [])
        while ends and ends[-1].start() < tag.end():
            ends.pop()
        if not ends:
            continue
        before = text[done : tag.start()]
        out += [before.rstrip() if trim == "before" else before, replace(text[tag.end() : ends[-1].start()])]
        done = ends[-1].end()
        while trim == "after" and done < len(text) and text[done].isspace():
            done += 1
        count += 1
    return "".join([*out, text[done:]]), count


def user_words(text: str) -> tuple[str, int]:
    """What the person typed in a user message, and how many blocks the agent added around it were taken out.

    Claude Code puts its own notes in the user's turn: reminders, task notices, the output of a local command, what the
    editor had open. They are for the model and the person never typed them, so the other agent must not show them as
    the person's words. What was pasted stays (its wrapper goes), and a slash command is the command that was typed."""
    text, _ = _replace_blocks(text, _PASTED, lambda body: body)
    removed = 0
    for _ in range(_NESTED):
        text, count = _replace_blocks(text, _ADDED_BLOCK, lambda _body: "")
        if not count:
            break
        removed += count
    text, _ = _replace_blocks(text, _COMMAND_MESSAGE, lambda _body: "", trim="after")
    text, _ = _replace_blocks(text, _COMMAND_NAME, lambda body: body.strip())
    text, _ = _replace_blocks(text, _COMMAND_ARGS, lambda body: f" {body.strip()}", trim="before")
    return re.sub(r"\n{3,}", "\n\n", text).strip(), removed


def _as_text(call: ToolCallBlock) -> str:
    shell = exec_command(call)
    if shell is not None:
        return f"I ran `{shell['command']}`."
    detail = json.dumps(call.input, ensure_ascii=False, default=str)
    return f"I called {call.name or 'a tool'} with {detail[:600]}."


def _result_text(block: ToolResultBlock) -> str:
    if isinstance(block.output, str):
        return block.output
    return "\n".join(b.text for b in block.output if isinstance(b, TextBlock))


def _shortened(body: str) -> str:
    """The start and the end of a long output (a result is often in its last lines), and how much is missing."""
    half = RESULT_LIMIT // 2
    missing = len(body) - 2 * half
    return f"{body[:half]}\n[{missing:,} characters cut by Tether.ai]\n{body[-half:]}"


def turns_of(
    session: UIRSession, *, target: Target, closing_note: str | None = None
) -> tuple[list[Turn], TransferReport]:
    """The conversation as turns for `target`. Calls the target can run again stay calls (their result is the user's
    record that Claude Code needs); every other call and result is assistant text, hidden where the target can hide it.
    No tool output is ever a user message. `closing_note` is one more assistant message after the last turn
    (never joined to the one before it): what Tether.ai wants the person to read at the end of the conversation, as said
    by the agent and not typed by the user."""
    report = TransferReport(hidden=target.hides_context)
    thinking = images = added = long_outputs = 0
    items: list[tuple[Literal["user", "assistant"], Part, str | None]] = []
    runnable: set[str] = set()
    for message in active_path(session):
        stamp = message.timestamp.isoformat() if message.timestamp else None
        role: Literal["user", "assistant"] = "assistant" if message.role == "assistant" else "user"
        for block in message.blocks:
            if isinstance(block, TextBlock):
                text = block.text
                if message.role == "user":
                    text, gone = user_words(text)
                    added += gone
                    if not text:
                        continue  # the agent's own note and nothing the person typed
                if message.role == "system":
                    # text the agent injected (a skill's instructions, a message from another session, a summary of
                    # what was compacted): the model reads it, as assistant context, and it is not the person's
                    if text.strip():
                        items.append(
                            ("assistant", Text(f"[Context from the earlier conversation]\n{text}", hidden=True), stamp)
                        )
                        report.notes_as_context += 1
                    continue
                items.append((role, Text(text), stamp))
            elif isinstance(block, ThinkingBlock):
                thinking += 1
            elif isinstance(block, ImageBlock):
                images += 1
            elif isinstance(block, ToolCallBlock):
                own = target.own_call(block)
                if own is not None:
                    items.append(("assistant", Call(block.call_id, *own), stamp))
                    runnable.add(block.call_id)
                    report.calls_kept += 1
                else:
                    items.append(("assistant", Text(_as_text(block), hidden=True), stamp))
                    report.calls_as_context += 1
            elif isinstance(block, ToolResultBlock):
                body = _result_text(block)
                if block.call_id in runnable:
                    items.append(("user", Result(block.call_id, body, block.is_error), stamp))
                else:
                    cut = body
                    if len(body) > RESULT_LIMIT:
                        cut = _shortened(body)
                        long_outputs += 1
                    items.append(
                        ("assistant", Text(f"Output:\n{cut}" if cut else "It printed nothing.", hidden=True), stamp)
                    )
    turns: list[Turn] = []
    for role, part, stamp in items:
        if turns and turns[-1].role == role:
            turns[-1].parts.append(part)
        else:
            turns.append(Turn(role=role, parts=[part], timestamp=stamp))
    report.messages = len(turns)
    if closing_note and turns:
        turns.append(Turn(role="assistant", parts=[Text(closing_note)]))
    if added:
        report.dropped.append(
            Dropped(what="reminders and task notices", count=added, note="the agent added them; you did not type them")
        )
    if thinking:
        report.dropped.append(
            Dropped(what="thinking blocks", count=thinking, note="the agent that wrote them locks them")
        )
    if long_outputs:
        report.dropped.append(
            Dropped(
                what="the middle of long tool outputs",
                count=long_outputs,
                note=f"only the first and last {RESULT_LIMIT // 2:,} characters of each are carried",
            )
        )
    if images:
        report.dropped.append(Dropped(what="images", count=images, note="pictures are not carried between agents"))
    return turns, report
