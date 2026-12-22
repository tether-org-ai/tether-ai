"""Export a session as Markdown or as UIR JSON (FR-SES-05).

Markdown follows what the viewer shows: the active path, user and assistant text as written, tool calls and their
output folded into `<details>` blocks, thinking marked as such. UIR JSON is the whole session, every branch and the
agents' own records included, so a person (or a later import) loses nothing.
"""

import json
import re
from datetime import datetime

from tether.domain.identity import AGENT_NAMES
from tether.domain.uir import (
    Block,
    ImageBlock,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    UIRSession,
)
from tether.domain.uir_rules import active_path

ROLE_TITLES = {"user": "User", "assistant": "Assistant", "system": "System", "tool": "Tool"}


def to_uir_json(session: UIRSession) -> str:
    return session.model_dump_json(indent=2) + "\n"


def _fence(text: str, language: str = "") -> str:
    """A code fence longer than any run of backticks inside `text`, so the content cannot close it."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    ticks = "`" * max(3, longest + 1)
    return f"{ticks}{language}\n{text.rstrip(chr(10))}\n{ticks}"


def _when(moment: datetime | None) -> str:
    return moment.strftime("%Y-%m-%d %H:%M UTC") if moment else ""


def _result_text(block: ToolResultBlock) -> str:
    if isinstance(block.output, str):
        return block.output
    parts: list[str] = []
    for part in block.output:
        parts.append(part.text if isinstance(part, TextBlock) else f"[image: {part.media_type}]")
    return "\n".join(parts)


def _block(block: Block) -> str:
    if isinstance(block, TextBlock):
        return block.text.strip("\n")
    if isinstance(block, ToolCallBlock):
        body = json.dumps(block.input, indent=2, ensure_ascii=False, default=str)
        summary = f"Tool call: <code>{_escape(block.name)}</code>"
        return f"<details><summary>{summary}</summary>\n\n{_fence(body, 'json')}\n\n</details>"
    if isinstance(block, ToolResultBlock):
        label = "Tool error" if block.is_error else "Tool result"
        return f"<details><summary>{label}</summary>\n\n{_fence(_result_text(block))}\n\n</details>"
    if isinstance(block, ThinkingBlock):
        return f"<details><summary>Thinking</summary>\n\n{_fence(block.text)}\n\n</details>"
    if isinstance(block, ImageBlock):
        return f"*[image: {block.media_type}]*"
    return ""  # pragma: no cover - the union above is complete


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _heading_line(message: UIRMessage) -> str:
    extras = [x for x in (_when(message.timestamp), message.model) if x]
    return f"### {ROLE_TITLES[message.role]}" + (f" · {' · '.join(extras)}" if extras else "")


def titled(session: UIRSession, title: str | None) -> UIRSession:
    """The session under the title the list shows. An agent records a name only when one was given; the list falls back
    to the first prompt, and what a person reads should say the same."""
    return session if session.title or not title else session.model_copy(update={"title": title})


def to_markdown(session: UIRSession) -> str:
    path = active_path(session)
    agent = AGENT_NAMES.get(session.source.agent, session.source.agent)
    title = (session.title or "Untitled session").replace("<", "\\<")  # a title is text, not HTML
    lines = [f"# {title}", ""]
    facts = [
        ("Agent", agent),
        ("Folder", session.cwd or ""),
        ("Started", _when(session.created_at)),
        ("Last active", _when(session.updated_at)),
        ("Messages", str(len(path))),
    ]
    lines += [f"- **{name}:** {value}" for name, value in facts if value]
    skipped = len(session.messages) - len(path)
    if skipped > 0:
        lines.append(f"- **Other branches:** {skipped} message(s) on branches that are not shown")
    for message in path:
        body = "\n\n".join(text for text in (_block(b) for b in message.blocks) if text)
        lines += ["", _heading_line(message), "", body] if body else ["", _heading_line(message)]
    return "\n".join(lines).rstrip("\n") + "\n"


def file_name(session: UIRSession, key: str, extension: str) -> str:
    """A safe download name: the title as ASCII words, then the first characters of the key."""
    words = re.sub(r"[^A-Za-z0-9]+", "-", session.title or "").strip("-").lower()[:48].strip("-")
    return f"{words or 'session'}-{key[:6]}.{extension}"
