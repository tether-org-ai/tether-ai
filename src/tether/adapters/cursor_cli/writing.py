"""The files and rows of a session, for the plans that change or delete one (docs/formats/cursor.md).

Nothing here writes: each function gives file actions, and the engine carries them out and puts them back on undo.
"""

import json
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from tether.adapters.cursor_cli import store
from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.sqlite import Statement, read_tables
from tether.domain.operations import FileAction
from tether.infra.fingerprint import file_hash, state_of

_LISTING = "agentHost:listingProjection"
_CHILD = "agentHostDaemon:subagentChild:"
_CONFIG = "agentHostDaemon:execConfig:"
_OF_A_SESSION = (_CONFIG, "agentHostDaemon:announcedSkills:")


def as_json(value: Any) -> str:
    """JSON as the CLI writes it."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def daemon(root: Path) -> Path:
    """The database of the CLI's background service."""
    return root / "agent-host" / "data.sqlite"


def _replace(path: Path, content: bytes) -> FileAction:
    if path.is_file():
        return FileAction(kind="replace", path=path, content=content, expected_hash=file_hash(path))
    return FileAction(kind="create", path=path, content=content)


def _items(path: Path) -> dict[str, str]:
    def look(db: sqlite3.Connection) -> dict[str, str]:
        rows = db.execute("SELECT key, value FROM ItemTable")
        return {str(k): v if isinstance(v, str) else bytes(v or b"").decode(errors="replace") for k, v in rows}

    return read_tables(path, {"ItemTable": ("key", "value")}, look)


def _set_item(known: Mapping[str, str], key: str, value: str) -> Statement:
    if key in known:
        return "UPDATE ItemTable SET value = ? WHERE key = ?", (value, key)
    return "INSERT INTO ItemTable (key, value) VALUES (?, ?)", (key, value)


def rename(folder: store.Folder, title: str) -> list[FileAction]:
    """The three places the CLI's own rename changes."""
    meta = {**folder.meta, "title": title}
    items = _items(folder.database)
    try:
        listing = json.loads(items.get(_LISTING, "{}"))
    except ValueError:
        listing = {}
    listing = {**(listing if isinstance(listing, dict) else {}), "title": title}
    return [
        _replace(folder.path / "meta.json", as_json(meta).encode()),
        _replace(folder.path / "grok-manual-title", title.encode()),
        FileAction(kind="sqlite", path=folder.database, sql=[_set_item(items, _LISTING, as_json(listing))]),
    ]


def delete(root_dir: Path, natives: Sequence[str]) -> list[FileAction]:
    """What `agent sessions delete` does: the folder goes, an empty marker stays and the service's rows go."""
    actions: list[FileAction] = []
    for native in natives:
        folder = store.sessions_dir(root_dir) / native
        if not folder.is_dir():
            continue
        check_readable(folder / "meta.json")
        actions.append(FileAction(kind="delete", path=folder, expected_hash=state_of(folder)))
        marker = root_dir / "agent-host" / "deleted-sessions" / native
        if not marker.exists():
            actions.append(FileAction(kind="create", path=marker, content=b""))
    service = daemon(root_dir)
    if service.is_file() and natives:
        statements = list(_delete_rows(natives))
        actions.append(FileAction(kind="sqlite", path=service, sql=statements, private=True))
    return actions


def _delete_rows(natives: Iterable[str]) -> Iterable[Statement]:
    for native in natives:
        keys = [key + native for key in _OF_A_SESSION]
        yield "DELETE FROM ItemTable WHERE key IN (?, ?)", tuple(keys)
        start = f"{_CHILD}{native}:"
        yield "DELETE FROM ItemTable WHERE key >= ? AND key < ?", (start, start[:-1] + ";")
        yield "DELETE FROM cursorDiskKV WHERE key = ?", (f"agentHostDaemon:requestedModel:{native}",)
