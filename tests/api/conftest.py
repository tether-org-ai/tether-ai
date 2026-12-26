"""A signed-in API over the scrubbed Claude fixture home, for the tests of the read endpoints."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api.test_login import CHEAP, GOOD
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.api.app import create_app
from tether.infra import history_db
from tether.infra.settings import Settings
from tether.services.auth.store import AdminStore
from tether.services.container import Services, build_services


@dataclass
class Api:
    client: TestClient
    services: Services
    home: Path


@contextmanager
def signed_in_api(registry: Registry, tmp_path: Path, home: Path | None = None) -> Iterator[Api]:
    """The app over `registry`, scanned once, with the admin signed in."""
    services = build_services(Settings(home=tmp_path / "tether-home"), registry)
    history_db.migrate(services.data.history_db, "0.0.0")
    with services.history() as conn:
        AdminStore(conn).create("yasser", CHEAP.hash(GOOD))
    scanner = services.new_scanner()
    try:
        scanner.scan_all()
    finally:
        scanner.conn.close()
    app = create_app(web_dist=None, services=services, start_background=False)
    with TestClient(app, base_url="http://localhost") as client:
        app.state.auth.passwords = CHEAP
        assert client.post("/api/auth/login", json={"username": "yasser", "password": GOOD}).status_code == 200
        yield Api(client, services, home or tmp_path)


@pytest.fixture
def api_over_fixtures(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    """The app with the Claude adapter on the fixture home, scanned once, with the admin signed in."""
    home = fixture_home("claude/2.1.339")
    adapter = ClaudeAdapter(home=home, env={}, platform="linux")
    registry = Registry(adapters={"claude": LoadedAdapter("claude", adapter, set(adapter.capabilities))})
    with signed_in_api(registry, tmp_path, home) as api:
        yield api


def local_folder(api: Api) -> str:
    """A folder that is on this computer, outside the agents' folders: a shared session is added in one."""
    folder = api.services.settings.home.parent / "here"
    folder.mkdir(exist_ok=True)
    return str(folder)
