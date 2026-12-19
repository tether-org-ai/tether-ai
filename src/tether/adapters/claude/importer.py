"""Write a session from a package into Claude Code, as a new transcript (FR-SHR-04).

From the same agent the package holds every native record with its line in the file, so the transcript is rebuilt from
them: the same bytes of meaning, in the same order, under a new session id. Nothing is rebuilt from the generic form,
so signed thinking blocks and records Tether.ai does not read come through as they were."""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tether.domain.uir import RawRecord, UIRSession

FORMAT = "claude-jsonl"
_UNSAFE = re.compile(r"[^A-Za-z0-9]")


class CannotImport(ValueError):
    """The package holds nothing this agent can be given. The message says why, for a person."""


@dataclass(frozen=True)
class Imported:
    content: bytes
    records: int
    notes: list[str] = field(default_factory=list)


def project_folder_name(cwd: str) -> str:
    """How Claude Code names a project's folder under `projects/`: every character that is not a letter or a digit
    becomes a dash."""
    return _UNSAFE.sub("-", cwd)


def native_records(session: UIRSession) -> list[RawRecord]:
    """Every Claude record the package kept, in the order they were in the file."""
    found = [m.native for m in session.messages if m.native is not None]
    found += session.passthrough
    records = [r for r in found if r.format == FORMAT and isinstance(r.data, dict)]
    return sorted(records, key=lambda r: (r.line is None, r.line or 0))


def rebuild(session: UIRSession, new_id: str, title: str | None) -> Imported:
    """The transcript text for `session` under `new_id`. Raises `CannotImport` when the package came from another
    agent or holds no Claude records."""
    if session.source.agent != "claude":
        raise CannotImport("This session was written by another agent; adding it to Claude Code comes later.")
    records = native_records(session)
    if not records:
        raise CannotImport("The package holds none of the records Claude Code wrote, so there is nothing to rebuild.")
    lines: list[dict[str, Any]] = []
    for record in records:
        data = dict(record.data)
        if "sessionId" in data:
            data["sessionId"] = new_id
        lines.append(data)
    if title:
        lines.append({"type": "custom-title", "customTitle": title, "sessionId": new_id})
    text = "".join(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n" for d in lines)
    return Imported(content=text.encode(), records=len(lines))


def transcript_path(root: Path, cwd: str, new_id: str) -> Path:
    return root / "projects" / project_folder_name(cwd) / f"{new_id}.jsonl"
