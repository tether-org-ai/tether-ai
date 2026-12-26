"""Read Codex rollout files into listings and UIR (docs/formats/codex.md, SDD 6, SRS FR-SES-01 to 03).

A rollout is one JSON object per line: `{ordinal?, timestamp, type, payload, metadata?}`. The model's own stream is in
`response_item` records; consecutive reasoning, reply and tool-call items are one assistant turn, and the outputs that
follow them are one tool turn. Everything else, the injected instructions and environment notes included, stays in
`passthrough`, verbatim and in file order. Codex appends to these files while it runs, so a half-written last line is
skipped.

Codex can compress a rollout nobody touched for a week: `<name>.jsonl` becomes `<name>.jsonl.zst`. It is the same
session, archived or not as before. When both files are there the plain one counts, as it does for Codex.
"""

import base64
import binascii
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from tether.adapters.sdk.file_scans import FileScans
from tether.adapters.sdk.jsonl import COMPRESSED, JsonlRecord, read_jsonl
from tether.adapters.sdk.text import parse_time
from tether.domain.identity import AccountInfo, Surface
from tether.domain.sharing import HIDDEN
from tether.domain.uir import (
    Block,
    ImageBlock,
    RawRecord,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    UIRSession,
    UIRSource,
    Usage,
)

FORMAT = "codex-rollout"
SURFACES: dict[str, Surface] = {
    "Codex Desktop": "desktop",
    "codex_work_desktop": "desktop",
    "codex-tui": "cli",
    "codex_cli_rs": "cli",
    "codex_exec": "cli",
    "codex_vscode": "vscode",
}
CALLS = {"function_call", "custom_tool_call", "local_shell_call"}
OUTPUTS = {"function_call_output", "custom_tool_call_output"}
INJECTED = re.compile(
    r"\s*(<(environment_context|user_instructions|turn_aborted|user_action|subagent_notification|skill)\b"
    r"|# AGENTS\.md instructions)"
)
"""How the text Codex adds to a conversation under the user's role begins."""
ROLLOUT_NAME = re.compile(
    r"^rollout-.*?-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.jsonl(\.zst)?$", re.I
)


def plain_form(path: Path) -> Path:
    """The `.jsonl` path of a rollout, compressed or not: the one Codex keeps in its database."""
    return path.with_name(path.name.removesuffix(COMPRESSED))


def present_forms(path: Path) -> list[Path]:
    """The files that hold a rollout right now, the one that counts first. Codex can compress it, or unpack it to go on
    with the session, at any moment after it was listed."""
    plain = plain_form(path)
    return [form for form in (plain, plain.with_name(plain.name + COMPRESSED)) if form.is_file()]


def rollouts(root: Path) -> Iterator[tuple[Path, bool]]:
    """Every rollout of a Codex home, as (path, archived): one path for each, also when it is there in both forms."""
    for folder, archived in (("sessions", False), ("archived_sessions", True)):
        base = root / folder
        if base.is_dir():
            found = {path for path in base.rglob("rollout-*.jsonl*") if ROLLOUT_NAME.match(path.name)}
            for path in sorted(found):
                if path == plain_form(path) or plain_form(path) not in found:
                    yield path, archived


def native_id(path: Path) -> str:
    match = ROLLOUT_NAME.match(path.name)
    assert match, path  # noqa: S101 - rollouts() only yields matching names
    return match.group(1)


def read_meta(path: Path) -> dict[str, Any] | None:
    """The payload of the first line when it is a `session_meta` record, or None. A file that cannot be read says
    nothing here; listing the sessions reports it."""
    try:
        first = next(read_jsonl(path), None)
    except OSError:
        return None
    data = first.data if first else None
    if data and data.get("type") == "session_meta" and isinstance(data.get("payload"), dict):
        return data["payload"]  # type: ignore[no-any-return]
    return None


def is_subagent(meta: dict[str, Any]) -> bool:
    """A thread Codex started for a sub-agent: part of another session, not one of its own."""
    source = meta.get("source")
    return meta.get("thread_source") == "subagent" or (isinstance(source, dict) and "subagent" in source)


def surface_of(meta: dict[str, Any]) -> Surface:
    originator = meta.get("originator")
    return SURFACES.get(originator, originator) if isinstance(originator, str) and originator else "unknown"


def _image(url: object) -> ImageBlock | None:
    if not isinstance(url, str) or not url:
        return None
    if not url.startswith("data:"):
        return ImageBlock(media_type="image/*", path=url)
    head, _, data = url[5:].partition(",")
    if not head.endswith(";base64"):
        return None
    try:
        base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        return None
    return ImageBlock(media_type=head[: -len(";base64")] or "image/png", data_b64=data)


def _content(content: object) -> list[TextBlock | ImageBlock]:
    """The text and image parts of a message or of a tool output."""
    if isinstance(content, str):
        return [TextBlock(text=content)]
    found: list[TextBlock | ImageBlock] = []
    for item in content if isinstance(content, list) else []:
        if not isinstance(item, dict):
            continue
        if isinstance(item.get("text"), str):
            found.append(TextBlock(text=item["text"]))
        elif item.get("type") == "input_image" and (image := _image(item.get("image_url"))):
            found.append(image)
    return found


def _is_injected(record: dict[str, Any], payload: dict[str, Any]) -> bool:
    """Whether a `message` record is text Codex added, not something typed or answered."""
    role = payload.get("role")
    if role == "assistant":
        return False
    if role != "user":
        return True
    extra = record.get("metadata")
    if isinstance(extra, dict) and "user_input_order" in extra:
        return False
    texts = [b.text for b in _content(payload.get("content")) if isinstance(b, TextBlock)]
    return bool(texts) and all(INJECTED.match(text) for text in texts)


def _arguments(payload: dict[str, Any]) -> dict[str, Any]:
    """A call's input. `function_call` carries JSON in a string, `custom_tool_call` free text."""
    kind = payload.get("type")
    if kind == "local_shell_call":
        action = payload.get("action")
        return action if isinstance(action, dict) else {}
    if kind == "custom_tool_call":
        text = payload.get("input")
        return {"input": text} if isinstance(text, str) else {}
    raw = payload.get("arguments")
    if not isinstance(raw, str):
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError:
        return {"arguments": raw}
    return parsed if isinstance(parsed, dict) else {"arguments": parsed}


def _call(payload: dict[str, Any]) -> ToolCallBlock | None:
    call_id = payload.get("call_id")
    if not isinstance(call_id, str):
        return None
    name = payload.get("name") or ("shell" if payload.get("type") == "local_shell_call" else "")
    return ToolCallBlock(call_id=call_id, name=str(name), input=_arguments(payload))


def _result(payload: dict[str, Any]) -> ToolResultBlock | None:
    call_id = payload.get("call_id")
    if not isinstance(call_id, str):
        return None
    output = payload.get("output")
    failed = False
    if isinstance(output, dict):  # older rollouts: {"content": ..., "success": bool}
        failed = output.get("success") is False
        output = output.get("content")
    if isinstance(output, str):
        return ToolResultBlock(call_id=call_id, output=output, is_error=failed)
    return ToolResultBlock(call_id=call_id, output=list(_content(output)), is_error=failed)


def _thinking(payload: dict[str, Any]) -> ThinkingBlock | None:
    """The reasoning text, or its summary when the text is only there encrypted."""
    for key in ("content", "summary"):
        items = payload.get(key)
        texts = (
            [i["text"] for i in items if isinstance(i, dict) and isinstance(i.get("text"), str)]
            if isinstance(items, list)
            else []
        )
        if any(texts):
            return ThinkingBlock(text="\n\n".join(t for t in texts if t), signed=bool(payload.get("encrypted_content")))
    return None


def blocks_of(record: dict[str, Any]) -> tuple[Literal["user", "assistant", "system", "tool"], list[Block]] | None:
    """The turn a record belongs to and what it adds to it, or None when it is not part of the conversation."""
    payload = record.get("payload")
    if not isinstance(payload, dict):
        return None
    if record.get("type") == "compacted":
        summary = payload.get("message")
        return ("system", [TextBlock(text=summary)]) if isinstance(summary, str) and summary.strip() else None
    if record.get("type") != "response_item":
        return None
    kind = payload.get("type")
    if kind == "message":
        if _is_injected(record, payload):
            return None
        role: Literal["user", "assistant"] = "assistant" if payload.get("role") == "assistant" else "user"
        parts: list[Block] = list(_content(payload.get("content")))
        return (role, parts) if parts else None
    if kind == "reasoning":
        thinking = _thinking(payload)
        return ("assistant", [thinking]) if thinking else None
    if kind in CALLS:
        call = _call(payload)
        return ("assistant", [call]) if call else None
    if kind in OUTPUTS:
        result = _result(payload)
        return ("tool", [result]) if result else None
    return None


def _usage(info: object) -> Usage | None:
    raw = info.get("last_token_usage") if isinstance(info, dict) else None
    if not isinstance(raw, dict):
        return None

    def count(key: str) -> int | None:
        value = raw.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    total, cached = count("input_tokens"), count("cached_input_tokens")
    return Usage(
        input_tokens=total - cached if total is not None and cached is not None else total,
        output_tokens=count("output_tokens"),
        cache_read_tokens=cached,
        cache_write_tokens=count("cache_write_input_tokens"),
    )


@dataclass
class Scan:
    """What a listing needs, from one streaming pass."""

    meta: dict[str, Any] | None = None
    created: datetime | None = None
    updated: datetime | None = None
    messages: int = 0
    models: list[str] = field(default_factory=list)
    first_prompt: str | None = None
    records: int = 0
    """Conversation records: a rollout without any holds no session yet."""
    previous: str | None = None
    """The role of the conversation record just before, to count a turn as one message."""


def _add_record(scan: Scan, record: JsonlRecord) -> None:
    data = record.data
    if data is None:
        return
    kind, payload = data.get("type"), data.get("payload")
    when = parse_time(data.get("timestamp"))
    if when:
        scan.created = min(scan.created, when) if scan.created else when
        scan.updated = max(scan.updated, when) if scan.updated else when
    if not isinstance(payload, dict):
        return
    if kind == "session_meta":
        scan.meta = scan.meta or payload
    elif kind == "turn_context":
        model = payload.get("model")
        if isinstance(model, str) and model and model not in scan.models:
            scan.models.append(model)
    turn = blocks_of(data)
    if turn is None:
        return
    role, blocks = turn
    scan.records += 1
    # one assistant turn is one message however many records it takes; so are the outputs that follow it
    if role in {"user", "system"} or role != scan.previous:
        scan.messages += 1
    scan.previous = role
    if role == "user" and scan.first_prompt is None:
        text = "\n".join(b.text for b in blocks if isinstance(b, TextBlock))
        scan.first_prompt = text if text.strip() else None


_scans = FileScans(Scan, _add_record)


def scan_rollout(path: Path) -> Scan:
    """What a listing needs from one rollout. Shared between callers: do not change it."""
    return _scans.scan(path)


def read_rollout(
    path: Path, session_id: str, title: str | None, lines: dict[str, list[int]] | None = None
) -> UIRSession:
    """The whole rollout as a UIR session. A rollback leaves the dropped turns in place as a branch. When `lines` is
    given it is filled with the file lines each message was built from, for a fork to cut them out."""
    messages: list[UIRMessage] = []
    passthrough: list[RawRecord] = []
    used: set[str] = set()
    meta: dict[str, Any] = {}
    model: str | None = None
    created: datetime | None = None
    updated: datetime | None = None
    head: str | None = None  # the message the next one continues from
    open_turn: int | None = None  # the assistant or tool message still collecting records
    for record in read_jsonl(path):
        data = record.data
        if data is None:
            continue
        kind, payload = data.get("type"), data.get("payload")
        payload = payload if isinstance(payload, dict) else {}
        when = parse_time(data.get("timestamp"))
        if when:
            created = min(created, when) if created else when
            updated = max(updated, when) if updated else when
        raw = RawRecord(format=FORMAT, data=data, line=record.line_no)
        if kind == "session_meta" and not meta:
            meta = payload
        elif kind == "turn_context" and isinstance(payload.get("model"), str):
            model = payload["model"]
        elif kind == "event_msg" and payload.get("type") == "thread_rolled_back":
            head = _rolled_back(messages, head, payload.get("num_turns"))
            open_turn = None
        elif kind == "event_msg" and payload.get("type") == "token_count":
            usage = _usage(payload.get("info"))
            if usage:
                for index in range(len(messages) - 1, -1, -1):
                    if messages[index].role == "assistant":
                        messages[index] = messages[index].model_copy(update={"usage": usage})
                        break
        turn = blocks_of(data)
        if turn is None:
            passthrough.append(raw)
            continue
        role, blocks = turn
        if open_turn is not None and messages[open_turn].role == role:
            current = messages[open_turn]
            messages[open_turn] = current.model_copy(update={"blocks": [*current.blocks, *blocks]})
            passthrough.append(raw)
            if lines is not None:
                lines[current.id].append(record.line_no)
            continue
        native = payload.get("id")
        # a session added from a package that an older Tether.ai damaged has the text for a hidden value for an id
        known = isinstance(native, str) and native and native not in used and HIDDEN not in native
        message_id = str(native) if known else f"line-{record.line_no}"
        used.add(message_id)
        if lines is not None:
            lines[message_id] = [record.line_no]
        messages.append(
            UIRMessage(
                id=message_id,
                parent_id=head,
                role=role,
                timestamp=when,
                model=model if role == "assistant" else None,
                surface=surface_of(meta),
                blocks=blocks,
                native=raw,
            )
        )
        head = message_id
        open_turn = len(messages) - 1 if role in {"assistant", "tool"} else None
    stamp = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
    started = parse_time(meta.get("timestamp")) or created or stamp
    account = meta.get("creator_account_id")
    version = meta.get("cli_version")
    cwd = meta.get("cwd")
    return UIRSession(
        id=session_id,
        source=UIRSource(
            agent="codex",
            agent_version=version if isinstance(version, str) else None,
            native_id=native_id(path),
            paths=[path],
        ),
        title=title,
        cwd=cwd if isinstance(cwd, str) else None,
        account=AccountInfo(account_uuid=account) if isinstance(account, str) and account else None,
        created_at=started,
        updated_at=max(updated or started, started),
        messages=messages,
        passthrough=passthrough,
    )


def _rolled_back(messages: list[UIRMessage], head: str | None, turns: object) -> str | None:
    """The message the conversation continues from after the last `turns` user turns were taken back."""
    if not isinstance(turns, int) or turns <= 0:
        return head
    by_id = {m.id: m for m in messages}
    current = by_id.get(head) if head else None
    while current is not None and turns:
        if current.role == "user":
            turns -= 1
        current = by_id.get(current.parent_id) if current.parent_id else None
    return current.id if current else None
