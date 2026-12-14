import sqlite3
import stat
from pathlib import Path

import pytest

from tether.infra.history_db import MigrationError, discover, migrate, statements


def write(folder: Path, name: str, sql: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(sql)


def tables(db: Path) -> set[str]:
    with sqlite3.connect(db) as conn:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    migrations = tmp_path / "migrations"
    write(
        migrations, "0001_init.sql", "-- first\nCREATE TABLE a (id INTEGER PRIMARY KEY);\nCREATE INDEX a_id ON a(id);\n"
    )
    return migrations


def test_fresh_database_gets_every_migration(tmp_path: Path, folder: Path) -> None:
    db = tmp_path / "history.db"
    applied = migrate(db, "0.1.0", folder)
    assert [m.version for m in applied] == [1]
    assert {"a", "schema_migrations"} <= tables(db)
    assert stat.S_IMODE(db.stat().st_mode) == 0o600
    assert not list(tmp_path.glob("history.db.bak-*"))  # nothing to back up


def test_rerun_is_a_no_op(tmp_path: Path, folder: Path) -> None:
    db = tmp_path / "history.db"
    migrate(db, "0.1.0", folder)
    assert migrate(db, "0.1.0", folder) == []


def test_new_migrations_back_up_first(tmp_path: Path, folder: Path) -> None:
    db = tmp_path / "history.db"
    migrate(db, "0.1.0", folder)
    write(folder, "0002_more.sql", "CREATE TABLE b (id INTEGER);")
    assert [m.name for m in migrate(db, "0.2.0", folder)] == ["more"]
    backup = tmp_path / "history.db.bak-0.2.0"
    assert backup.is_file()
    assert "b" not in tables(backup)
    assert "b" in tables(db)


def test_a_failing_migration_changes_nothing(tmp_path: Path, folder: Path) -> None:
    db = tmp_path / "history.db"
    migrate(db, "0.1.0", folder)
    write(folder, "0002_good.sql", "CREATE TABLE b (id INTEGER);")
    write(folder, "0003_bad.sql", "CREATE TABLE c (id INTEGER);\nTHIS IS NOT SQL;")
    with pytest.raises(MigrationError, match=r"0003_bad\.sql"):
        migrate(db, "0.2.0", folder)
    assert "b" not in tables(db)
    assert "c" not in tables(db)


def test_a_database_from_a_newer_release_is_refused(tmp_path: Path, folder: Path) -> None:
    db = tmp_path / "history.db"
    write(folder, "0002_more.sql", "CREATE TABLE b (id INTEGER);")
    migrate(db, "0.2.0", folder)
    (folder / "0002_more.sql").unlink()
    with pytest.raises(MigrationError, match=r"newer Tether\.ai"):
        migrate(db, "0.1.0", folder)


def test_badly_named_or_duplicate_migrations_are_refused(tmp_path: Path) -> None:
    write(tmp_path / "m", "init.sql", "")
    with pytest.raises(MigrationError, match="badly named"):
        discover(tmp_path / "m")
    write(tmp_path / "n", "0001_a.sql", "")
    write(tmp_path / "n", "0001_b.sql", "")
    with pytest.raises(MigrationError, match="share a number"):
        discover(tmp_path / "n")


def test_statements_split_scripts_and_reject_incomplete_ones() -> None:
    sql = "CREATE TABLE a (x TEXT DEFAULT ';');\n-- note\nINSERT INTO a VALUES ('1;2');\n"
    assert len(list(statements(sql))) == 2
    with pytest.raises(MigrationError):
        list(statements("CREATE TABLE a (x"))
