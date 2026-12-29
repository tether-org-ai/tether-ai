"""A fake agent that keeps every session in one SQLite database, next to a table of credentials, the way OpenCode does.
It is what a third agent's adapter has to look like: nothing outside this file knows it."""

import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from tether.adapters.sdk.forking import ForkDraft, ImportDraft, UnknownSelection
from tether.adapters.sdk.shell import command_line
from tether.adapters.sdk.sqlite import Statement, insert_row, read_tables, stamp_of
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.operations import FileAction
from tether.domain.paths import PathRewrite
from tether.domain.session import RowStamp, SessionMeta, SessionSource, fingerprint
from tether.domain.transfer import Target, Text, turns_of
from tether.domain.uir import TextBlock, UIRMessage, UIRSession, UIRSource

TOKEN = "tok-" + "planted-credential-0123456789"
"""Must never leave the database: not in the data folder, a snapshot, a log or an answer."""
TABLES = ("session", "message")
START = 1_797_000_000_000


def make_database(root: Path, sessions: int = 2, messages: int = 3) -> Path:
    """The agent's database, in WAL mode, with a credential in it."""
    path = root / "agent.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(
            """
            CREATE TABLE session (id TEXT PRIMARY KEY, title TEXT, cwd TEXT, time_created INTEGER,
                                  time_updated INTEGER);
            CREATE TABLE message (id TEXT PRIMARY KEY, session_id TEXT, seq INTEGER, role TEXT, data TEXT);
            CREATE TABLE credential (id TEXT PRIMARY KEY, value TEXT);
            """
        )
        db.execute("INSERT INTO credential VALUES ('c1', ?)", (TOKEN,))
        for number in range(sessions):
            native = f"ses-{number:08d}"
            at = START + number * 60_000
            db.execute(
                "INSERT INTO session VALUES (?, ?, ?, ?, ?)", (native, f"Session {number}", "/work/demo", at, at)
            )
            for seq in range(messages):
                role = "user" if seq % 2 == 0 else "assistant"
                text = f"message {seq} of session {number}, about /work/demo/file.py"
                db.execute(
                    "INSERT INTO message VALUES (?, ?, ?, ?, ?)",
                    (f"msg-{number:04d}-{seq:04d}", native, seq, role, json.dumps({"text": text})),
                )
        db.commit()
    return path


def add_message(path: Path, native: str, text: str) -> None:
    """The agent itself goes on with one session."""
    with closing(sqlite3.connect(path)) as db:
        (last,) = db.execute("SELECT max(seq) FROM message WHERE session_id = ?", (native,)).fetchone()
        db.execute(
            "INSERT INTO message VALUES (?, ?, ?, 'user', ?)",
            (f"{native}-added-{last + 1}", native, last + 1, json.dumps({"text": text})),
        )
        db.execute("UPDATE session SET time_updated = time_updated + 1000 WHERE id = ?", (native,))
        db.commit()


def _when(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


class DatabaseAdapter:
    id = "rowbase"

    def __init__(self, root: Path) -> None:
        self.root = root
        self.database = root / "agent.db"
        self.tested_versions = ["1.0.0"]
        self.capabilities = {"sessions.read", "sessions.write", "skills.read", "mcp.read", "accounts"}
        self.reads: list[str] = []
        """Every session that was read whole, in order."""

    def detect(self) -> list[Profile]:
        return [Profile(id="rowbase:main", agent=self.id, kind="config-dir", root=self.root)]

    def installed_version(self) -> str | None:
        return "1.0.0"

    def is_live(self, profile: Profile) -> bool:
        return False

    def account(self, profile: Profile) -> AccountInfo | None:
        return None

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        found = read_tables(
            self.database,
            TABLES,
            lambda db: db.execute(
                "SELECT s.*, count(m.id) AS messages, max(m.seq) AS last, sum(length(m.data)) AS size"
                " FROM session s LEFT JOIN message m ON m.session_id = s.id GROUP BY s.id ORDER BY s.id"
            ).fetchall(),
        )
        for row in found:
            yield SessionMeta(
                ref=SessionRef(agent=self.id, profile_id=profile.id, native_id=row["id"]),
                title=row["title"],
                cwd=Path(row["cwd"]),
                created_at=_when(row["time_created"]),
                updated_at=_when(row["time_updated"]),
                message_count=row["messages"],
                size_bytes=row["size"] or 0,
                surfaces=["cli"],
                sources=[SessionSource(role="transcript", path=self.database, db_row=row["id"])],
                fingerprint=fingerprint(
                    [RowStamp(path=self.database, row=row["id"], version=f"{row['time_updated']}:{row['last']}")],
                    row["title"],
                ),
            )

    def read_session(self, ref: SessionRef) -> UIRSession:
        self.reads.append(ref.native_id)

        def look(db: sqlite3.Connection) -> tuple[sqlite3.Row | None, list[sqlite3.Row]]:
            return (
                db.execute("SELECT * FROM session WHERE id = ?", (ref.native_id,)).fetchone(),
                db.execute("SELECT * FROM message WHERE session_id = ? ORDER BY seq", (ref.native_id,)).fetchall(),
            )

        session, messages = read_tables(self.database, TABLES, look)
        if session is None:
            raise KeyError(ref.native_id)
        return UIRSession(
            id=ref.key,
            source=UIRSource(agent=self.id, native_id=ref.native_id),
            title=session["title"],
            cwd=session["cwd"],
            created_at=_when(session["time_created"]),
            updated_at=_when(session["time_updated"]),
            messages=[
                UIRMessage(
                    id=m["id"],
                    parent_id=messages[i - 1]["id"] if i else None,
                    role=m["role"],
                    blocks=[TextBlock(text=json.loads(m["data"])["text"])],
                )
                for i, m in enumerate(messages)
            ],
        )

    # --- changes: rows of the database, and never a copy of it ----------------------------------

    def _change(self, statements: list[Statement]) -> list[FileAction]:
        return [FileAction(kind="sqlite", path=self.database, sql=statements, private=True)]

    def _messages(self, native: str) -> list[sqlite3.Row]:
        return read_tables(
            self.database,
            TABLES,
            lambda db: db.execute("SELECT * FROM message WHERE session_id = ? ORDER BY seq", (native,)).fetchall(),
        )

    def plan_delete(self, meta: SessionMeta) -> list[FileAction]:
        native = meta.ref.native_id
        return self._change(
            [
                ("DELETE FROM message WHERE session_id = ?", (native,)),
                ("DELETE FROM session WHERE id = ?", (native,)),
            ]
        )

    def plan_rename(self, meta: SessionMeta, title: str) -> list[FileAction]:
        return self._change([("UPDATE session SET title = ? WHERE id = ?", (title, meta.ref.native_id))])

    def plan_edit(self, meta: SessionMeta, message: str, text: str, block: int) -> tuple[list[FileAction], str]:
        row = next((m for m in self._messages(meta.ref.native_id) if m["id"] == message), None)
        if row is None:
            raise UnknownSelection([message])
        if block != 0:
            raise ValueError("This message has no such text.")
        change = ("UPDATE message SET data = ? WHERE id = ? AND data = ?", (json.dumps({"text": text}), message))
        return self._change([(change[0], (*change[1], row["data"]))]), row["role"]

    def _new_session(
        self, native: str, title: str | None, cwd: str, messages: list[tuple[str, str]]
    ) -> tuple[list[Statement], str]:
        """The rows of a session with these messages (role, data), and what their stamp will be."""
        rows = [
            {"id": f"msg-{native}-{seq:04d}", "session_id": native, "seq": seq, "role": role, "data": data}
            for seq, (role, data) in enumerate(messages)
        ]
        now = time.time_ns() // 1_000_000  # a session that was just written is at the top of the agent's list
        session = {"id": native, "title": title, "cwd": cwd, "time_created": START, "time_updated": now}
        return [insert_row("session", session), *(insert_row("message", r) for r in rows)], stamp_of(rows)

    def plan_fork(
        self,
        meta: SessionMeta,
        new_id: str,
        remove: set[str],
        trim: set[str],
        title: str | None,
        rewrite: PathRewrite | None = None,
    ) -> ForkDraft:
        rows = self._messages(meta.ref.native_id)
        if unknown := sorted((remove | trim) - {m["id"] for m in rows}):
            raise UnknownSelection(unknown)
        kept = [(m["role"], m["data"]) for m in rows if m["id"] not in remove]
        cwd = str(meta.cwd)
        if rewrite is not None:
            cwd, kept = rewrite.new, [(role, json.dumps(rewrite(json.loads(data)))) for role, data in kept]
        native = f"ses-{new_id[:8]}"  # this agent makes its own kind of id
        statements, _stamp = self._new_session(native, title, cwd, kept)
        return ForkDraft(native, self._change(statements), len(rows) - len(kept), 0, 0, 0)

    def _carried(self, session: UIRSession) -> list[tuple[str, str]]:
        turns, _report = turns_of(session, target=Target())
        return [(t.role, json.dumps({"text": p.text})) for t in turns for p in t.parts if isinstance(p, Text)]

    def plan_import(
        self,
        session: UIRSession,
        profile: Profile,
        cwd: str,
        new_id: str,
        title: str | None,
        closing_note: str | None = None,
    ) -> ImportDraft:
        native = f"ses-{new_id[:8]}"
        statements, stamp = self._new_session(native, title, cwd, self._carried(session))
        return ImportDraft(native, self._change(statements), stamp=stamp)

    def plan_reimport(
        self,
        session: UIRSession,
        profile: Profile,
        existing: SessionMeta,
        cwd: str,
        closing_note: str | None = None,
    ) -> ImportDraft:
        native = existing.ref.native_id
        statements, stamp = self._new_session(native, existing.title, cwd, self._carried(session))
        (delete,) = self.plan_delete(existing)
        return ImportDraft(native, self._change([*(delete.sql or []), *statements]), stamp=stamp)

    def conversation_stamp(self, meta: SessionMeta) -> str | None:
        rows = self._messages(meta.ref.native_id)
        return stamp_of([dict(r) for r in rows]) if rows else None

    def resume_command(self, ref: SessionRef) -> str:
        return f"rowbase resume {ref.native_id}"

    def start_command(
        self, profile: Profile, folder: str, *, session: str | None = None, prompt: str | None = None
    ) -> str | None:
        return command_line(folder, ["rowbase", *(("resume", session) if session else ()), prompt])

    def list_skills(self, profile: Profile) -> list[Skill]:
        return []

    def read_mcp(self, profile: Profile) -> list[McpEntry]:
        return []

    def config_sources(self, profile: Profile) -> list[Path]:
        return [self.root / "config.json"]
