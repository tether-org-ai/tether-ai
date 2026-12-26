import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.api.app import create_app
from tether.infra.settings import Settings
from tether.services.background import Background
from tether.services.container import Services, build_services
from tether.services.events import INDEX_CHANGED


def worker_threads() -> list[str]:
    return [t.name for t in threading.enumerate() if t.name.startswith("tether-")]


def claude_services(home: Path, tmp_path: Path) -> Services:
    adapter = ClaudeAdapter(home=home, env={}, platform="linux")
    registry = Registry(adapters={"claude": LoadedAdapter("claude", adapter, set(adapter.capabilities))})
    return build_services(Settings(home=tmp_path / "tether-home"), registry)


def test_start_up_migrates_history_scans_in_the_background_and_stop_leaves_no_threads(
    fixture_home: Callable[..., Path], tmp_path: Path
) -> None:
    services = claude_services(fixture_home("claude/2.1.339"), tmp_path)
    app = create_app(web_dist=None, services=services)
    with services.bus.subscribe() as events, TestClient(app, base_url="http://localhost") as client:
        assert client.get("/api/health").status_code == 200
        background: Background = app.state.background
        assert background.first_scan_done.wait(30), "the first scan did not finish"
        event = events.get(5)
        assert event is not None
        assert event.type == INDEX_CHANGED
        assert background.state.running is False
        assert background.state.error is None
        assert background.state.sessions_read == 6
        with services.index() as conn:
            assert conn.execute("SELECT count(*) FROM sessions").fetchone()[0] == 6
        history = sqlite3.connect(services.data.history_db)
        try:
            tables = {row[0] for row in history.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        finally:
            history.close()
        assert {"admin", "auth_sessions", "operations"} <= tables
        assert any(name == "tether-watcher" for name in worker_threads())
    assert worker_threads() == []


def test_a_scan_that_crashes_is_reported_and_does_not_stop_the_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    services = claude_services(tmp_path, tmp_path)

    def boom(self: object) -> None:
        raise RuntimeError("disk on fire")

    monkeypatch.setattr("tether.services.scanner.Scanner.scan_all", boom)
    app = create_app(web_dist=None, services=services)
    with TestClient(app, base_url="http://localhost") as client:
        background: Background = app.state.background
        assert background.first_scan_done.wait(10)
        assert background.state.error == "RuntimeError: disk on fire"
        assert client.get("/api/health").status_code == 200


def test_without_given_services_start_up_builds_them_from_the_settings(
    fixture_home: Callable[..., Path], monkeypatch: pytest.MonkeyPatch, isolated_home: Path
) -> None:
    home = fixture_home("claude/2.1.339")
    monkeypatch.setenv("TETHER_DEV_HOME", str(home))
    monkeypatch.setattr("tether.adapters.claude.profiles.sys", type("S", (), {"platform": "linux"}))
    app = create_app(web_dist=None)
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/api/health").status_code == 200
        services: Services = app.state.services
        assert services.settings.home == isolated_home / ".tether"
        background: Background = app.state.background
        assert background.first_scan_done.wait(30)
        with services.index() as conn:
            assert conn.execute("SELECT count(*) FROM sessions").fetchone()[0] == 6
    assert (isolated_home / ".tether" / "logs").is_dir()


def test_background_work_can_be_left_off(tmp_path: Path) -> None:
    services = claude_services(tmp_path, tmp_path)
    app = create_app(web_dist=None, services=services, start_background=False)
    with TestClient(app, base_url="http://localhost"):
        assert worker_threads() == []
        assert not app.state.background.first_scan_done.is_set()


def test_a_running_server_says_it_uses_the_data_folder_and_stops_saying_so(tmp_path: Path) -> None:
    services = claude_services(tmp_path, tmp_path)
    run = services.data.run
    with TestClient(create_app(web_dist=None, services=services), base_url="http://localhost"):
        assert len(list(run.glob("server-*.json"))) == 1
    assert list(run.glob("server-*")) == []
