"""Read one Claude Code transcript into UIR (SDD 5.4 and 6, SRS FR-SES-02, 03 and 09).

`user` and `assistant` records become messages, linked by `parentUuid` (and across a compaction by
`logicalParentUuid`, see `_parent_of_record`). Everything else (attachments, system
records, titles, queue operations, API bookkeeping) stays in `passthrough`, verbatim and in file order. A reply
that Claude Code wrote as several records with the same `message.id` (a thinking block, then text, then a tool
call) becomes one message; the extra records ride in `passthrough` too, so no native record is lost.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from tether.adapters.claude.sessions import scan_transcript
from tether.adapters.sdk.jsonl import read_jsonl
from tether.adapters.sdk.text import parse_time
from tether.domain.identity import AccountInfo, Surface
from tether.domain.uir import (
    Block,
    ImageBlock,
    RawRecord,
    ResultContent,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    UIRSession,
    UIRSource,
    Usage,
)

FORMAT = "claude-jsonl"
SURFACES: dict[str, Surface] = {"cli": "cli", "claude-desktop": "desktop", "claude-vscode": "vscode"}


def _image(block: dict[str, Any]) -> ImageBlock | None:
    source = block.get("source")
    if not isinstance(source, dict):
        return None
    media = source.get("media_type")
    if source.get("type") == "base64" and isinstance(source.get("data"), str):
        return ImageBlock(media_type=media if isinstance(media, str) else "image/png", data_b64=source["data"])
    if source.get("type") == "url" and isinstance(source.get("url"), str):
        return ImageBlock(media_type=media if isinstance(media, str) else "image/*", path=source["url"])
    return None


def _result_output(content: object) -> str | list[ResultContent]:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts: list[ResultContent] = []
    for item in content:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "text" and isinstance(item.get("text"), str):
            parts.append(TextBlock(text=item["text"]))
        elif item.get("type") == "image" and (image := _image(item)):
            parts.append(image)
    return parts


def blocks_of(content: object) -> list[Block]:
    """Map content to UIR blocks. Kinds without a UIR equivalent are skipped; the raw record keeps them."""
    if isinstance(content, str):
        return [TextBlock(text=content)]
    found: list[Block] = []
    for item in content if isinstance(content, list) else []:
        if not isinstance(item, dict):
            continue
        kind = item.get("type")
        if kind == "text" and isinstance(item.get("text"), str):
            found.append(TextBlock(text=item["text"]))
        elif kind == "thinking" and isinstance(item.get("thinking"), str):
            found.append(ThinkingBlock(text=item["thinking"], signed=bool(item.get("signature"))))
        elif kind == "tool_use" and isinstance(item.get("id"), str):
            args = item.get("input")
            found.append(
                ToolCallBlock(
                    call_id=item["id"], name=str(item.get("name", "")), input=args if isinstance(args, dict) else {}
                )
            )
        elif kind == "tool_result" and isinstance(item.get("tool_use_id"), str):
            found.append(
                ToolResultBlock(
                    call_id=item["tool_use_id"],
                    output=_result_output(item.get("content")),
                    is_error=bool(item.get("is_error")),
                )
            )
        elif kind == "image" and (image := _image(item)):
            found.append(image)
    return found


def _usage(message: dict[str, Any]) -> Usage | None:
    raw = message.get("usage")
    if not isinstance(raw, dict):
        return None

    def count(key: str) -> int | None:
        value = raw.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    return Usage(
        input_tokens=count("input_tokens"),
        output_tokens=count("output_tokens"),
        cache_read_tokens=count("cache_read_input_tokens"),
        cache_write_tokens=count("cache_creation_input_tokens"),
    )


def _parent_of_record(data: dict[str, Any], seen: dict[str, str | None], previous_message: str | None) -> str | None:
    """The record this one continues from. When Claude Code compacts, the boundary record has no `parentUuid`: it
    names the history before it in `logicalParentUuid`. That name counts only when the record is earlier in the file
    (a continued session can open with a boundary that names a later, kept message, which would be a loop), and
    otherwise the boundary continues from the last message before it."""
    if data.get("type") == "system" and data.get("subtype") == "compact_boundary":
        logical = data.get("logicalParentUuid")
        return logical if isinstance(logical, str) and logical in seen else previous_message
    parent = data.get("parentUuid")
    return parent if isinstance(parent, str) else None


def read_transcript(path: Path, session_id: str, native_id: str, account: AccountInfo | None) -> UIRSession:
    """The whole transcript as a UIR session, with the tree resolved through records that are not messages."""
    messages: list[UIRMessage] = []
    passthrough: list[RawRecord] = []
    parent_of: dict[str, str | None] = {}  # every record's uuid -> the record it continues from, messages or not
    alias: dict[str, str] = {}  # a merged record's uuid -> the id of the message it was merged into
    last: UIRMessage | None = None  # the assistant message just built, while its split records keep arriving
    last_message_id: object = None
    version: str | None = None
    previous_message: str | None = None  # the uuid of the newest `user` or `assistant` record so far
    for record in read_jsonl(path):
        data = record.data
        if data is None:
            continue
        uuid = data.get("uuid") if isinstance(data.get("uuid"), str) else None
        if uuid:
            parent_of[uuid] = _parent_of_record(data, parent_of, previous_message)
        if isinstance(data.get("version"), str):
            version = data["version"]
        kind = data.get("type")
        if kind not in {"user", "assistant"} or not isinstance(data.get("message"), dict):
            passthrough.append(RawRecord(format=FORMAT, data=data, line=record.line_no))
            continue
        previous_message = uuid or previous_message
        message: dict[str, Any] = data["message"]
        blocks = blocks_of(message.get("content"))
        if (
            kind == "assistant"
            and last is not None
            and message.get("id") is not None
            and message.get("id") == last_message_id
        ):
            messages[-1] = last.model_copy(update={"blocks": [*last.blocks, *blocks]})
            last = messages[-1]
            passthrough.append(RawRecord(format=FORMAT, data=data, line=record.line_no))
            if uuid:
                alias[uuid] = last.id
            continue
        role: Literal["user", "assistant", "system", "tool"]
        if kind == "assistant":
            role = "assistant"
        elif data.get("isMeta") or data.get("isCompactSummary"):
            role = "system"  # text Claude Code injects (caveats, compaction summaries), not something the person typed
        elif blocks and all(b.type == "tool_result" for b in blocks):
            role = "tool"
        else:
            role = "user"
        entry = data.get("entrypoint")
        built = UIRMessage(
            id=uuid or f"line-{record.line_no}",
            parent_id=data.get("parentUuid") if isinstance(data.get("parentUuid"), str) else None,
            role=role,
            timestamp=parse_time(data.get("timestamp")),
            model=message.get("model") if isinstance(message.get("model"), str) else None,
            surface=SURFACES.get(entry, entry) if isinstance(entry, str) else None,
            blocks=blocks,
            usage=_usage(message) if kind == "assistant" else None,
            native=RawRecord(format=FORMAT, data=data, line=record.line_no),
        )
        messages.append(built)
        last = built if kind == "assistant" else None
        last_message_id = message.get("id") if kind == "assistant" else None

    ids = {m.id for m in messages}

    def nearest_message(parent: str | None) -> str | None:
        """Follow parentUuid through attachments and other records until a message (or the root) is reached."""
        seen: set[str] = set()
        while parent is not None and parent not in seen:
            if parent in ids:
                return parent
            if parent in alias:
                return alias[parent]
            seen.add(parent)
            parent = parent_of.get(parent)
        return None

    resolved = [m.model_copy(update={"parent_id": nearest_message(m.parent_id)}) for m in messages]
    resolved = _chain_parallel_results(resolved)
    scan = scan_transcript(path)
    created = scan.created or _stamp(path)
    return UIRSession(
        id=session_id,
        source=UIRSource(agent="claude", agent_version=version, native_id=native_id, paths=[path]),
        title=scan.custom_title or scan.ai_title,
        cwd=scan.relocated_cwd or scan.cwd,
        account=account,
        created_at=created,
        updated_at=max(scan.updated or created, created),
        messages=resolved,
        passthrough=passthrough,
    )


def _chain_parallel_results(messages: list[UIRMessage]) -> list[UIRMessage]:
    """Parallel tool calls leave one result record per call, all children of the same reply. They are one turn, not
    alternative branches, so each later result is chained after the one before it; otherwise the active path would
    follow a single result and leave the other calls without one."""
    last_result: dict[str, str] = {}  # reply id -> the newest result already chained under it
    fixed: list[UIRMessage] = []
    for message in messages:
        parent = message.parent_id
        if message.role == "tool" and parent is not None:
            previous = last_result.get(parent)
            if previous is not None:
                message = message.model_copy(update={"parent_id": previous})
            last_result[parent] = message.id
        fixed.append(message)
    return fixed


def _stamp(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
