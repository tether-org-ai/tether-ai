from pathlib import Path

import pytest
from typer.testing import CliRunner

from tether import __version__
from tether.cli import app

runner = CliRunner()


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == f"tether {__version__}"


def test_doctor_lists_versions_and_data_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("TETHER_HOME", str(tmp_path / "home"))
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "Tether.ai" in result.output
    assert str(tmp_path / "home") in result.output


def test_no_arguments_shows_help() -> None:
    result = runner.invoke(app, [])
    assert "doctor" in result.output
