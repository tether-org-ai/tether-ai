"""The files and rows of a session, for the plans that add, change or delete one (docs/formats/cursor.md).

Nothing here writes: each function gives file actions, and the engine carries them out and puts them back on undo.
A new session gets what a session of the CLI's own has, with its record that the CLI owns it: without that record the
CLI opens the session and denies it every tool.
"""

import json
import re
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from tether.adapters.cursor_cli.profiles import host_of
from tether.adapters.sdk import cursor_host
from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.sqlite import Statement, read_tables
from tether.domain.operations import FileAction
from tether.infra.fingerprint import file_hash, state_of

OWNER = "grok-tui"
"""The CLI's own name for the program that owns a session."""
_MANIFEST, _LISTING = "agentHost:sessionManifest", "agentHost:listingProjection"
_OWNS, _CHILD = "agentHost:owningClientInstanceId", "agentHostDaemon:subagentChild:"
_CONFIG = "agentHostDaemon:execConfig:"
_OF_A_SESSION = (_CONFIG, "agentHostDaemon:announcedSkills:")
_TABLES = (
    "CREATE TABLE ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)",
    "CREATE TABLE cursorDiskKV (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)",
    "PRAGMA user_version = 1",
)


def as_json(value: Any) -> str:
    """JSON as the CLI writes it."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def daemon(root: Path) -> Path:
    """The database of the CLI's background service."""
    return cursor_host.database_of(host_of(root))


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


def _add_blob(name: str, data: bytes) -> Statement:
    """The bytes are in the statement itself: a plan's parameters are kept as JSON, which has no bytes."""
    return (
        f"INSERT OR IGNORE INTO cursorDiskKV (key, value) VALUES (?, X'{data.hex()}')",  # noqa: S608 - hex digits
        (f"agentKv:blob:{name}",),
    )


def _meta_json(native: str, title: str | None, cwd: str, root: str, created: int, updated: int) -> dict[str, Any]:
    return {
        "schemaVersion": cursor_host.SCHEMA,
        "sessionId": native,
        "origin": "host-native",
        "createdAtMs": created,
        "updatedAtMs": updated,
        **({"title": title} if title else {}),
        "isArchived": False,
        "workspacePaths": [cwd],
        "latestRootBlobIdHex": root,
    }


def _manifest(native: str, root: str, created: int) -> str:
    return as_json(
        {
            "manifestVersion": 1,
            "sessionId": native,
            "latestRootBlobIdHex": root,
            "origin": "host-native",
            "createdAtMs": created,
            "migratedBlobCount": 0,
        }
    )


def _database(native: str, root: str, blobs: Mapping[str, bytes], title: str | None, created: int, now: int) -> bytes:
    """A session's database, built in memory."""
    db = sqlite3.connect(":memory:")
    try:
        for statement in _TABLES:
            db.execute(statement)
        items = {
            _MANIFEST: _manifest(native, root, created),
            _OWNS: as_json(OWNER),
            _LISTING: as_json({"title": title or "", "updatedAtMs": now}),
        }
        db.executemany("INSERT INTO ItemTable (key, value) VALUES (?, ?)", items.items())
        rows = ((f"agentKv:blob:{name}", data) for name, data in blobs.items())
        db.executemany("INSERT INTO cursorDiskKV (key, value) VALUES (?, ?)", rows)
        db.commit()
        return db.serialize()
    finally:
        db.close()


def _project_dir(path: Path, root: Path, cwd: str) -> str:
    """Where the CLI keeps what belongs to a folder. The folder the service already names is taken, since it is the
    host's path even when Tether.ai runs in a container."""
    base = host_of(root) / "projects"
    for key, value in _items(path).items():
        if key.startswith(_CONFIG):
            try:
                base = Path(json.loads(value)["projectDir"]).parent
            except (ValueError, KeyError, TypeError):
                continue
            break
    return str(base / re.sub(r"[^A-Za-z0-9]+", "-", cwd).strip("-"))


def new_session(
    root_dir: Path,
    native: str,
    root: str,
    blobs: Mapping[str, bytes],
    *,
    cwd: str,
    title: str | None,
    created: int,
    now: int,
) -> list[FileAction]:
    """The folder of a new session, and the service's record that the CLI owns it."""
    folder = cursor_host.sessions_dir(host_of(root_dir)) / native
    service = daemon(root_dir)
    owned = {
        "workspacePaths": [cwd],
        "projectDir": _project_dir(service, root_dir, cwd),
        "owningClientInstanceId": OWNER,
    }
    files = {
        "session.sqlite": _database(native, root, blobs, title, created, now),
        "meta.json": as_json(_meta_json(native, title, cwd, root, created, now)).encode(),
        **({"grok-manual-title": title.encode()} if title else {}),  # so that the CLI keeps the name
    }
    return [
        FileAction(kind="mkdir", path=folder),
        *(FileAction(kind="create", path=folder / name, content=content) for name, content in files.items()),
        FileAction(kind="sqlite", path=service, sql=[_set_item({}, _CONFIG + native, as_json(owned))], private=True),
    ]


def rename(folder: cursor_host.Folder, title: str) -> list[FileAction]:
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


def rewritten(
    folder: cursor_host.Folder, root: str, blobs: Mapping[str, bytes], now: int, *, only: bool = False
) -> list[FileAction]:
    """The session with another root. `only`: the new blobs are all it has, as when it is written again."""
    meta = {**folder.meta, "latestRootBlobIdHex": root, "updatedAtMs": now}
    items = _items(folder.database)
    created = meta.get("createdAtMs")
    statements: list[Statement] = [("DELETE FROM cursorDiskKV", ())] if only else []
    statements += [_add_blob(name, data) for name, data in blobs.items()]
    statements.append(_set_item(items, _MANIFEST, _manifest(folder.native_id, root, int(created or now))))
    return [
        FileAction(kind="sqlite", path=folder.database, sql=statements),
        _replace(folder.path / "meta.json", as_json(meta).encode()),
    ]


def delete(root_dir: Path, natives: Sequence[str]) -> list[FileAction]:
    """What `agent sessions delete` does: the folder goes, an empty marker stays and the service's rows go."""
    actions: list[FileAction] = []
    for native in natives:
        folder = cursor_host.sessions_dir(host_of(root_dir)) / native
        if not folder.is_dir():
            continue
        check_readable(folder / "meta.json")
        actions.append(FileAction(kind="delete", path=folder, expected_hash=state_of(folder)))
        marker = host_of(root_dir) / "deleted-sessions" / native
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
