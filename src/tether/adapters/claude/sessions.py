"""List Claude Code sessions from transcripts (SDD 5.4, SRS FR-SES-01 and FR-SES-18).

One streaming pass per file tolerates a half-written last line and reads only what a listing needs. The index
caches the result by fingerprint, so a transcript is scanned again only when its file changes.
"""

import json
import re
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tether.adapters.claude.desktop import Pointer
from tether.adapters.sdk.jsonl import read_jsonl
from tether.adapters.sdk.live import pid_alive, read_pid
from tether.adapters.sdk.text import RECENT_SECONDS, any_written_recently, clean_title, parse_time
from tether.domain.identity import SessionRef, Surface
from tether.domain.session import FileStamp, SessionMeta, SessionSource, fingerprint

SURFACES: dict[str, Surface] = {"cli": "cli", "claude-desktop": "desktop", "claude-vscode": "vscode"}
PSEUDO_MODEL = re.compile(r"^<.*>$")  # "<synthetic>": messages Claude Code writes itself, not a model


@dataclass
class TranscriptScan:
    created: datetime | None = None
    updated: datetime | None = None
    cwd: str | None = None
    relocated_cwd: str | None = None
    messages: int = 0
    models: list[str] = field(default_factory=list)
    surfaces: list[Surface] = field(default_factory=list)
    custom_title: str | None = None
    ai_title: str | None = None
    first_prompt: str | None = None
    conversation_records: int = 0
    owner: str | None = None
    """The account Claude Code wrote into the file as the one running the session (`session-owner`, first record)."""


def prompt_text(record: dict[str, Any]) -> str | None:
    """The text of a human prompt, or None for tool results and system-injected messages."""
    if record.get("isMeta"):
        return None
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        texts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
        return "\n".join(texts) if texts else None
    return None


def scan_transcript(path: Path) -> TranscriptScan:
    scan = TranscriptScan()
    last_assistant: object = None  # the message.id of the assistant record just before, to merge split replies
    for record in read_jsonl(path):
        data = record.data
        if data is None:
            continue
        kind = data.get("type")
        if kind == "custom-title" and isinstance(data.get("customTitle"), str):
            scan.custom_title = data["customTitle"]
        elif kind == "ai-title" and isinstance(data.get("aiTitle"), str):
            scan.ai_title = data["aiTitle"]
        elif kind == "relocated" and isinstance(data.get("relocatedCwd"), str):
            scan.relocated_cwd = data["relocatedCwd"]
        elif kind == "session-owner" and scan.owner is None and isinstance(data.get("accountUuid"), str):
            scan.owner = data["accountUuid"]
        if kind not in {"user", "assistant", "attachment", "system"}:
            continue
        scan.conversation_records += 1
        when = parse_time(data.get("timestamp"))
        if when:
            scan.created = min(scan.created, when) if scan.created else when
            scan.updated = max(scan.updated, when) if scan.updated else when
        if scan.cwd is None and isinstance(data.get("cwd"), str):
            scan.cwd = data["cwd"]
        surface = (
            SURFACES.get(data["entrypoint"], data["entrypoint"]) if isinstance(data.get("entrypoint"), str) else None
        )
        if surface and surface not in scan.surfaces:
            scan.surfaces.append(surface)
        if kind == "user":
            last_assistant = None
            text = prompt_text(data)
            if text is not None:
                scan.messages += 1
                if scan.first_prompt is None and text.strip():
                    scan.first_prompt = text
        elif kind == "assistant":
            message = data.get("message") or {}
            message_id = message.get("id")
            if message_id is None or message_id != last_assistant:
                scan.messages += 1
            last_assistant = message_id
            model = message.get("model")
            if isinstance(model, str) and model and not PSEUDO_MODEL.match(model) and model not in scan.models:
                scan.models.append(model)
    return scan


def transcripts(root: Path) -> Iterator[Path]:
    """Every session transcript of a config folder: projects/<encoded-cwd>/<id>.jsonl (sub-agent files sit deeper)."""
    projects = root / "projects"
    if projects.is_dir():
        for folder in sorted(projects.iterdir()):
            if folder.is_dir():
                yield from sorted(folder.glob("*.jsonl"))


def meta_for(
    path: Path,
    profile_id: str,
    agent: str,
    *,
    live: bool = False,
    pointers: Sequence[Pointer] = (),
    earlier: Sequence[Path] = (),
    account_uuid: str | None = None,
) -> SessionMeta | None:
    """The listing entry for one transcript, or None when it holds no conversation.

    `pointers` are the Desktop pointers that open this transcript (ADR-10): they add their title, their file to the
    sources and their account to `listed_in`. `earlier` are the transcripts the same Desktop session has left behind:
    files of this session, not sessions.
    """
    scan = scan_transcript(path)
    if scan.conversation_records == 0:
        return None
    stat = path.stat()
    stamp = datetime.fromtimestamp(stat.st_mtime, tz=UTC)
    created = scan.created or stamp
    updated = max(scan.updated or stamp, created)
    newest = max(pointers, key=lambda p: p.last_activity or datetime.min.replace(tzinfo=UTC), default=None)
    pointer_title = newest.title if newest else None
    first_prompt = clean_title(scan.first_prompt) if scan.first_prompt else None
    title = scan.custom_title or pointer_title or scan.ai_title or first_prompt
    stamps = [FileStamp(path=path, size=stat.st_size, mtime_ns=stat.st_mtime_ns)]
    stamps += [p.stamp for p in pointers if p.stamp]
    stamps += [FileStamp(path=p, size=(old := p.stat()).st_size, mtime_ns=old.st_mtime_ns) for p in earlier]
    return SessionMeta(
        ref=SessionRef(agent=agent, profile_id=profile_id, native_id=path.stem),
        title=clean_title(title) if title else None,
        cwd=Path(folder) if (folder := scan.relocated_cwd or scan.cwd) else None,
        created_at=created,
        updated_at=updated,
        message_count=scan.messages,
        size_bytes=stat.st_size,
        models=scan.models,
        surfaces=scan.surfaces,
        account_uuid=scan.owner or account_uuid,
        archived=bool(pointers) and all(p.archived for p in pointers),
        listed_in=sorted({p.profile_id for p in pointers}),
        sources=[
            SessionSource(role="transcript", path=path),
            *(SessionSource(role="pointer", path=p.path) for p in pointers),
            *(SessionSource(role="earlier", path=p) for p in earlier),
        ],
        fingerprint=fingerprint(stamps),
        live=live,
    )


def live_session_ids(root: Path) -> set[str]:
    """Sessions with a running Claude Code process: sessions/<pid>.json with a live pid (.key files are never read)."""
    found: set[str] = set()
    folder = root / "sessions"
    if not folder.is_dir():
        return found
    for path in folder.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        pid, session = (
            data.get("pid") if isinstance(data, dict) else None,
            data.get("sessionId") if isinstance(data, dict) else None,
        )
        if isinstance(pid, int) and isinstance(session, str) and pid_alive(pid):
            found.add(session)
    return found


def recently_written(
    root: Path,
    now: float | None = None,
    window: float = RECENT_SECONDS,
    ignore: Collection[Path] = (),
    only: Collection[str] | None = None,
) -> bool:
    """Any transcript changed within the last few seconds: something is probably writing to it. Transcripts in
    `ignore` were last written by Tether.ai, so they do not count. With `only`, just the transcripts of those sessions
    are looked at."""
    found = (p for p in transcripts(root) if p not in ignore and (only is None or p.stem in only))
    return any_written_recently(found, now, window)


def claimed_sessions(root: Path) -> dict[str, int]:
    """The session each running-process file (sessions/<pid>.json) names, with its pid, alive or not. The `.key` files
    beside them hold a token and are never read."""
    found: dict[str, int] = {}
    folder = root / "sessions"
    if not folder.is_dir():
        return found
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        pid, session = (data.get("pid"), data.get("sessionId")) if isinstance(data, dict) else (None, None)
        if isinstance(pid, int) and isinstance(session, str):
            found[session] = pid
    return found


def claimed_pids(root: Path) -> list[int]:
    """The pids that session files (sessions/<pid>.json) and editor lock files (ide/*.lock) name, alive or not."""
    names = [*sorted((root / "sessions").glob("*.json")), *sorted((root / "ide").glob("*.lock"))]
    return [pid for pid in (read_pid(path) for path in names) if pid is not None]
