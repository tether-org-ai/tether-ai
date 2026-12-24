"""The text of a session that full-text search covers (SDD 7.2 step 4).

User and assistant text in full; tool call names and inputs capped at 2,000 characters; tool results capped at
`tool_output_max_chars` (4,000 by default). Thinking is not indexed: it is not something a person wrote or read.
System-injected messages are left out too.
"""

import json
import re
from dataclasses import dataclass

from tether.domain.transfer import user_words
from tether.domain.uir import (
    TextBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    UIRSession,
)
from tether.domain.uir_rules import active_path
from tether.index.repo import iso

TOOL_INPUT_MAX_CHARS = 2000
DEFAULT_TOOL_OUTPUT_MAX_CHARS = 4000
INDEXED_ROLES = frozenset({"user", "assistant", "tool"})
PREVIEW_CHARS = 160
MARKER = re.compile(r"\[Request interrupted by user[^\]]*\]|No response requested\.")
"""What Claude Code writes in place of a message when there was none."""
_READ_CHARS = 4000
"""How much of a message is looked at for its preview: enough for `PREVIEW_CHARS` once the Markdown signs are gone."""
_LINK = re.compile(r"!?\[([^\[\]\n]{0,300})\]\([^()\s]{0,2000}\)")
_MARKUP = re.compile(r"^[^\S\n]*(?:#{1,6}|[-*>])[^\S\n]+|^[^\S\n]*```.*$|\*\*|`", re.MULTILINE)


@dataclass(frozen=True)
class Extracted:
    """What goes into the full-text table, and the size estimate for the session row."""

    rows: list[tuple[str, str, str, str]]
    """(message_id, role, timestamp, text), one per message that has searchable text."""
    est_tokens: int
    preview: str | None = None
    """The latest message, on one line and cut to `PREVIEW_CHARS`: what the list shows under the title."""


def _cap(text: str, limit: int) -> str:
    return text if limit <= 0 or len(text) <= limit else text[:limit]


def _result_text(block: ToolResultBlock) -> str:
    if isinstance(block.output, str):
        return block.output
    return "\n".join(part.text for part in block.output if isinstance(part, TextBlock))


def message_text(message: UIRMessage, tool_output_max_chars: int) -> tuple[str, int]:
    """(capped text for search, full length for the token estimate)."""
    parts: list[str] = []
    full = 0
    for block in message.blocks:
        if isinstance(block, TextBlock):
            parts.append(block.text)
            full += len(block.text)
        elif isinstance(block, ToolCallBlock):
            arguments = json.dumps(block.input, ensure_ascii=False, sort_keys=True) if block.input else ""
            raw = f"{block.name} {arguments}".strip()
            full += len(raw)
            parts.append(_cap(raw, TOOL_INPUT_MAX_CHARS))
        elif isinstance(block, ToolResultBlock):
            raw = _result_text(block)
            full += len(raw)
            parts.append(_cap(raw, tool_output_max_chars))
    return "\n".join(p for p in parts if p), full


def _said(message: UIRMessage) -> str:
    """What the person typed or the agent answered, on one line. Empty for a message that is only tool calls, blocks the
    agent added or a marker. An answer loses its Markdown signs; what the person typed stays as typed."""
    if message.role not in ("user", "assistant"):
        return ""
    text = "\n".join(block.text for block in message.blocks if isinstance(block, TextBlock))
    if message.role == "user":
        text, _ = user_words(text)
    else:
        text = _MARKUP.sub("", _LINK.sub(r"\1", text.lstrip()[:_READ_CHARS]))
    line = " ".join(text.lstrip()[:_READ_CHARS].split())
    return "" if MARKER.fullmatch(line) else line


def latest_words(session: UIRSession) -> str | None:
    """The latest message of the conversation the viewer shows, cut to `PREVIEW_CHARS`."""
    said = (_said(message) for message in reversed(active_path(session)))
    return next((line[:PREVIEW_CHARS] for line in said if line), None)


def extract(session: UIRSession, tool_output_max_chars: int = DEFAULT_TOOL_OUTPUT_MAX_CHARS) -> Extracted:
    rows: list[tuple[str, str, str, str]] = []
    characters = 0
    for message in session.messages:
        text, full = message_text(message, tool_output_max_chars)
        characters += full
        if message.role in INDEXED_ROLES and text.strip():
            stamp = iso(message.timestamp or session.updated_at)
            rows.append((message.id, message.role, stamp, text))
    return Extracted(rows=rows, est_tokens=characters // 4, preview=latest_words(session))
