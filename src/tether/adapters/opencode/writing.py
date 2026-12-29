"""The rows of a session, for the plans that add, change or delete one (SDD 5.7, ADR-17).

Nothing here writes: each function gives SQL statements, and the engine runs them in one transaction, keeps the rows
they change and puts them back on undo. A new session gets the rows OpenCode's own `session import` writes.
"""

import json
import secrets
import sqlite3
import string
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from tether.adapters.opencode.projects import project_of
from tether.adapters.sdk.sqlite import Statement, insert_row, stamp_of, table_names

_LETTERS = string.digits + string.ascii_uppercase + string.ascii_lowercase
_BITS = 0xFFFFFFFFFFFF
_FIRST = ("amber", "brave", "calm", "clear", "eager", "gentle", "keen", "lucky", "quiet", "silver", "swift", "warm")
_SECOND = (
    "brook",
    "cedar",
    "comet",
    "falcon",
    "harbor",
    "island",
    "lantern",
    "maple",
    "meadow",
    "otter",
    "ridge",
    "sail",
)


@dataclass(frozen=True)
class NewMessage:
    type: str
    created: int
    data: dict[str, Any]


def as_json(value: Any) -> str:
    """JSON as OpenCode writes it."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _tail() -> str:
    return "".join(secrets.choice(_LETTERS) for _ in range(14))


def session_id(now: int) -> str:
    """An id of OpenCode's kind. Its number counts down, so that the newest session sorts first."""
    return f"ses_{~(now * 0x1000 + 1) & _BITS:012x}{_tail()}"


def message_id(created: int, number: int) -> str:
    return f"msg_{(created * 0x1000 + number % 0x1000) & _BITS:012x}{_tail()}"


def _count(value: object) -> float:
    return value if isinstance(value, int | float) and not isinstance(value, bool) else 0


def _totals(messages: Iterable[NewMessage]) -> dict[str, float]:
    """What the session cost, from its messages."""
    out: dict[str, float] = dict.fromkeys(
        ("cost", "tokens_input", "tokens_output", "tokens_reasoning", "tokens_cache_read", "tokens_cache_write"), 0
    )
    for message in messages:
        out["cost"] += _count(message.data.get("cost"))
        tokens = message.data.get("tokens")
        tokens = tokens if isinstance(tokens, dict) else {}
        cache = tokens.get("cache")
        cache = cache if isinstance(cache, dict) else {}
        for name in ("input", "output", "reasoning"):
            out[f"tokens_{name}"] += _count(tokens.get(name))
        for name in ("read", "write"):
            out[f"tokens_cache_{name}"] += _count(cache.get(name))
    return out


def _model(messages: Iterable[NewMessage]) -> str | None:
    """The model the person switched to last, which is the one the session goes on with."""
    chosen = [m.data.get("model") for m in messages if m.type == "model-switched"]
    if not chosen or not isinstance(chosen[-1], dict):
        return None
    return as_json({**chosen[-1], "variant": chosen[-1].get("variant", "default")})


def message_stamp(rows: Iterable[dict[str, Any]]) -> str:
    """What stays the same while nobody goes on with the session or edits it."""
    return stamp_of({k: v for k, v in row.items() if k != "time_updated"} for row in rows)


def new_session(
    db: sqlite3.Connection,
    native: str,
    messages: Sequence[NewMessage],
    ids: Sequence[str],
    *,
    cwd: str,
    title: str | None,
    version: str,
    created: int,
    now: int,
) -> tuple[list[Statement], str]:
    """The statements that add the session, and the stamp its conversation will have."""
    project = project_of(db, cwd, now)
    prompts = [m.created for m in messages if m.type == "user"]
    ended = [m for m in messages if m.type == "idle"]
    session = {
        "id": native,
        "project_id": project.id,
        "slug": f"{secrets.choice(_FIRST)}-{secrets.choice(_SECOND)}",
        "directory": cwd,
        "path": project.path,
        "title": title,
        "version": version,
        **_totals(messages),
        "model": _model(messages),
        "time_created": created,
        "time_updated": now,  # a session that was just added is at the top of the list
        "time_busy": prompts[-1] if prompts else None,
        "time_idle": ended[-1].created if ended else now,
        "idle_outcome": ended[-1].data.get("outcome", "succeeded") if ended else "succeeded",
    }
    rows = [
        {
            "id": own,
            "session_id": native,
            "type": message.type,
            "seq": seq,
            "time_created": message.created,
            "time_updated": now,
            "data": as_json(message.data),
        }
        for seq, (own, message) in enumerate(zip(ids, messages, strict=True), 1)
    ]
    statements = [
        *project.rows,
        insert_row("session_v2", session),
        *(insert_row("session_message", row) for row in rows),
        insert_row("event_sequence", {"aggregate_id": native, "seq": len(rows), "owner_id": None}),
    ]
    return statements, message_stamp(rows)


def missing_for_writing(db: sqlite3.Connection) -> list[str]:
    """What a write needs and this version of OpenCode does not have."""
    needed = {"session_v2", "session_message", "event_sequence", "project", "worktree"}
    return sorted(needed - set(table_names(db)))
