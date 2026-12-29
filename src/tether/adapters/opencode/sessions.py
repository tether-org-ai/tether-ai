"""The list of OpenCode's sessions (docs/formats/opencode.md).

All sessions share one file, so each is stamped by its own rows (SDD 5.7). What needs the messages themselves (how many,
which models) is kept with the stamp, and only a session whose rows changed is read again.

A sub-agent is a session of its own with a `parent_id`. It is not listed: it counts as part of the session that started
it, as Claude Code's and Codex's do, and only when that one is gone is it listed by itself.
"""

import sqlite3
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from tether.adapters.opencode import database
from tether.adapters.opencode.messages import blocks_of, message_rows, model_of, surface_of, when
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import Profile, SessionRef, Surface
from tether.domain.session import RowStamp, SessionMeta, SessionSource, fingerprint
from tether.domain.uir import TextBlock

_LIST = """
SELECT s.id, s.parent_id, s.directory, s.title, s.time_created, s.time_updated, s.time_archived,
       m.messages, m.last, m.changed
FROM session_v2 s
LEFT JOIN (
    SELECT session_id, count(*) AS messages, max(seq) AS last, sum(time_updated) AS changed
    FROM session_message GROUP BY session_id
) m ON m.session_id = s.id
ORDER BY s.time_created, s.id
"""


@dataclass(frozen=True)
class Details:
    """What only the messages say."""

    messages: int
    size: int
    models: list[str]
    surfaces: list[Surface]
    first_prompt: str | None


@dataclass(frozen=True)
class Listed:
    row: sqlite3.Row
    version: str
    details: Details


@dataclass
class SessionList:
    """The sessions of one database. It remembers what it read of each."""

    path: Path
    _known: dict[str, tuple[str, Details]] = field(default_factory=dict)

    def _look(self, db: sqlite3.Connection) -> list[Listed]:
        found: list[Listed] = []
        for row in db.execute(_LIST).fetchall():
            version = ":".join(
                str(row[key]) for key in ("time_updated", "messages", "last", "changed", "time_archived", "directory")
            )
            known = self._known.get(row["id"])
            if known is None or known[0] != version:
                known = (version, _details(db, row["id"]))
                self._known[row["id"]] = known
            found.append(Listed(row, version, known[1]))
        self._known = {item.row["id"]: self._known[item.row["id"]] for item in found}
        return found

    def sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        found = database.read(self.path, self._look)
        ids = {item.row["id"] for item in found}
        children: dict[str, list[Listed]] = defaultdict(list)
        for item in found:
            children[item.row["parent_id"]].append(item)

        def started_by(native: str, seen: frozenset[str] = frozenset()) -> Iterator[Listed]:
            for child in children.get(native, []):
                if child.row["id"] not in seen:
                    yield child
                    yield from started_by(child.row["id"], seen | {child.row["id"]})

        for item in found:
            if item.row["parent_id"] not in ids and item.details.messages:
                yield self._meta(profile, item, list(started_by(item.row["id"])))

    def _meta(self, profile: Profile, item: Listed, agents: list[Listed]) -> SessionMeta:
        row, details = item.row, item.details
        title = row["title"] or details.first_prompt
        return SessionMeta(
            ref=SessionRef(agent=profile.agent, profile_id=profile.id, native_id=row["id"]),
            title=clean_title(title) if title else None,
            cwd=Path(row["directory"]) if row["directory"] else None,
            created_at=when(row["time_created"]),
            updated_at=when(max(row["time_updated"], row["time_created"])),
            message_count=details.messages,
            size_bytes=sum(part.details.size for part in (item, *agents)),
            models=details.models,
            surfaces=details.surfaces,
            archived=row["time_archived"] is not None,
            sources=[SessionSource(role="transcript", path=self.path, db_row=row["id"])],
            fingerprint=fingerprint(
                [RowStamp(path=self.path, row=part.row["id"], version=part.version) for part in (item, *agents)],
                row["title"],
            ),
        )


def _details(db: sqlite3.Connection, native: str) -> Details:
    rows = message_rows(db, native)
    turns = [turn for row in rows if (turn := blocks_of(row)) is not None]
    typed = (b.text for role, blocks in turns if role == "user" for b in blocks if isinstance(b, TextBlock))
    return Details(
        messages=len(turns),
        size=sum(row.size for row in rows),
        models=list(dict.fromkeys(model for row in rows if (model := model_of(row)))),
        surfaces=list(dict.fromkeys(surface for row in rows if (surface := surface_of(row)))) or ["cli"],
        first_prompt=next(typed, None),
    )


def descendants(db: sqlite3.Connection, native: str) -> list[str]:
    """A session's sub-agents and theirs."""
    found = db.execute(
        "WITH RECURSIVE below(id) AS (SELECT id FROM session_v2 WHERE parent_id = ? UNION"
        " SELECT s.id FROM session_v2 s JOIN below b ON s.parent_id = b.id) SELECT id FROM below ORDER BY id",
        (native,),
    )
    return [row["id"] for row in found if row["id"] != native]
