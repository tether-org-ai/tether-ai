import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api.test_login import CHEAP, GOOD
from tether.adapters.registry import Registry
from tether.api import launch
from tether.api.app import create_app
from tether.infra import history_db
from tether.infra.settings import Settings
from tether.services.auth.store import AdminStore
from tether.services.container import Services, build_services


def services_for(home: Path, *, admin: bool) -> Services:
    services = build_services(Settings(home=home), Registry())
    history_db.migrate(services.data.history_db, "0.0.0")
    if admin:
        with services.history() as conn:
            AdminStore(conn).create("yasser", CHEAP.hash(GOOD))
    return services


def start(services: Services) -> None:
    with TestClient(create_app(web_dist=None, services=services, start_background=False), base_url="http://localhost"):
        pass


def wait_for(opened: list[str], count: int = 1) -> None:
    deadline = time.monotonic() + 2
    while len(opened) < count and time.monotonic() < deadline:
        time.sleep(0.01)


def test_with_no_admin_the_browser_opens_the_setup_page_and_never_receives_the_code(
    tmp_path: Path, browser: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    """The address goes to the browser launcher as a program argument, which other users of the machine can read."""
    launch.request_browser()
    start(services_for(tmp_path / "home", admin=False))
    wait_for(browser)
    assert browser == ["http://127.0.0.1:8765/setup"]
    console = capsys.readouterr().err
    code = console.split("enter this setup code: ")[1].splitlines()[0]
    assert len(code) >= 40
    assert code not in browser[0], "the secret is on the console only"
    assert f"http://127.0.0.1:8765/setup#code={code}" in console, "the printed link still works for the person"


def test_with_an_admin_the_browser_opens_the_home_page(tmp_path: Path, browser: list[str]) -> None:
    launch.request_browser()
    start(services_for(tmp_path / "home", admin=True))
    wait_for(browser)
    assert browser == ["http://127.0.0.1:8765/"]


def test_the_address_is_the_one_the_server_listens_on(tmp_path: Path, browser: list[str]) -> None:
    settings = Settings(home=tmp_path / "home", server={"host": "0.0.0.0", "port": 9100})  # type: ignore[arg-type]  # noqa: S104
    services = build_services(settings, Registry())
    history_db.migrate(services.data.history_db, "0.0.0")
    with services.history() as conn:
        AdminStore(conn).create("yasser", CHEAP.hash(GOOD))
    launch.request_browser()
    start(services)
    wait_for(browser)
    assert browser == ["http://127.0.0.1:9100/"], "a wildcard bind is shown as the loopback address"


def test_nothing_opens_unless_serve_asked(tmp_path: Path, browser: list[str]) -> None:
    start(services_for(tmp_path / "home", admin=True))  # the autouse fixture left the request at "0"
    time.sleep(0.1)
    assert browser == []


def test_the_request_is_used_up_so_a_restart_opens_no_second_window(tmp_path: Path, browser: list[str]) -> None:
    services = services_for(tmp_path / "home", admin=True)
    launch.request_browser()
    start(services)
    wait_for(browser)
    assert launch.OPEN_BROWSER_ENV not in os.environ
    start(services)
    time.sleep(0.1)
    assert len(browser) == 1
