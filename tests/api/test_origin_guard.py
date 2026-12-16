from pathlib import Path

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from tether.adapters.registry import Registry
from tether.api.app import create_app
from tether.api.errors import PROBLEM_JSON
from tether.api.security import authority, origin_matches
from tether.infra.settings import Settings
from tether.services.container import build_services

pytestmark = pytest.mark.usefixtures("gate_open")

METHODS = ("post", "put", "patch", "delete")


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    app = create_app(
        web_dist=None, services=build_services(Settings(home=tmp_path / "h"), Registry()), start_background=False
    )
    router = APIRouter()

    @router.api_route("/echo", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    def echo() -> dict[str, bool]:
        return {"reached": True}

    app.include_router(router, prefix="/api")
    return TestClient(app, base_url="http://localhost:8765")


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize(
    "origin",
    [
        "http://evil.example",
        "http://localhost:9999",
        "https://localhost:8765",
        "null",
        "http://localhost:8765.evil.example",
        "http://user@localhost:8765",
    ],
)
def test_a_state_changing_request_from_another_origin_gets_403(client: TestClient, method: str, origin: str) -> None:
    response = getattr(client, method)("/api/echo", headers={"Origin": origin})
    assert response.status_code == 403, (method, origin)
    assert response.headers["content-type"].startswith(PROBLEM_JSON)
    assert response.json()["code"] == "BAD_ORIGIN"


@pytest.mark.parametrize("method", METHODS)
def test_the_apps_own_origin_passes(client: TestClient, method: str) -> None:
    response = getattr(client, method)("/api/echo", headers={"Origin": "http://localhost:8765"})
    assert response.json() == {"reached": True}


@pytest.mark.parametrize("method", METHODS)
def test_no_origin_means_a_non_browser_client_and_passes(client: TestClient, method: str) -> None:
    assert getattr(client, method)("/api/echo").status_code == 200


def test_reads_are_not_checked(client: TestClient) -> None:
    assert client.get("/api/echo", headers={"Origin": "http://evil.example"}).status_code == 200


def test_the_dev_proxy_keeps_the_browsers_host_and_origin_so_they_match(tmp_path: Path) -> None:
    app = create_app(
        web_dist=None, services=build_services(Settings(home=tmp_path / "h"), Registry()), start_background=False
    )
    router = APIRouter()
    router.add_api_route("/echo", lambda: {"ok": True}, methods=["POST"])
    app.include_router(router, prefix="/api")
    client = TestClient(app, base_url="http://localhost:5173")
    assert client.post("/api/echo", headers={"Origin": "http://localhost:5173"}).status_code == 200
    assert client.post("/api/echo", headers={"Origin": "http://localhost:8765"}).status_code == 403


def test_default_ports_are_left_out_on_either_side() -> None:
    assert origin_matches("https://tether.lan", "tether.lan:443", "https")
    assert origin_matches("http://tether.lan:80", "tether.lan", "http")
    assert not origin_matches("http://tether.lan", "tether.lan", "https")
    assert not origin_matches("http://tether.lan/", None, "http")
    assert origin_matches("http://tether.lan/", "tether.lan", "http")
    assert not origin_matches("http://tether.lan/path", "tether.lan", "http")
    assert not origin_matches("http://[::1", "[::1]", "http")
    assert authority("Example.com:443", "https") == "example.com"
    assert authority("example.com:443", "http") == "example.com:443"
