import json
from pathlib import Path

from typer.testing import CliRunner

from tether.cli import app

runner = CliRunner()


def test_export_then_check(tmp_path: Path) -> None:
    target = tmp_path / "uir.json"
    assert runner.invoke(app, ["dev", "export-schema", "--path", str(target), "--check"]).exit_code == 1
    assert runner.invoke(app, ["dev", "export-schema", "--path", str(target)]).exit_code == 0
    schema = json.loads(target.read_text())
    assert schema["title"] == "UIRSession"
    assert "ToolCallBlock" in schema["$defs"]
    assert runner.invoke(app, ["dev", "export-schema", "--path", str(target), "--check"]).exit_code == 0
    target.write_text("{}")
    assert runner.invoke(app, ["dev", "export-schema", "--path", str(target), "--check"]).exit_code == 1


def test_committed_schema_is_current() -> None:
    result = runner.invoke(app, ["dev", "export-schema", "--check"])
    assert result.exit_code == 0, result.output
