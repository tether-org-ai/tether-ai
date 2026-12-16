"""The text of a session that full-text search covers (SDD 7.2 step 4).

User and assistant text in full; tool call names and inputs capped at 2,000 characters; tool results capped at
`tool_output_max_chars` (4,000 by default). Thinking is not indexed: it is not something a person wrote or read.
System-injected messages are left out too.
"""

import json
from dataclasses import dataclass

from tether.domain.uir import (
    TextBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    UIRSession,
)
from tether.index.repo import iso

TOOL_INPUT_MAX_CHARS = 2000
DEFAULT_TOOL_OUTPUT_MAX_CHARS = 4000
INDEXED_ROLES = frozenset({"user", "assistant", "tool"})
PREVIEW_CHARS = 160


@dataclass(frozen=True)
class Extracted:
    """What goes into the full-text table, and the size estimate for the session row."""

    rows: list[tuple[str, str, str, str]]
    """(message_id, role, timestamp, text), one per message that has searchable text."""
    est_tokens: int
    preview: str | None = None
    """The first thing the person said, on one line and cut to `PREVIEW_CHARS`: what the list shows under the title."""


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


def _preview(message: UIRMessage) -> str:
    """What a message says in its own words, on one line: whitespace collapsed, cut to `PREVIEW_CHARS`."""
    said = " ".join(block.text for block in message.blocks if isinstance(block, TextBlock))
    return " ".join(said.split())[:PREVIEW_CHARS]


def extract(session: UIRSession, tool_output_max_chars: int = DEFAULT_TOOL_OUTPUT_MAX_CHARS) -> Extracted:
    rows: list[tuple[str, str, str, str]] = []
    characters = 0
    preview: str | None = None
    for message in session.messages:
        text, full = message_text(message, tool_output_max_chars)
        characters += full
        if preview is None and message.role == "user":
            preview = _preview(message) or None
        if message.role in INDEXED_ROLES and text.strip():
            stamp = iso(message.timestamp or session.updated_at)
            rows.append((message.id, message.role, stamp, text))
    return Extracted(rows=rows, est_tokens=characters // 4, preview=preview)
