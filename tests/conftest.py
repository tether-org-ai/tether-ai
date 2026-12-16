"""Shared test setup: every test runs in a throwaway home, never the real one (SDD 17.2)."""

import gc
import os
import shutil
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "home"
AGENT_ENV = ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "OPENCODE_DB")


SET_BY_SERVE = ("TETHER_SERVER__HOST", "TETHER_SERVER__PORT", "TETHER_READ_ONLY")  # `tether serve` exports these


@pytest.fixture(autouse=True)
def collect_garbage_after_each_test() -> Iterator[None]:
    """Python 3.13+ warns when a SQLite connection is dropped without being closed, and the warning is raised when the
    garbage collector gets to it, in whichever test happens to be running. Collecting after every test makes a leak
    fail in the test that caused it."""
    yield
    gc.collect()


@pytest.fixture(autouse=True)
def browser(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """No test opens a real browser. The URLs that would have been opened are collected in the returned list, and the
    request `tether serve` leaves for the server is cleared (and restored) around every test."""
    opened: list[str] = []

    def record(url: str, *args: object, **kwargs: object) -> bool:
        opened.append(url)
        return True

    monkeypatch.setattr("webbrowser.open", record)
    monkeypatch.setenv("TETHER_OPEN_BROWSER", "0")
    monkeypatch.setattr("tether.api.launch.DELAY_S", 0.0)
    return opened


@pytest.fixture(autouse=True)
def isolated_home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A fresh empty home for every test, with Tether.ai's and the agents' variables pointed into it."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("TETHER_HOME", str(home / ".tether"))
    for name in AGENT_ENV:
        monkeypatch.delenv(name, raising=False)
    for name in ("TETHER_DEV_HOME", "TETHER_CONTAINER", "TETHER_API_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    yield home
    for name in SET_BY_SERVE:  # a test that ran `serve` must not change the next one
        os.environ.pop(name, None)


@pytest.fixture
def gate_open(monkeypatch: pytest.MonkeyPatch) -> None:
    """For tests of what surrounds a route (errors, Host and Origin checks, read-only mode), not of who may call it:
    lets every /api request past the sign-in gate, so a probe route on an app without a lifespan can be called."""

    class OpenGate:
        def __init__(self, app: object) -> None:
            self.app = app

        async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
            await self.app(scope, receive, send)  # type: ignore[operator]

    monkeypatch.setattr("tether.api.security.SignInGuard", OpenGate)


@pytest.fixture
def fixture_home(isolated_home: Path) -> Callable[..., Path]:
    """Copy parts of tests/fixtures/home into the test's home: fixture_home("claude/2.1.339") ...

    The fixtures hold the Linux layout. On macOS Claude Desktop keeps its data in Application Support, so the
    Desktop folder is copied there too: an adapter on the running platform finds it, and so does one a test pins to
    Linux.
    """

    def install(*names: str, platform: str | None = None) -> Path:
        for name in names:
            source = FIXTURES / name
            if not source.is_dir():
                raise FileNotFoundError(f"no fixture folder {source}")
            shutil.copytree(source, isolated_home, dirs_exist_ok=True)
        linux = isolated_home / ".config" / "Claude"
        if (platform or sys.platform) == "darwin" and linux.is_dir():
            mac = isolated_home / "Library" / "Application Support" / "Claude"
            mac.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(linux, mac, dirs_exist_ok=True)
        return isolated_home

    return install
