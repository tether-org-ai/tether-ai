import json
import logging
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest

from tether.infra.logs import LOG_FILE, bind_ids, clear_ids, configure_logging, get_logger


@pytest.fixture
def log_dir(tmp_path: Path) -> Iterator[Path]:
    folder = tmp_path / "logs"
    configure_logging("DEBUG", folder)
    yield folder
    clear_ids()
    configure_logging("WARNING", None)


def lines(folder: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in (folder / LOG_FILE).read_text().splitlines()]


def test_file_gets_json_lines_with_ids(log_dir: Path) -> None:
    bind_ids(request_id="req123")
    get_logger("tether.test").info("scan.done", sessions=3)
    record = lines(log_dir)[-1]
    assert record["event"] == "scan.done"
    assert record["sessions"] == 3
    assert record["request_id"] == "req123"
    assert record["level"] == "info"
    assert "timestamp" in record


def test_standard_library_logs_are_captured(log_dir: Path) -> None:
    logging.getLogger("uvicorn.error").warning("port busy")
    assert lines(log_dir)[-1]["event"] == "port busy"


def test_log_file_is_private(log_dir: Path) -> None:
    get_logger().info("x")
    assert stat.S_IMODE((log_dir / LOG_FILE).stat().st_mode) == 0o600


def test_configuring_twice_does_not_duplicate_lines(log_dir: Path) -> None:
    configure_logging("DEBUG", log_dir)
    get_logger().info("once")
    assert [r["event"] for r in lines(log_dir)].count("once") == 1


TOKEN = "ghp_1234567890abcdefghijklmnopqrstuvwxyz"  # noqa: S105 - fake value for the test


def test_secret_fields_are_redacted_at_any_depth(log_dir: Path) -> None:
    get_logger().info(
        "mcp.copied",
        api_key=TOKEN,
        server={"name": "github", "env": {"GITHUB_TOKEN": TOKEN}, "headers": [{"Authorization": TOKEN}]},
    )
    text = (log_dir / LOG_FILE).read_text()
    assert TOKEN not in text
    record = lines(log_dir)[-1]
    assert record["api_key"] == "[redacted]"
    assert record["server"] == {
        "name": "github",
        "env": {"GITHUB_TOKEN": "[redacted]"},
        "headers": [{"Authorization": "[redacted]"}],
    }


def test_long_values_are_cut(log_dir: Path) -> None:
    get_logger().info("index.read", path="/x" * 300)
    value = str(lines(log_dir)[-1]["path"])
    assert value.endswith("more characters]")
    assert len(value) < 260


def test_standard_library_messages_are_cut_too(log_dir: Path) -> None:
    logging.getLogger("third.party").info("y" * 1000)
    assert len(str(lines(log_dir)[-1]["event"])) < 260
