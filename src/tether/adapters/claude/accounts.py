"""Move or copy a Claude Desktop session to another account (FR-ACC-04, FR-ACC-07, SDD 8).

A Desktop session is a pointer file in the account's folder next to a transcript in the Claude Code store. Moving takes
the pointer from one account folder to another and leaves the transcript where it is. Copying makes the second account
its own session: new transcripts under new ids, and a new pointer that names them. Nothing here writes: it returns
actions."""

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from tether.adapters.claude.fork import fork_transcript
from tether.domain.operations import FileAction
from tether.infra.fingerprint import state_of

RESET_FIELDS = ("remoteMcpServersConfig", "connectorKeyHolders", "publishedArtifacts", "prs")
"""Pointer fields that belong to the account (its connectors, its published work), so a copy starts without them."""


KEPT_FROM_TEMPLATE = ("recordKind", "model", "effort")
"""What a new pointer takes from a pointer the account already has: how Desktop records a session (`recordKind`) and
the model and effort it starts one with. Everything else in a pointer is about one session, so a new one begins
without it. The permission mode is never taken: a conversation from another agent asks before it acts."""


@dataclass(frozen=True)
class CopyDraft:
    actions: list[FileAction]
    new_cli_id: str
    new_local_id: str
    notes: list[str] = field(default_factory=list)


def new_pointer(
    template: dict[str, Any] | None, *, local_id: str, cli_id: str, cwd: str, title: str, now: datetime
) -> bytes:
    """The pointer that lists a transcript Tether.ai wrote in a Desktop account's sidebar. It carries the session's id,
    the transcript's id, the folder, the title and the time, the model and effort of `template` (a pointer the account
    already has, if any). It is not archived, has no earlier transcripts and none of the account's own fields."""
    stamp = int(now.timestamp() * 1000)
    kept = {} if template is None else {name: template[name] for name in KEPT_FROM_TEMPLATE if name in template}
    data: dict[str, Any] = {
        "recordKind": "ccd",
        **kept,
        "permissionMode": "default",
        "sessionId": local_id,
        "cliSessionId": cli_id,
        "cwd": cwd,
        "originCwd": cwd,
        "createdAt": stamp,
        "lastActivityAt": stamp,
        "lastFocusedAt": stamp,
        "isArchived": False,
        "title": title,
        "titleSource": "user",
        "priorCliSessionIds": [],
    }
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


def move_actions(pointer: Path, target_folder: Path) -> list[FileAction]:
    """The pointer, byte for byte, in the target account, and gone from the source account."""
    destination = target_folder / pointer.name
    if destination.exists():
        raise FileExistsError(f"{destination.name} is already in the target account")
    return [
        FileAction(kind="create", path=destination, content=pointer.read_bytes()),
        FileAction(kind="delete", path=pointer, expected_hash=state_of(pointer)),
    ]


def _swap(value: Any, ids: dict[str, str]) -> Any:
    """`value` with every string that is one of `ids` replaced, wherever it sits."""
    if isinstance(value, str):
        return ids.get(value, value)
    if isinstance(value, list):
        return [_swap(item, ids) for item in value]
    if isinstance(value, dict):
        return {key: _swap(item, ids) for key, item in value.items()}
    return value


def copy_actions(pointer: Path, target_folder: Path, transcripts: dict[str, Path]) -> CopyDraft:
    """A second copy of a session: `transcripts` maps each transcript id the pointer names (`cliSessionId` and
    `priorCliSessionIds`) to its file. Every one is copied to a new id with `sessionId` rewritten in its records, and
    the new pointer names the new ids and has the account's own fields left out."""
    data = json.loads(pointer.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("the pointer is not a JSON object")
    new_local = f"local_{uuid.uuid4()}"
    ids = {old: str(uuid.uuid4()) for old in transcripts}
    ids[pointer.stem] = new_local
    actions: list[FileAction] = []
    for old, path in transcripts.items():
        copied = fork_transcript(path, ids[old], set(), set(), None)
        actions.append(FileAction(kind="create", path=path.with_name(f"{ids[old]}.jsonl"), content=copied.content))
    fresh = _swap(data, ids)
    fresh["sessionId"] = new_local
    for name in RESET_FIELDS:
        fresh.pop(name, None)
    body = json.dumps(fresh, ensure_ascii=False, separators=(",", ":")).encode()
    actions.append(FileAction(kind="create", path=target_folder / f"{new_local}.json", content=body))
    new_cli = ids.get(str(data.get("cliSessionId")), "")
    notes = [
        "The copy is a separate session: later messages in one never reach the other.",
        "Connectors and published work of the first account are not copied.",
    ]
    return CopyDraft(actions=actions, new_cli_id=new_cli, new_local_id=new_local, notes=notes)
