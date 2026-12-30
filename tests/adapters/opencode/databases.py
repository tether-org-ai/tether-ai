"""OpenCode databases for the tests of what Tether.ai writes: the real schema (the fixture's), with chosen rows."""

import json
import shutil
import sqlite3
from collections.abc import Iterable, Mapping
from contextlib import closing
from pathlib import Path
from typing import Any

from tether.adapters.sdk.sqlite import insert_row

IMPORTED = Path(__file__).with_name("imported.json")
"""Five sessions a real OpenCode 2.5.1 wrote (`original`) and what its own `session import` made of their exports in
another home (`imported`). They were made in a container with a scripted model, so nobody's words are in them."""


def recorded() -> dict[str, dict[str, dict[str, list[dict[str, Any]]]]]:
    loaded: dict[str, dict[str, dict[str, list[dict[str, Any]]]]] = json.loads(IMPORTED.read_text())
    return loaded


def empty_database(fixture: Path, folder: Path) -> Path:
    """A database with the fixture's schema and no row but its migrations."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "opencode.db"
    shutil.copyfile(fixture, path)
    with closing(sqlite3.connect(path)) as db:
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            if name != "migration" and not name.startswith("sqlite_"):
                db.execute(f'DELETE FROM "{name}"')  # noqa: S608 - names of the fixture's tables
        db.commit()
    return path


def add_rows(path: Path, rows: Mapping[str, Iterable[Mapping[str, Any]]]) -> None:
    with closing(sqlite3.connect(path)) as db:
        for table, found in rows.items():
            for row in found:
                db.execute(*insert_row(table, row))
        db.commit()


def run(path: Path, statements: Iterable[tuple[str, tuple[Any, ...]]]) -> None:
    """The statements in one transaction, with the foreign keys checked as OpenCode has them."""
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        for text, parameters in statements:
            db.execute(text, parameters)
        db.commit()


def rows_of(path: Path, table: str, column: str, value: str) -> list[dict[str, Any]]:
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        query = f'SELECT * FROM "{table}" WHERE "{column}" = ?'  # noqa: S608 - names the tests give
        return [dict(row) for row in db.execute(query, (value,))]


def count(path: Path) -> dict[str, int]:
    """How many rows each table has."""
    with closing(sqlite3.connect(path)) as db:
        names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        return {n: db.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] for n in names}  # noqa: S608 - as above
