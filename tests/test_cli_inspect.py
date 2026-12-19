import json
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from tether.cli import app, inspect

runner = CliRunner()


@pytest.fixture
def fixtures(fixture_home: Callable[..., Path]) -> Path:
    return fixture_home("claude/2.1.339")


@pytest.fixture(autouse=True)
def no_server(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test talks to a real server on the default port."""
    monkeypatch.setattr(inspect, "server_running", lambda settings: False)


def run(*args: str, input_text: str | None = None) -> Any:
    return runner.invoke(app, list(args), input=input_text)


def test_doctor_sees_the_agents_profiles_and_an_index_that_is_not_built_yet(fixtures: Path) -> None:
    result = run("doctor")
    assert result.exit_code == 0
    out = result.output
    assert "Agents" in out
    assert "Claude" in out
    assert "Profiles" in out
    assert "claude:~/.claude" in out
    assert "user4@example.com" in out
    assert "not built yet" in out
    assert "stopped: it runs while `tether serve` does" in out


def test_doctor_creates_nothing(fixtures: Path, isolated_home: Path) -> None:
    run("doctor")
    assert not (isolated_home / ".tether").exists()


def test_doctor_json_is_machine_readable_and_complete(fixtures: Path) -> None:
    result = run("doctor", "--json")
    assert result.exit_code == 0
    body = json.loads(result.output)
    assert set(body) >= {
        "version",
        "adapters",
        "profiles",
        "index",
        "server",
        "watcher",
        "problems",
    }
    assert body["adapters"][0]["id"] == "claude"
    assert body["index"] == {"present": False, "sessions": 0, "profiles": 0, "last_full_scan": None}
    assert {p["kind"] for p in body["profiles"]} == {"config-dir", "desktop-account"}
    assert body["server"]["running"] is False


def test_doctor_shows_an_agent_version_that_was_not_tested_and_does_not_warn(
    fixtures: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tether.adapters.claude.adapter.run_version_command", lambda command: "9.9.9 (Claude Code)")
    body = json.loads(run("doctor", "--json").output)
    assert body["adapters"][0]["version"] == "9.9.9 (Claude Code)"
    assert "version_status" not in body["adapters"][0]
    assert body["problems"] == []
    assert "9.9.9" in run("doctor").output
    assert "Warning" not in run("doctor").output


def test_doctor_says_when_the_server_is_running(fixtures: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inspect, "server_running", lambda settings: True)
    assert "(running)" in run("doctor").output
    assert json.loads(run("doctor", "--json").output)["watcher"] == "running"


def test_the_server_probe_only_trusts_a_tether_health_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    from tether.infra.settings import Settings

    class Reply:
        def __init__(self, body: bytes) -> None:
            self.body = body

        def __enter__(self) -> "Reply":
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def read(self, n: int) -> bytes:
            return self.body

    monkeypatch.undo()  # use the real probe in this test
    settings = Settings()
    for body, expected in (
        (b'{"status":"ok","version":"1"}', True),
        (b'{"status":"ok"}', False),
        (b"<html>", False),
        (b"[]", False),
    ):
        monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout, _b=body: Reply(_b))
        assert inspect.server_running(settings) is expected, body

    def refuse(url: str, timeout: float) -> Reply:
        raise OSError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", refuse)
    assert inspect.server_running(settings) is False
    assert inspect.server_url(Settings(server={"host": "0.0.0.0", "port": 9})) == "http://127.0.0.1:9"  # type: ignore[arg-type]  # noqa: S104
    assert inspect.server_url(Settings(server={"host": "::1", "port": 9})) == "http://[::1]:9"  # type: ignore[arg-type]


def test_init_shows_what_it_found_and_saves_the_labels_you_type(fixtures: Path, isolated_home: Path) -> None:
    ids = [p["id"] for p in json.loads(run("doctor", "--json").output)["profiles"]]
    answers = "Work (Max)\n" + "\n" * (len(ids) - 1)
    result = run("init", input_text=answers)
    assert result.exit_code == 0, result.output
    assert "What Tether.ai found" in result.output
    config = isolated_home / ".tether" / "config.toml"
    assert tomllib.loads(config.read_text())["labels"] == {ids[0]: "Work (Max)"}
    assert "Saved 1 label(s)" in result.output
    again = json.loads(run("doctor", "--json").output)
    assert again["profiles"][0]["label"] == "Work (Max)"


def test_init_can_clear_a_label_and_keeps_the_others(fixtures: Path, isolated_home: Path) -> None:
    ids = [p["id"] for p in json.loads(run("doctor", "--json").output)["profiles"]]
    run("init", input_text="One\nTwo\n\n")
    result = run("init", input_text="-\n\n\n")
    assert result.exit_code == 0
    labels = tomllib.loads((isolated_home / ".tether" / "config.toml").read_text())["labels"]
    assert labels == {ids[1]: "Two"}


def test_init_with_yes_or_json_asks_nothing_and_changes_no_label(fixtures: Path, isolated_home: Path) -> None:
    assert run("init", "--yes").exit_code == 0
    body = json.loads(run("init", "--json").output)
    assert body["profiles"][0]["id"] == "claude:~/.claude"
    assert not (isolated_home / ".tether" / "config.toml").exists()


def test_init_on_a_machine_with_no_agents_explains_what_to_do(isolated_home: Path) -> None:
    result = run("init", "--yes")
    assert result.exit_code == 0
    assert "No agent profiles were found" in result.output
    assert (isolated_home / ".tether").is_dir(), "the data folder is made"


def test_index_rebuild_makes_a_fresh_index_from_the_agents_files(fixtures: Path) -> None:
    result = run("index", "rebuild", "--json")
    assert result.exit_code == 0, result.output
    body = json.loads(result.output)
    assert (body["sessions"], body["profiles"], body["failures"]) == (6, 3, 0)
    again = json.loads(run("index", "rebuild", "--json").output)
    assert again["sessions"] == 6, "a rebuild reads everything again, it does not trust the old index"
    assert json.loads(run("doctor", "--json").output)["index"]["sessions"] == 6
    assert "Rebuilt the index: 6 sessions" in run("index", "rebuild").output


def test_index_rebuild_refuses_while_the_server_holds_the_index(
    fixtures: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(inspect, "server_running", lambda settings: True)
    result = run("index", "rebuild")
    assert result.exit_code == 3
    assert "Stop it" in result.output


def test_doctor_reads_the_container_side_of_the_home_map_and_names_the_host_side(
    fixtures: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TETHER_HOME_MAP", f"/home/me={fixtures}")
    result = run("doctor")
    assert result.exit_code == 0, result.output
    assert "TETHER_HOME_MAP" in result.output
    assert "/home/me" in result.output
    assert "user4@example.com" in result.output  # the profiles were read through the map
