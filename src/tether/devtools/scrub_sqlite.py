"""Scrub a copy of a SQLite database (Cursor, OpenCode, Codex and Antigravity keep data in SQLite).

The source is opened read-only and copied with SQLite's backup API, so a live
database (WAL included) is never touched. In the copy:

- tables that hold credentials are emptied (schema kept);
- full-text tables are dropped and recreated empty (their index pages keep the original words);
- in key-value tables, rows whose key looks like a secret are deleted;
- every text value is scrubbed (JSON inside text too); a blob that is UTF-8
  is scrubbed as text, any other blob is zeroed and reported, because binary
  formats can hide text the scrubber can't see;
- the file is vacuumed so deleted pages keep no original data.
"""

import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from tether.devtools.scrub_json import scrub_value
from tether.devtools.scrub_text import REDACTED, SECRET_KEY, TextScrubber

SECRET_TABLE = re.compile(r"(credential|secret|token|cookie|password|auth|env_secret|account)", re.IGNORECASE)
FTS_SHADOW_PARTS = ("data", "idx", "content", "docsize", "config")
KEY_COLUMNS = ("key", "k")
WORD = re.compile(r"[A-Za-z][A-Za-z\-]{0,39}")
# Words that make up the key names adapters look rows up by (VS Code workbench keys, Cursor, OpenCode, Antigravity).
# A key part outside this list is scrubbed like any other text; add words with --keep-word after reviewing them.
KEY_VOCABULARY = frozenset(
    [
        "workbench",
        "panel",
        "sidebar",
        "view",
        "views",
        "viewlet",
        "editor",
        "explorer",
        "terminal",
        "debug",
        "scm",
        "extensions",
        "chat",
        "agent",
        "agents",
        "composer",
        "composerData",
        "composerHeaders",
        "cursorAuth",
        "cursor",
        "anysphere",
        "mcp",
        "memento",
        "telemetry",
        "storage",
        "state",
        "agentKv",
        "blob",
        "blobs",
        "bubble",
        "bubbleId",
        "checkpoint",
        "checkpointId",
        "codeBlockDiff",
        "messageRequestContext",
        "history",
        "conversation",
        "conversations",
        "session",
        "sessions",
        "workspace",
        "workspaces",
        "project",
        "projects",
        "settings",
        "config",
        "theme",
        "layout",
        "activity",
        "bar",
        "status",
        "last",
        "active",
        "selected",
        "recent",
        "opened",
        "files",
        "folders",
        "tabs",
        "groups",
        "ItemTable",
        "cursorDiskKV",
        "global",
        "user",
        "profile",
        "profiles",
        "notification",
        "notifications",
        "onboarding",
        "welcome",
        "version",
        "migration",
        "migrations",
        "lastUpdated",
        "created",
        "updated",
        "time",
        "id",
        "ids",
        "name",
        "title",
        "data",
        "content",
        "text",
        "application",
        "application-support",
        "applicationSupport",
    ]
)


@dataclass
class SqliteReport:
    emptied_tables: list[str] = field(default_factory=list)
    deleted_secret_keys: int = 0
    zeroed_blobs: dict[str, int] = field(default_factory=dict)  # "table.column" -> count


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def scrub_key_name(value: str, scrubber: TextScrubber, extra_words: frozenset[str] = frozenset()) -> str:
    """A key such as composerData:<uuid> or workbench.panel.sidebar: the adapters look rows up by these names.

    The key is split at ':' '/' and '.'; a word stays only when it is in KEY_VOCABULARY (or the caller's extra
    words) and does not contain the user's name. Anything else, ids and paths included, goes through the full
    scrubber. A key that holds the home folder or a path is scrubbed as a whole.
    """
    if scrubber.home in value or scrubber.username.lower() in value.lower():
        return scrubber.text(value, "")
    vocabulary = KEY_VOCABULARY | extra_words

    def word(token: str) -> str:
        if token in vocabulary or token.lower() in {w.lower() for w in vocabulary}:
            return token
        return scrubber.text(token, "")

    return re.sub(r"[A-Za-z0-9_\-]+", lambda m: word(m.group(0)), value)


def _scrub_cell(
    value: object,
    column: str,
    scrubber: TextScrubber,
    report: SqliteReport,
    where: str,
    row_key: str = "",
    extra_words: frozenset[str] = frozenset(),
) -> object:
    if isinstance(value, str) and column in KEY_COLUMNS:
        return scrub_key_name(value, scrubber, extra_words)
    if isinstance(value, str) and row_key and SECRET_KEY.search(row_key):
        return REDACTED  # a row keyed like a secret keeps no value; the row's key may only make this stricter
    if isinstance(value, str):
        return scrub_value(value, scrubber, column)
    if isinstance(value, bytes):
        try:
            text = value.decode("utf-8")
        except UnicodeDecodeError:
            report.zeroed_blobs[where] = report.zeroed_blobs.get(where, 0) + 1
            return bytes(len(value))
        scrubbed = scrub_value(text, scrubber, column)
        return scrubbed.encode("utf-8") if isinstance(scrubbed, str) else json.dumps(scrubbed).encode()
    return value


def scrub_sqlite(
    source: Path, target: Path, scrubber: TextScrubber, extra_key_words: frozenset[str] = frozenset()
) -> SqliteReport:
    report = SqliteReport()
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        src.close()
    try:
        dst.execute("PRAGMA journal_mode=DELETE")
        # Triggers could copy the original values back while rows are updated: drop them all first.
        for (trigger,) in dst.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
            dst.execute(f"DROP TRIGGER IF EXISTS {_quote(trigger)}")
        # ANALYZE statistics hold sampled values (sqlite_stat4): remove them.
        for stat in ("sqlite_stat1", "sqlite_stat3", "sqlite_stat4"):
            dst.execute(f"DROP TABLE IF EXISTS {stat}")
        tables = [
            (name, sql or "")
            for name, sql in dst.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")
            if not name.startswith("sqlite_")  # exact, case-sensitive: LIKE would treat _ as a wildcard
        ]
        fts = {name for name, sql in tables if "VIRTUAL TABLE" in sql.upper()}
        fts_shadow = {f"{f}_{part}" for f in fts for part in FTS_SHADOW_PARTS}
        for name, _sql in tables:
            if name in fts or name in fts_shadow:
                continue
            columns = [row[1] for row in dst.execute(f"PRAGMA table_info({_quote(name)})")]
            if SECRET_TABLE.search(name):
                dst.execute(f"DELETE FROM {_quote(name)}")  # noqa: S608 - table names come from sqlite_master
                report.emptied_tables.append(name)
                continue
            for key_column in (c for c in columns if c in KEY_COLUMNS):
                for (key,) in dst.execute(f"SELECT {_quote(key_column)} FROM {_quote(name)}").fetchall():  # noqa: S608
                    if isinstance(key, str) and SECRET_KEY.search(key):
                        dst.execute(f"DELETE FROM {_quote(name)} WHERE {_quote(key_column)} = ?", (key,))  # noqa: S608
                        report.deleted_secret_keys += 1
            _scrub_rows(dst, name, columns, scrubber, report, extra_key_words)
        for name in fts:  # full-text indexes keep copies of the words: drop them and recreate them empty
            create = next(sql for table, sql in tables if table == name)
            dst.execute(f"DROP TABLE {_quote(name)}")
            dst.execute(create)
        dst.commit()
        dst.execute("VACUUM")
    finally:
        dst.close()
    return report


def _row_key(columns: list[str], values: list[object]) -> str:
    """The row's key (key-value tables), used as the field name for its other columns."""
    for column, value in zip(columns, values, strict=True):
        if column in KEY_COLUMNS and isinstance(value, str):
            return value
    return ""


def _scrub_rows(
    db: sqlite3.Connection,
    table: str,
    columns: list[str],
    scrubber: TextScrubber,
    report: SqliteReport,
    extra_words: frozenset[str],
) -> None:
    has_rowid = True
    try:
        db.execute(f"SELECT rowid FROM {_quote(table)} LIMIT 1")  # noqa: S608
    except sqlite3.OperationalError:
        has_rowid = False
    column_list = ", ".join(_quote(c) for c in columns)
    if has_rowid:
        rows = db.execute(f"SELECT rowid, {column_list} FROM {_quote(table)}").fetchall()  # noqa: S608
        assignments = ", ".join(f"{_quote(c)} = ?" for c in columns)
        for rowid, *values in rows:
            row_key = _row_key(columns, values)
            cleaned = [
                _scrub_cell(v, c, scrubber, report, f"{table}.{c}", row_key, extra_words)
                for c, v in zip(columns, values, strict=True)
            ]
            db.execute(f"UPDATE {_quote(table)} SET {assignments} WHERE rowid = ?", (*cleaned, rowid))  # noqa: S608
        return
    rows = db.execute(f"SELECT {column_list} FROM {_quote(table)}").fetchall()  # noqa: S608
    db.execute(f"DELETE FROM {_quote(table)}")  # noqa: S608
    placeholders = ", ".join("?" for _ in columns)
    for values in rows:
        row_key = _row_key(columns, list(values))
        cleaned = [
            _scrub_cell(v, c, scrubber, report, f"{table}.{c}", row_key, extra_words)
            for c, v in zip(columns, values, strict=True)
        ]
        db.execute(f"INSERT INTO {_quote(table)} ({column_list}) VALUES ({placeholders})", cleaned)  # noqa: S608
