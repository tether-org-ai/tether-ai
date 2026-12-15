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
from tether.devtools.scrub_text import SECRET_KEY, TextScrubber

SECRET_TABLE = re.compile(r"(credential|secret|token|cookie|password|auth|env_secret|account)", re.IGNORECASE)
FTS_SHADOW = re.compile(r"_(data|idx|content|docsize|config)$")


@dataclass
class SqliteReport:
    emptied_tables: list[str] = field(default_factory=list)
    deleted_secret_keys: int = 0
    zeroed_blobs: dict[str, int] = field(default_factory=dict)  # "table.column" -> count


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


KEY_COLUMNS = {"key", "k"}


def _scrub_cell(value: object, column: str, scrubber: TextScrubber, report: SqliteReport, where: str) -> object:
    if isinstance(value, str) and column in KEY_COLUMNS:
        # Key names (like workbench.panel) are structure the adapters read. Secret-looking ones were deleted already.
        return scrubber.text(value, "") if scrubber.username in value else value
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


def scrub_sqlite(source: Path, target: Path, scrubber: TextScrubber) -> SqliteReport:
    report = SqliteReport()
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        src.close()
    try:
        dst.execute("PRAGMA journal_mode=DELETE")
        tables = [
            (name, sql or "")
            for name, sql in dst.execute(
                "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        fts = {name for name, sql in tables if "VIRTUAL TABLE" in sql.upper()}
        for name, _sql in tables:
            if name in fts or any(name.startswith(f) and FTS_SHADOW.search(name) for f in fts):
                continue
            columns = [row[1] for row in dst.execute(f"PRAGMA table_info({_quote(name)})")]
            if SECRET_TABLE.search(name):
                dst.execute(f"DELETE FROM {_quote(name)}")  # noqa: S608 - table names come from sqlite_master
                report.emptied_tables.append(name)
                continue
            if "key" in columns:
                for (key,) in dst.execute(f"SELECT key FROM {_quote(name)}").fetchall():  # noqa: S608
                    if isinstance(key, str) and SECRET_KEY.search(key):
                        dst.execute(f"DELETE FROM {_quote(name)} WHERE key = ?", (key,))  # noqa: S608
                        report.deleted_secret_keys += 1
            _scrub_rows(dst, name, columns, scrubber, report)
        for name in fts:  # full-text indexes keep copies of the words: drop them and recreate them empty
            create = next(sql for table, sql in tables if table == name)
            dst.execute(f"DROP TABLE {_quote(name)}")
            dst.execute(create)
        dst.commit()
        dst.execute("VACUUM")
    finally:
        dst.close()
    return report


def _scrub_rows(
    db: sqlite3.Connection, table: str, columns: list[str], scrubber: TextScrubber, report: SqliteReport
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
            cleaned = [
                _scrub_cell(v, c, scrubber, report, f"{table}.{c}") for c, v in zip(columns, values, strict=True)
            ]
            db.execute(f"UPDATE {_quote(table)} SET {assignments} WHERE rowid = ?", (*cleaned, rowid))  # noqa: S608
        return
    rows = db.execute(f"SELECT {column_list} FROM {_quote(table)}").fetchall()  # noqa: S608
    db.execute(f"DELETE FROM {_quote(table)}")  # noqa: S608
    placeholders = ", ".join("?" for _ in columns)
    for values in rows:
        cleaned = [_scrub_cell(v, c, scrubber, report, f"{table}.{c}") for c, v in zip(columns, values, strict=True)]
        db.execute(f"INSERT INTO {_quote(table)} ({column_list}) VALUES ({placeholders})", cleaned)  # noqa: S608
