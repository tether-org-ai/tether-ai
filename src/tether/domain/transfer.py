"""A session as one agent's conversation for another (FR-SES-11, SDD 9.2): the active path, reduced to what both agents
understand, and the report of what did not make it across.

Thinking is signed or encrypted by the agent that wrote it and cannot move; images are left out; a tool call is kept as
a call and its result when the target can run it (`TOOL_MAP`) and told as plain text when it cannot."""

import json
import re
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
"""A tool output longer than this is cut when it is told as text, and the report says so."""

_CMD = re.compile(r'\bcmd\s*:\s*("(?:[^"\\]|\\.)*")')
_WORKDIR = re.compile(r'\bworkdir\s*:\s*("(?:[^"\\]|\\.)*")')


@dataclass(frozen=True)
class Text:
    text: str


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
    calls_as_text: int = 0
    dropped: list[Dropped] = field(default_factory=list)

    def lines(self) -> list[str]:
        out = [f"{self.messages} messages carried over."]
        if self.calls_kept:
            out.append(f"{self.calls_kept} tool calls kept as calls.")
        if self.calls_as_text:
            out.append(f"{self.calls_as_text} tool calls told as text, because the target cannot run them again.")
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


def _as_text(call: ToolCallBlock) -> str:
    shell = exec_command(call)
    if shell is not None:
        return f"I ran `{shell['command']}`"
    detail = json.dumps(call.input, ensure_ascii=False, default=str)
    return f"I called {call.name or 'a tool'} with {detail[:600]}"


def _result_text(block: ToolResultBlock) -> str:
    if isinstance(block.output, str):
        return block.output
    return "\n".join(b.text for b in block.output if isinstance(b, TextBlock))


def turns_of(session: UIRSession, *, target: Literal["claude", "codex"]) -> tuple[list[Turn], TransferReport]:
    """The conversation as turns for `target`. Calls the target can run again stay calls; the rest become text."""
    report = TransferReport()
    thinking = images = 0
    turns: list[Turn] = []
    runnable: set[str] = set()
    for message in active_path(session):
        stamp = message.timestamp.isoformat() if message.timestamp else None
        role: Literal["user", "assistant"] = "assistant" if message.role == "assistant" else "user"
        turn = Turn(role=role, timestamp=stamp)
        for block in message.blocks:
            if isinstance(block, TextBlock):
                text = block.text
                turn.parts.append(
                    Text(f"[Summary of the earlier conversation]\n{text}" if message.role == "system" else text)
                )
            elif isinstance(block, ThinkingBlock):
                thinking += 1
            elif isinstance(block, ImageBlock):
                images += 1
            elif isinstance(block, ToolCallBlock):
                shell = exec_command(block) if target == "claude" else None
                if shell is not None:
                    turn.parts.append(Call(block.call_id, "Bash", shell))
                    runnable.add(block.call_id)
                    report.calls_kept += 1
                else:
                    turn.parts.append(Text(_as_text(block)))
                    report.calls_as_text += 1
            elif isinstance(block, ToolResultBlock):
                body = _result_text(block)
                if block.call_id in runnable:
                    turn.parts.append(Result(block.call_id, body, block.is_error))
                else:
                    cut = body[:RESULT_LIMIT] + ("\n[cut]" if len(body) > RESULT_LIMIT else "")
                    turn.parts.append(Text(f"It printed:\n{cut}" if cut else "It printed nothing."))
        if turn.parts:
            if turns and turns[-1].role == turn.role and not any(isinstance(p, (Call, Result)) for p in turn.parts):
                turns[-1].parts.extend(turn.parts)
            else:
                turns.append(turn)
    report.messages = len(turns)
    if thinking:
        report.dropped.append(
            Dropped(what="thinking blocks", count=thinking, note="the agent that wrote them locks them")
        )
    if images:
        report.dropped.append(Dropped(what="images", count=images, note="pictures are not carried between agents"))
    return turns, report
