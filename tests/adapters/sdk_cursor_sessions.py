"""The recorded Cursor CLI sessions, for the tests of the reader the two Cursor adapters share."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from tether.adapters.sdk.cursor_blobs import Blobs, Conversation, read_conversation

SESSIONS = Path(__file__).parents[1] / "fixtures/home/cursor-cli/2.0.21/.grok/agent-host/sessions"
PLAIN = "00000001-0000-4000-8000-000000000001"
TOOLS = "00000002-0000-4000-8000-000000000002"
FAILED = "00000003-0000-4000-8000-000000000003"
PLAN = "00000005-0000-4000-8000-000000000005"
PICTURE = "00000007-0000-4000-8000-000000000007"
COMPACTED = "00000008-0000-4000-8000-000000000008"
FORK = "a7f0040e-2cc3-41ef-a66f-22b15fdbc7ca"
CHILD = "44d8a9af-5d6c-4dce-a80b-f78078ddfbb2"


def root_and_blobs(session: str) -> tuple[bytes, dict[str, bytes]]:
    folder = SESSIONS / session
    root = json.loads((folder / "meta.json").read_text())["latestRootBlobIdHex"]
    with closing(sqlite3.connect(f"file:{folder / 'session.sqlite'}?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT key, value FROM cursorDiskKV WHERE key LIKE 'agentKv:blob:%'").fetchall()
    blobs = {key.rsplit(":", 1)[1]: bytes(value) for key, value in rows}
    return blobs[root], blobs


def read(session: str, *, without: tuple[str, ...] = ()) -> Conversation:
    """The conversation of a recorded session, with these blobs missing."""
    root, blobs = root_and_blobs(session)
    for blob in without:
        del blobs[blob]
    return read_conversation(root, Blobs(blobs.get, lambda: blobs.values()))
