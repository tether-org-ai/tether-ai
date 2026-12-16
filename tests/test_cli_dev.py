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


def test_openapi_export_then_check(tmp_path: Path) -> None:
    target = tmp_path / "openapi.json"
    check = ["dev", "export-openapi", "--path", str(target), "--check"]
    assert runner.invoke(app, check).exit_code == 1, "a missing file is stale"
    assert runner.invoke(app, ["dev", "export-openapi", "--path", str(target)]).exit_code == 0
    document = json.loads(target.read_text())
    assert document["openapi"].startswith("3.")
    assert document["info"]["version"] == "0.0.0", "a release must not make the committed copy stale"
    assert "/api/sessions" in document["paths"]
    assert "/api/health" in document["paths"]
    assert runner.invoke(app, check).exit_code == 0
    target.write_text("{}")
    assert runner.invoke(app, check).exit_code == 1
    assert target.read_text() == "{}", "--check writes nothing"


def test_openapi_export_does_not_touch_the_data_folder(tmp_path: Path, isolated_home: Path) -> None:
    runner.invoke(app, ["dev", "export-openapi", "--path", str(tmp_path / "o.json")])
    assert not (isolated_home / ".tether").exists()


def test_committed_openapi_is_current() -> None:
    result = runner.invoke(app, ["dev", "export-openapi", "--check"])
    assert result.exit_code == 0, result.output
