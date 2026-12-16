"""history.db: the durable journal (SDD 8.5, 19.2). Unlike index.db it is never thrown away,
so its schema only moves forward through numbered SQL migrations.

Migrations are the files NNNN_name.sql in tether/infra/migrations. Before
applying new ones to an existing database, a backup is written next to it
(history.db.bak-<version>), and all pending files run in one transaction:
either every one applies, or the database is left as it was.
"""

import re
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")


class MigrationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    path: Path


def discover(folder: Path = MIGRATIONS_DIR) -> list[Migration]:
    found = []
    for path in folder.glob("*.sql"):
        match = _NAME.match(path.name)
        if not match:
            raise MigrationError(f"badly named migration {path.name}: expected NNNN_name.sql")
        found.append(Migration(int(match.group(1)), match.group(2), path))
    found.sort(key=lambda m: m.version)
    versions = [m.version for m in found]
    if len(set(versions)) != len(versions):
        raise MigrationError("two migrations share a number")
    return found


def statements(sql: str) -> Iterator[str]:
    """Split a script into complete statements (executescript would commit mid-transaction)."""
    buffer = ""
    for line in sql.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            if buffer.strip():
                yield buffer.strip()
            buffer = ""
    if buffer.strip() and not all(part.strip().startswith("--") for part in buffer.strip().splitlines()):
        raise MigrationError("migration ends with an incomplete statement")


def connect(path: Path) -> sqlite3.Connection:
    # Transactions are explicit. One owner uses a connection at a time, but a request's connection is opened in one
    # worker thread and used in another.
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")  # the server, the CLI and a migration may touch the file together
    except BaseException:
        conn.close()
        raise
    return conn


def applied_versions(conn: sqlite3.Connection) -> set[int]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations"
        " (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
    )
    return {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}


def migrate(path: Path, app_version: str, folder: Path = MIGRATIONS_DIR) -> list[Migration]:
    """Bring history.db up to date. Returns the migrations applied (empty when already current)."""
    known = discover(folder)
    existed = path.exists() and path.stat().st_size > 0
    conn = connect(path)
    path.chmod(0o600)
    try:
        done = applied_versions(conn)
        newest_known = max((m.version for m in known), default=0)
        if done and max(done) > newest_known:
            raise MigrationError(
                f"{path} was migrated by a newer Tether.ai (schema {max(done)} > {newest_known}); upgrade Tether.ai"
            )
        pending = [m for m in known if m.version not in done]
        if not pending:
            return []
        if existed and done:
            backup(conn, path.with_name(f"{path.name}.bak-{app_version}"))
        conn.execute("BEGIN IMMEDIATE")
        try:
            for migration in pending:
                for statement in statements(migration.path.read_text(encoding="utf-8")):
                    conn.execute(statement)
                conn.execute(
                    "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                    (migration.version, migration.name, datetime.now(UTC).isoformat()),
                )
            conn.execute("COMMIT")
        except Exception as exc:
            conn.execute("ROLLBACK")
            raise MigrationError(f"migration {migration.path.name} failed, nothing was changed: {exc}") from exc
        return pending
    finally:
        conn.close()


def backup(conn: sqlite3.Connection, target: Path) -> None:
    dest = sqlite3.connect(target)
    try:
        conn.backup(dest)
    finally:
        dest.close()
    target.chmod(0o600)
