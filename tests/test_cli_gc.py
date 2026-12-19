from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tether.cli import app as cli
from tether.engine.snapshot import SnapshotStore
from tether.infra.datadir import DataDir

runner = CliRunner()


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "tether-home"
    monkeypatch.setenv("TETHER_HOME", str(path))
    return path


def snapshot(home: Path, op_id: str, age_days: int) -> None:
    from tests.engine.plans import create

    target = home.parent / "agent" / op_id
    SnapshotStore(DataDir(home).snapshots).take(op_id, [create(target)], datetime.now(UTC) - timedelta(days=age_days))


def test_gc_with_nothing_to_clean_says_so(home: Path) -> None:
    result = runner.invoke(cli, ["gc"])

    assert result.exit_code == 0
    assert "Nothing to clean" in result.output


def test_gc_removes_snapshots_older_than_the_retention_days(home: Path) -> None:
    snapshot(home, "01OLD", age_days=40)
    snapshot(home, "01NEW", age_days=2)

    result = runner.invoke(cli, ["gc"])

    assert result.exit_code == 0
    assert "Removed 1 snapshot" in result.output
    assert sorted(SnapshotStore(DataDir(home).snapshots).ids()) == ["01NEW"]


def test_gc_takes_the_days_from_the_settings(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TETHER_SAFETY__RETENTION_DAYS", "1")
    snapshot(home, "01A", age_days=2)

    result = runner.invoke(cli, ["gc"])

    assert "Removed 1 snapshot" in result.output


def package_folder(home: Path, name: str, age_days: int) -> Path:
    import os

    folder = DataDir(home).inbox / name
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text("{}")
    old = (datetime.now(UTC) - timedelta(days=age_days)).timestamp()
    os.utime(folder, (old, old))
    return folder


def test_gc_removes_a_shared_package_not_used_for_the_retention_days_and_keeps_a_recent_one(home: Path) -> None:
    old = package_folder(home, "01OLDPACKAGE", age_days=40)
    recent = package_folder(home, "01NEWPACKAGE", age_days=3)

    result = runner.invoke(cli, ["gc"])

    assert result.exit_code == 0, result.output
    assert "Removed 1 shared package" in result.output
    assert not old.exists()
    assert recent.exists()


def test_a_package_that_a_session_was_added_from_lately_is_kept(home: Path) -> None:
    from tether import __version__
    from tether.infra import history_db

    old = package_folder(home, "01USEDPACKAGE", age_days=40)
    history_db.migrate(DataDir(home).history_db, __version__)
    conn = history_db.connect(DataDir(home).history_db)
    conn.execute(
        "INSERT INTO shared_imports (session_key, package_id, shared_by, shared_at, source_agent, imported_at)"
        " VALUES ('k', '01USEDPACKAGE', 'Dana', '2026-12-01T00:00:00Z', 'claude', ?)",
        (datetime.now(UTC).isoformat(),),
    )
    conn.commit()
    conn.close()

    runner.invoke(cli, ["gc"])

    assert old.exists()
