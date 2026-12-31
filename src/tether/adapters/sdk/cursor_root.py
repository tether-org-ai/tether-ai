"""The newer form of a conversation's root (docs/formats/cursor.md).

It is a header, and what is left of the older root after it. The messages and turns are not in it: they are numbered
rows of the same table, and the header says which of them count. `whole` puts the older root together again, as Cursor
does itself, so that one reader is enough for both.
"""

import json
import sqlite3
from typing import Any

from tether.adapters.sdk import protobuf
from tether.adapters.sdk.protobuf import Field

VERSION = 1
_LENGTH = 4
_MESSAGES, _TURNS = 1, 8
_MISSING = bytes(32)
"""Named in place of rows that are gone, so that the reader notes that something is missing."""


def header(root: bytes) -> tuple[dict[str, Any], bytes] | None:
    """The header and what follows it, or None for a root of the older form."""
    end = _LENGTH + int.from_bytes(root[:_LENGTH], "little")
    if root[_LENGTH : _LENGTH + 1] != b"{" or end > len(root):
        return None
    try:
        said = json.loads(root[_LENGTH:end])
    except ValueError:
        return None
    return (said, root[end:]) if isinstance(said, dict) and "version" in said else None


def _rows(db: sqlite3.Connection, kind: str, span: object) -> list[bytes]:
    """The blobs that the numbered rows from the first number of `span` up to the second one name."""
    if not isinstance(span, list) or len(span) != 2 or not all(type(n) is int and n >= 0 for n in span):
        raise ValueError("This session's index is damaged.")
    first, end = (f"agentHost:{kind}:{number:012d}" for number in span)
    query = "SELECT value FROM cursorDiskKV WHERE key >= ? AND key < ? ORDER BY key"
    found = [bytes(row[0]) for row in db.execute(query, (first, end)) if isinstance(row[0], bytes)]
    return found if len(found) >= span[1] - span[0] else [*found, _MISSING]


def _names(value: object) -> list[bytes]:
    return [bytes.fromhex(name) for name in value if isinstance(name, str)] if isinstance(value, list) else []


def whole(root: bytes, db: sqlite3.Connection) -> bytes:
    """The root in the older form. Raises ValueError when the header is of a version this does not know."""
    found = header(root)
    if found is None:
        return root
    said, rest = found
    if said["version"] != VERSION:
        raise ValueError(f"This session has version {said['version']} of Cursor's index, which Tether.ai can't read.")
    messages = [
        *_names(said.get("promptPrefix")),
        *_names(said.get("summarySlot")),
        *_rows(db, "prompt", said.get("body")),
    ]
    turns = [*_rows(db, "turns", said.get("turns")), *_names([said.get("lastTurn")])]
    lists: list[Field] = [*((_MESSAGES, name) for name in messages), *((_TURNS, name) for name in turns)]
    return protobuf.encode(lists) + rest
