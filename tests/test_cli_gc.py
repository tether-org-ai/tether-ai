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
