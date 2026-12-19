"""Where imported sessions came from (SDD 9.5, FR-SHR-06). The rows live in history.db, so an index rebuild does not
lose them; the scanner copies who and when into each session's row."""

import shutil
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from tether.domain.operations import Operation


def record(conn: sqlite3.Connection, operation: Operation, session_key: str, now: datetime) -> None:
    """Remember the package behind a session an `import` plan just wrote. The plan carries the facts."""
    facts = operation.plan.provenance
    if operation.plan.kind != "import" or operation.status != "applied" or "package_id" not in facts:
        return
    conn.execute(
        "INSERT OR REPLACE INTO shared_imports (session_key, package_id, shared_by, shared_at, source_agent, repo_key,"
        " commit_sha, operation_id, imported_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            session_key,
            facts["package_id"],
            facts.get("shared_by", ""),
            facts.get("shared_at", ""),
            facts.get("source_agent", ""),
            facts.get("repo_key"),
            facts.get("commit"),
            operation.id,
            now.isoformat(),
        ),
    )
    conn.commit()


def forget(conn: sqlite3.Connection, operation_id: str) -> None:
    """An undone import is no longer one."""
    conn.execute("DELETE FROM shared_imports WHERE operation_id = ?", (operation_id,))
    conn.commit()


def shared_map(conn: sqlite3.Connection) -> dict[str, tuple[str, str]]:
    """Session key -> (shared by, shared at), for the scanner. Empty before history.db has been migrated, which only
    the commands and the server that write do."""
    try:
        rows = conn.execute("SELECT session_key, shared_by, shared_at FROM shared_imports").fetchall()
    except sqlite3.OperationalError:
        return {}
    return {row[0]: (row[1], row[2]) for row in rows}


def expire_inbox(conn: sqlite3.Connection, inbox: Path, now: datetime, days: int) -> list[str]:
    """Remove the packages in the inbox that were last used more than `days` days ago (SDD 9.5). A package is used when
    it is opened and when a session is added from it. Returns the ids removed."""
    if not inbox.is_dir():
        return []
    last: dict[str, datetime] = {}
    for package_id, imported_at in conn.execute("SELECT package_id, max(imported_at) FROM shared_imports GROUP BY 1"):
        try:
            last[package_id] = datetime.fromisoformat(imported_at)
        except (TypeError, ValueError):
            continue
    removed: list[str] = []
    for folder in sorted(inbox.iterdir()):
        if not folder.is_dir() or folder.is_symlink():
            continue
        opened = datetime.fromtimestamp(folder.stat().st_mtime, tz=UTC)
        used = max(opened, last.get(folder.name, opened))
        if used.tzinfo is None:
            used = used.replace(tzinfo=UTC)
        if now - used > timedelta(days=days):
            shutil.rmtree(folder, ignore_errors=True)
            removed.append(folder.name)
    return removed
