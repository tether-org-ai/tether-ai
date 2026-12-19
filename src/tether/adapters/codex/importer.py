"""Write a session from a package, or from another agent, into Codex as a new rollout (FR-SHR-04, FR-SES-11).

From Codex itself every native record comes back in file order under a new id. From Claude Code the conversation is
written as plain messages: user and assistant text, with each tool call told as text. Codex's own tool records carry
`encrypted_content` that only Codex can make, so no call is written as one."""

import json
import secrets
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tether.domain.transfer import Text, turns_of
from tether.domain.uir import RawRecord, UIRSession

FORMAT = "codex-jsonl"


class CannotImport(ValueError):
    """There is nothing Codex can be given from this session. The message says why, for a person."""


@dataclass(frozen=True)
class Imported:
    content: bytes
    records: int
    notes: list[str] = field(default_factory=list)


def uuid7() -> str:
    """A UUID version 7: 48 bits of milliseconds, then random bits. Codex names its sessions that way."""
    millis = int(time.time() * 1000) & ((1 << 48) - 1)
    rand = int.from_bytes(secrets.token_bytes(10), "big")
    value = (millis << 80) | (0x7 << 76) | ((rand >> 62) << 64) | (0x2 << 62) | (rand & ((1 << 62) - 1))
    hexed = f"{value:032x}"
    return f"{hexed[:8]}-{hexed[8:12]}-{hexed[12:16]}-{hexed[16:20]}-{hexed[20:]}"


def rollout_path(root: Path, new_id: str, when: datetime) -> Path:
    local = when.astimezone()
    name = f"rollout-{local:%Y-%m-%dT%H-%M-%S}-{new_id}.jsonl"
    return root / "sessions" / f"{local:%Y}" / f"{local:%m}" / f"{local:%d}" / name


def _stamp(when: datetime) -> str:
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{when.microsecond // 1000:03d}Z"


def native_records(session: UIRSession) -> list[RawRecord]:
    found = [m.native for m in session.messages if m.native is not None] + session.passthrough
    return sorted(
        (r for r in found if r.format == FORMAT and isinstance(r.data, dict)),
        key=lambda r: (r.line is None, r.line or 0),
    )


def _rewritten(value: Any, old: str, new: str) -> Any:
    if isinstance(value, str):
        return new if value == old else value.replace(old, new)
    if isinstance(value, dict):
        return {k: _rewritten(v, old, new) for k, v in value.items()}
    if isinstance(value, list):
        return [_rewritten(v, old, new) for v in value]
    return value


def rebuild(session: UIRSession, new_id: str, *, cwd: str, version: str) -> Imported:
    """The rollout text for `session` under `new_id`."""
    if session.source.agent == "codex":
        records = native_records(session)
        if not records:
            raise CannotImport("The package holds none of the records Codex wrote, so there is nothing to rebuild.")
        old = session.source.native_id
        lines = [_rewritten(dict(r.data), old, new_id) for r in records]
        text = "".join(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n" for d in lines)
        return Imported(content=text.encode(), records=len(lines))
    turns, report = turns_of(session, target="codex")
    if not turns:
        raise CannotImport("The session has no messages to carry over.")
    now = datetime.now(UTC)
    lines = [
        {
            "ordinal": 0,
            "timestamp": _stamp(now),
            "type": "session_meta",
            "payload": {
                "id": new_id,
                "session_id": new_id,
                "timestamp": _stamp(now),
                "cwd": cwd,
                "originator": "codex-tui",
                "source": "cli",
                "thread_source": "user",
                "cli_version": version,
                "model_provider": "openai",
            },
        }
    ]
    for turn in turns:
        text = "\n\n".join(p.text for p in turn.parts if isinstance(p, Text))
        if not text:
            continue
        kind = "output_text" if turn.role == "assistant" else "input_text"
        lines.append(
            {
                "ordinal": len(lines),
                "timestamp": _stamp(now),
                "type": "response_item",
                "payload": {"type": "message", "role": turn.role, "content": [{"type": kind, "text": text}]},
            }
        )
    out = "".join(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n" for d in lines)
    return Imported(content=out.encode(), records=len(lines), notes=report.lines())
