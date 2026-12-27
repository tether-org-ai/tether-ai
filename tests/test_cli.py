import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner

from tether import __version__
from tether.cli import app
from tether.infra.settings import load_settings

runner = CliRunner()


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == f"tether {__version__}"


def test_doctor_reports_settings_and_data_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("TETHER_HOME", str(home))
    monkeypatch.setenv("TETHER_SERVER__PORT", "9001")
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "Tether.ai" in result.output
    assert f"{home} (created on first start)" in result.output
    assert "(not present: defaults)" in result.output
    assert "TETHER_SERVER__PORT" in result.output
    assert "http://127.0.0.1:9001/" in result.output


def test_doctor_warns_about_an_open_data_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    home.chmod(0o755)
    monkeypatch.setenv("TETHER_HOME", str(home))
    result = runner.invoke(app, ["doctor"])
    assert "Warning:" in result.output


@pytest.fixture
def uvicorn_calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Record uvicorn.run calls instead of starting a server, and never open a browser."""
    calls: list[dict[str, Any]] = []

    def fake_run(app_path: str, **kwargs: Any) -> None:
        calls.append({"app": app_path, **kwargs})

    monkeypatch.setattr("tether.cli.uvicorn.run", fake_run)
    monkeypatch.setattr("tether.cli.webbrowser.open", lambda url: True)
    monkeypatch.delenv("TETHER_CONTAINER", raising=False)
    return calls


def test_serve_defaults_to_localhost(uvicorn_calls: list[dict[str, Any]]) -> None:
    result = runner.invoke(app, ["serve", "--no-browser"])
    assert result.exit_code == 0
    assert uvicorn_calls == [
        {
            "app": "tether.api:create_app",
            "factory": True,
            "host": "127.0.0.1",
            "port": 8765,
            "reload": False,
            "proxy_headers": False,
            "reload_dirs": None,
        }
    ]
    assert "Warning" not in result.output


def test_serve_warns_when_listening_on_the_network(uvicorn_calls: list[dict[str, Any]]) -> None:
    result = runner.invoke(app, ["serve", "--host", "0.0.0.0", "--no-browser"])  # noqa: S104
    assert result.exit_code == 0
    assert "Warning" in result.output
    assert "until it exists, anyone who can reach this address can create it" in result.output
    assert uvicorn_calls[0]["host"] == "0.0.0.0"  # noqa: S104


def test_serve_does_not_warn_inside_the_container(
    uvicorn_calls: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TETHER_CONTAINER", "1")
    result = runner.invoke(app, ["serve", "--host", "0.0.0.0", "--no-browser"])  # noqa: S104
    assert "Warning" not in result.output


def test_reload_watches_the_package(uvicorn_calls: list[dict[str, Any]]) -> None:
    runner.invoke(app, ["serve", "--reload", "--no-browser"])
    assert uvicorn_calls[0]["reload"] is True
    assert uvicorn_calls[0]["reload_dirs"][0].endswith("tether")


def test_no_command_starts_the_server(uvicorn_calls: list[dict[str, Any]]) -> None:
    result = runner.invoke(app, [])
    assert result.exit_code == 0
    assert len(uvicorn_calls) == 1


def test_read_only_reaches_the_server_through_the_environment(
    uvicorn_calls: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TETHER_READ_ONLY", "0")  # makes pytest restore the variable afterwards
    off = runner.invoke(app, ["serve", "--no-browser"])
    assert "read-only" not in off.output
    assert os.environ["TETHER_READ_ONLY"] == "0"
    on = runner.invoke(app, ["serve", "--read-only", "--no-browser"])
    assert "(read-only)" in on.output
    assert os.environ["TETHER_READ_ONLY"] == "1"
    assert load_settings().read_only is True


def test_serve_takes_the_address_from_flags_then_settings_and_tells_the_server(
    uvicorn_calls: list[dict[str, Any]], isolated_home: Path
) -> None:
    (isolated_home / ".tether").mkdir()
    (isolated_home / ".tether" / "config.toml").write_text('[server]\nhost = "127.0.0.2"\nport = 9001\n')
    runner.invoke(app, ["serve", "--no-browser"])
    assert (uvicorn_calls[0]["host"], uvicorn_calls[0]["port"]) == ("127.0.0.2", 9001)
    assert (os.environ["TETHER_SERVER__HOST"], os.environ["TETHER_SERVER__PORT"]) == ("127.0.0.2", "9001")
    runner.invoke(app, ["serve", "--no-browser", "--port", "9100"])
    assert (uvicorn_calls[1]["host"], uvicorn_calls[1]["port"]) == ("127.0.0.2", 9100)
    assert os.environ["TETHER_SERVER__PORT"] == "9100"


def test_serve_asks_the_server_to_open_the_browser_because_only_it_knows_the_setup_link(
    uvicorn_calls: list[dict[str, Any]],
) -> None:
    runner.invoke(app, ["serve"])
    assert os.environ["TETHER_OPEN_BROWSER"] == "1"


def test_serve_does_not_ask_with_no_browser_in_a_container_or_when_the_setting_is_off(
    uvicorn_calls: list[dict[str, Any]], isolated_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner.invoke(app, ["serve", "--no-browser"])
    assert os.environ["TETHER_OPEN_BROWSER"] == "0"
    monkeypatch.setenv("TETHER_CONTAINER", "1")
    runner.invoke(app, ["serve"])
    assert os.environ["TETHER_OPEN_BROWSER"] == "0"
    monkeypatch.delenv("TETHER_CONTAINER")
    (isolated_home / ".tether").mkdir()
    (isolated_home / ".tether" / "config.toml").write_text("[server]\nopen_browser = false\n")
    runner.invoke(app, ["serve"])
    assert os.environ["TETHER_OPEN_BROWSER"] == "0"


def test_with_reload_serve_opens_the_home_page_itself(
    uvicorn_calls: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    scheduled: list[tuple[Any, tuple[str, ...]]] = []
    monkeypatch.setattr(
        "threading.Timer",
        lambda delay, fn, args=(): SimpleNamespace(start=lambda: scheduled.append((fn, args))),
    )
    runner.invoke(app, ["serve", "--reload"])
    assert os.environ["TETHER_OPEN_BROWSER"] == "0", "a server that restarts on every edit must not open the browser"
    assert [args for _, args in scheduled] == [("http://127.0.0.1:8765/",)]
