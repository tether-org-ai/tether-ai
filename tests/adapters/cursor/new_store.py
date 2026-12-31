"""Chats in the desktop app's newer store, `~/.grok/agent-host-daemon`, made from the recorded CLI sessions.

The app keeps the same blobs there and splits the root (docs/formats/cursor.md): the messages and turns are numbered
rows, and what is left of the root comes after a header that names the rows. This is that split, done as the app's own
background service does it.
"""

import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from tests.adapters.sdk_cursor_sessions import SESSIONS, root_and_blobs
from tether.adapters.sdk import protobuf

PROMPT, TURN = "agentHost:prompt:", "agentHost:turns:"


def sessions_of(home: Path) -> Path:
    return home / ".grok" / "agent-host-daemon" / "sessions"


def split(root: bytes, **header: Any) -> tuple[bytes, list[bytes], list[bytes]]:
    """A root as the newer store keeps it, with the message and turn rows it names."""
    top = protobuf.fields(root)
    messages = [v for v in protobuf.repeated(top, 1) if isinstance(v, bytes)]
    turns = [v for v in protobuf.repeated(top, 8) if isinstance(v, bytes)]
    listed, last = messages[2:], turns[-1:]
    said = {
        "version": 1,
        "promptPrefix": [m.hex() for m in messages[:2]],
        "summarySlot": [],
        "body": [0, len(listed)],
        **({"lastTurn": last[0].hex()} if last else {}),
        "turns": [0, len(turns[:-1])],
        "archives": [0, 0],
        "structureId": hashlib.sha256(root).hexdigest(),
        **header,
    }
    head = json.dumps(said).encode()
    rest = protobuf.encode([(n, v) for n, v in top if n not in (1, 8)])
    return len(head).to_bytes(4, "little") + head + rest, listed, turns[:-1]


def add_chat(home: Path, native: str, recorded: str, *, meta: dict[str, Any] | None = None, **header: Any) -> Path:
    """A chat of this id with what a recorded session says. Gives its folder."""
    folder = sessions_of(home) / native
    folder.mkdir(parents=True)
    shutil.copy(SESSIONS / recorded / "session.sqlite", folder / "session.sqlite")
    root, listed, turns = split(root_and_blobs(recorded)[0], **header)
    name = hashlib.sha256(root).hexdigest()
    rows = [(f"agentKv:blob:{name}", root)]
    rows += [(f"{key}{n:012d}", value) for key, ids in ((PROMPT, listed), (TURN, turns)) for n, value in enumerate(ids)]
    with closing(sqlite3.connect(folder / "session.sqlite")) as db:
        db.executemany("INSERT INTO cursorDiskKV (key, value) VALUES (?, ?)", rows)
        db.commit()
    said = json.loads((SESSIONS / recorded / "meta.json").read_text())
    said |= {"sessionId": native, "latestRootBlobIdHex": name, "isArchived": False, **(meta or {})}
    (folder / "meta.json").write_text(json.dumps(said))
    return folder
