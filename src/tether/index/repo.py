"""Read and write index.db rows (SDD 7.1). Secrets are masked before they reach the index (FR-MCP-03): the index
holds what the screens show, never a clear value."""

import hashlib
import json
import sqlite3
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from tether.domain.extensions import McpEntry, Skill, mask_args, mask_secret, mask_url
from tether.domain.identity import Profile, SessionRef, account_titles, session_key
from tether.domain.session import SessionMeta, SessionSource

TIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


def iso(moment: datetime) -> str:
    """UTC, fixed width: text order is time order, so indexes on these columns sort correctly."""
    return moment.astimezone(UTC).strftime(TIME_FORMAT)


def parse_iso(text: str) -> datetime:
    return datetime.strptime(text, TIME_FORMAT).replace(tzinfo=UTC)


def _key(*parts: object) -> str:
    return hashlib.sha256("\0".join(str(p) for p in parts).encode()).hexdigest()[:16]


def mask_spec(entry: McpEntry) -> str:
    """The server definition as the screens show it: secrets masked, other keys of the native entry listed by name."""
    server = entry.server
    return json.dumps(
        {
            "command": server.command,
            "args": mask_args(server.args),
            "url": mask_url(server.url),
            "env": {k: mask_secret(v.get_secret_value()) for k, v in sorted(server.env.items())},
            "headers": {k: mask_secret(v.get_secret_value()) for k, v in sorted(server.headers.items())},
            "extra_keys": sorted(server.extra),
        },
        sort_keys=True,
    )


class Repo:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    # --- profiles --------------------------------------------------------------------------------

    def upsert_profile(
        self, profile: Profile, *, agent_version: str | None = None, writable: bool = False, now: datetime | None = None
    ) -> None:
        account = profile.account
        self.conn.execute(
            """INSERT INTO profiles (id, agent, kind, root, account_uuid, org_uuid, email, display_name,
                                      org_name, agent_version, writable, detected_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET agent=excluded.agent, kind=excluded.kind, root=excluded.root,
                 account_uuid=excluded.account_uuid, org_uuid=excluded.org_uuid,
                 email=excluded.email, display_name=excluded.display_name, org_name=excluded.org_name,
                 agent_version=excluded.agent_version,
                 writable=excluded.writable, detected_at=excluded.detected_at""",
            (
                profile.id,
                profile.agent,
                profile.kind,
                str(profile.root),
                account.account_uuid if account else None,
                account.org_uuid if account else None,
                account.email if account else None,
                account.display_name if account else None,
                account.org_name if account else None,
                agent_version,
                int(writable),
                iso(now or datetime.now(UTC)),
            ),
        )

        self.refresh_titles()

    def refresh_titles(self) -> None:
        """Give every profile its title: its account's name, or `Account1`, `Account2`... (`account_titles`). The
        numbers depend on which accounts exist, so this runs whenever a profile is added, changed or removed."""
        rows = self.conn.execute("SELECT id, account_uuid, display_name, title FROM profiles").fetchall()
        titles = account_titles((row["id"], row["account_uuid"], row["display_name"]) for row in rows)
        for row in rows:
            if titles[row["id"]] != row["title"]:
                self.conn.execute("UPDATE profiles SET title = ? WHERE id = ?", (titles[row["id"]], row["id"]))

    def profile_ids(self, agent: str | None = None) -> set[str]:
        if agent is None:
            rows = self.conn.execute("SELECT id FROM profiles")
        else:
            rows = self.conn.execute("SELECT id FROM profiles WHERE agent = ?", (agent,))
        return {row["id"] for row in rows}

    def delete_profile(self, profile_id: str) -> None:
        """Remove a profile and, through the cascade, its sessions. Their message text and the profile's skills and
        MCP entries go too."""
        for row in self.conn.execute("SELECT key FROM sessions WHERE profile_id = ?", (profile_id,)).fetchall():
            self._delete_messages(row["key"])
        self.conn.execute("DELETE FROM skills WHERE profile_id = ?", (profile_id,))
        self.conn.execute("DELETE FROM mcp_entries WHERE profile_id = ?", (profile_id,))
        self.conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
        self.refresh_titles()

    # --- sessions --------------------------------------------------------------------------------

    def set_shared(self, key: str, shared_by: str | None, shared_at: str | None) -> None:
        """Who shared the session and when, from the provenance history.db keeps (FR-SHR-06)."""
        self.conn.execute("UPDATE sessions SET shared_by = ?, shared_at = ? WHERE key = ?", (shared_by, shared_at, key))

    def upsert_session(
        self,
        meta: SessionMeta,
        *,
        est_tokens: int | None = None,
        preview: str | None = None,
        now: datetime | None = None,
    ) -> None:
        self.conn.execute(
            """INSERT INTO sessions (key, agent, profile_id, native_id, title, cwd, created_at, updated_at,
                 message_count, size_bytes, est_tokens, preview, models, surfaces, account_uuid, archived, listed_in,
                 history_profiles, sources, fingerprint, indexed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(key) DO UPDATE SET title=excluded.title, cwd=excluded.cwd, created_at=excluded.created_at,
                 updated_at=excluded.updated_at, message_count=excluded.message_count,
                 size_bytes=excluded.size_bytes, est_tokens=excluded.est_tokens, preview=excluded.preview,
                 models=excluded.models,
                 surfaces=excluded.surfaces, account_uuid=excluded.account_uuid, archived=excluded.archived,
                 listed_in=excluded.listed_in, history_profiles=excluded.history_profiles, sources=excluded.sources,
                 fingerprint=excluded.fingerprint,
                 indexed_at=excluded.indexed_at""",
            (
                meta.key,
                meta.ref.agent,
                meta.ref.profile_id,
                meta.ref.native_id,
                meta.title,
                str(meta.cwd) if meta.cwd else None,
                iso(meta.created_at),
                iso(meta.updated_at),
                meta.message_count,
                meta.size_bytes,
                est_tokens,
                preview,
                json.dumps(meta.models),
                json.dumps(meta.surfaces),
                meta.account_uuid,
                int(meta.archived),
                json.dumps(meta.listed_in),
                json.dumps(meta.history_profiles),
                json.dumps([s.model_dump(mode="json") for s in meta.sources]),
                meta.fingerprint,
                iso(now or datetime.now(UTC)),
            ),
        )

    def update_listing(self, meta: SessionMeta, *, now: datetime | None = None) -> None:
        """What the list shows of a session that is known, keeping what comes from reading its text."""
        row = self.conn.execute("SELECT est_tokens, preview FROM sessions WHERE key = ?", (meta.key,)).fetchone()
        self.upsert_session(meta, est_tokens=row["est_tokens"], preview=row["preview"], now=now)

    def session_fingerprints(self, profile_id: str) -> dict[str, str]:
        rows = self.conn.execute("SELECT key, fingerprint FROM sessions WHERE profile_id = ?", (profile_id,))
        return {row["key"]: row["fingerprint"] for row in rows}

    def stored_fingerprint(self, key: str) -> str | None:
        row = self.conn.execute("SELECT fingerprint FROM sessions WHERE key = ?", (key,)).fetchone()
        return row["fingerprint"] if row else None

    def delete_sessions(self, keys: Iterable[str]) -> None:
        for key in keys:
            self._delete_messages(key)
            self.conn.execute("DELETE FROM sessions WHERE key = ?", (key,))

    def current_key(self, key: str) -> str:
        """The key a session is under now. One of a shared history had another key under each profile that shares it,
        and whoever holds such a key still finds the session."""
        if self.conn.execute("SELECT 1 FROM sessions WHERE key = ?", (key,)).fetchone():
            return key
        shared = "SELECT key, agent, native_id, history_profiles FROM sessions WHERE history_profiles != '[]'"
        for row in self.conn.execute(shared):
            for profile_id in json.loads(row["history_profiles"]):
                if session_key(row["agent"], profile_id, row["native_id"]) == key:
                    return str(row["key"])
        return key

    def history_of(self, profile_id: str) -> dict[str, list[str]]:
        """The `history_profiles` of each session a profile lists."""
        rows = self.conn.execute("SELECT key, history_profiles FROM sessions WHERE profile_id = ?", (profile_id,))
        return {row["key"]: json.loads(row["history_profiles"]) for row in rows}

    def set_history(self, key: str, profiles: Sequence[str]) -> None:
        self.conn.execute("UPDATE sessions SET history_profiles = ? WHERE key = ?", (json.dumps(list(profiles)), key))

    def get_session(self, key: str) -> SessionMeta | None:
        row = self.conn.execute("SELECT * FROM sessions WHERE key = ?", (self.current_key(key),)).fetchone()
        return self._meta(row) if row else None

    def archived_keys(self, profile_id: str) -> set[str]:
        rows = self.conn.execute("SELECT key FROM sessions WHERE profile_id = ? AND archived = 1", (profile_id,))
        return {row["key"] for row in rows}

    def set_archived(self, key: str, archived: bool) -> None:
        self.conn.execute("UPDATE sessions SET archived = ? WHERE key = ?", (int(archived), key))

    @staticmethod
    def _meta(row: sqlite3.Row) -> SessionMeta:
        return SessionMeta(
            ref=SessionRef(agent=row["agent"], profile_id=row["profile_id"], native_id=row["native_id"]),
            title=row["title"],
            cwd=Path(row["cwd"]) if row["cwd"] else None,
            created_at=parse_iso(row["created_at"]),
            updated_at=parse_iso(row["updated_at"]),
            message_count=row["message_count"],
            size_bytes=row["size_bytes"],
            models=json.loads(row["models"]),
            surfaces=json.loads(row["surfaces"]),
            account_uuid=row["account_uuid"],
            archived=bool(row["archived"]),
            listed_in=json.loads(row["listed_in"]),
            history_profiles=json.loads(row["history_profiles"]),
            sources=[SessionSource.model_validate(s) for s in json.loads(row["sources"])],
            fingerprint=row["fingerprint"],
        )

    # --- message text ----------------------------------------------------------------------------

    def replace_messages(self, session_key: str, rows: Sequence[tuple[str, str, str, str]]) -> None:
        """Replace a session's searchable text. Rows are (message_id, role, timestamp, text)."""
        self._delete_messages(session_key)
        if not rows:
            return
        first = self.conn.execute("SELECT coalesce(max(last_row), 0) + 1 FROM message_rows").fetchone()[0]
        self.conn.executemany(
            "INSERT INTO messages_fts (rowid, text, session_key, message_id, role, ts) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (n, text, session_key, message_id, role, ts)
                for n, (message_id, role, ts, text) in enumerate(rows, first)
            ],
        )
        self.conn.execute("INSERT INTO message_rows VALUES (?, ?, ?)", (session_key, first, first + len(rows) - 1))

    def _delete_messages(self, session_key: str) -> None:
        """Remove a session's text by its rows (see `message_rows` in the schema)."""
        found = self.conn.execute(
            "DELETE FROM message_rows WHERE session_key = ? RETURNING first_row, last_row", (session_key,)
        ).fetchone()
        if found:
            self.conn.execute("DELETE FROM messages_fts WHERE rowid BETWEEN ? AND ?", tuple(found))

    # --- skills and MCP --------------------------------------------------------------------------

    def replace_skills(self, profile_id: str, skills: Iterable[Skill], now: datetime | None = None) -> None:
        stamp = iso(now or datetime.now(UTC))
        self.conn.execute("DELETE FROM skills WHERE profile_id = ?", (profile_id,))
        self.conn.executemany(
            """INSERT OR REPLACE INTO skills (key, agent, profile_id, scope, project, name, description, path,
                                               content_hash, plugin, place, indexed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    _key(s.agent, s.profile_id, s.scope, s.project, s.name, s.path),
                    s.agent,
                    s.profile_id,
                    s.scope,
                    str(s.project) if s.project else None,
                    s.name,
                    s.description,
                    str(s.path),
                    s.content_hash,
                    s.plugin,
                    str(s.place) if s.place else None,
                    stamp,
                )
                for s in skills
            ],
        )

    def replace_mcp(self, profile_id: str, entries: Iterable[McpEntry], now: datetime | None = None) -> None:
        stamp = iso(now or datetime.now(UTC))
        self.conn.execute("DELETE FROM mcp_entries WHERE profile_id = ?", (profile_id,))
        self.conn.executemany(
            """INSERT OR REPLACE INTO mcp_entries (key, agent, profile_id, scope, project, source, name, transport,
                                                    enabled, plugin, place, spec_masked, spec_hash, indexed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    _key(e.agent, e.profile_id, e.scope, e.source, e.project, e.server.name),
                    e.agent,
                    e.profile_id,
                    e.scope,
                    str(e.project) if e.project else None,
                    str(e.source),
                    e.server.name,
                    e.server.transport,
                    int(e.server.enabled),
                    e.plugin,
                    str(e.place) if e.place else None,
                    mask_spec(e),
                    e.spec_hash,
                    stamp,
                )
                for e in entries
            ],
        )

    # --- meta ------------------------------------------------------------------------------------

    def set_meta(self, key: str, value: str) -> None:
        self.conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))

    def get_meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None
