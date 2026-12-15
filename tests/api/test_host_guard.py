from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tether.adapters.registry import Registry
from tether.api.app import create_app
from tether.api.errors import PROBLEM_JSON
from tether.api.security import host_allowed, split_host
from tether.infra.settings import Settings
from tether.services.container import build_services


def client_for(tmp_path: Path, allowed: list[str] | None = None) -> TestClient:
    settings = Settings(home=tmp_path / "h", server={"allowed_hosts": allowed or []})  # type: ignore[arg-type]
    app = create_app(web_dist=None, services=build_services(settings, Registry()), start_background=False)
    return TestClient(app, base_url="http://localhost")


@pytest.mark.parametrize(
    "host",
    ["localhost", "localhost:8765", "LOCALHOST:5173", "127.0.0.1:8765", "127.0.0.1", "[::1]:8765", "[::1]"],
)
def test_this_machine_is_always_allowed_on_any_port(tmp_path: Path, host: str) -> None:
    response = client_for(tmp_path).get("/api/health", headers={"Host": host})
    assert response.status_code == 200, host


@pytest.mark.parametrize(
    "host",
    [
        "evil.example",
        "evil.example:8765",
        "localhost.evil.example",
        "127.0.0.1.evil.example:8765",
        "0.0.0.0:8765",
        "",
        "localhost:99999",
        "localhost:abc",
    ],
)
def test_a_rebinding_host_is_refused_with_400(tmp_path: Path, host: str) -> None:
    response = client_for(tmp_path).get("/api/health", headers={"Host": host})
    assert response.status_code == 400, host
    assert response.headers["content-type"].startswith(PROBLEM_JSON)
    body = response.json()
    assert body["code"] == "BAD_HOST"
    assert body["request_id"]
    assert response.headers["x-request-id"] == body["request_id"]


def test_every_route_is_checked_including_the_web_app_and_unknown_paths(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>")
    settings = Settings(home=tmp_path / "h")
    app = create_app(web_dist=dist, services=build_services(settings, Registry()), start_background=False)
    client = TestClient(app, base_url="http://localhost")
    for path in ("/", "/sessions/abc", "/api/nope", "/api/openapi.json", "/api/docs"):
        assert client.get(path, headers={"Host": "evil.example"}).status_code == 400, path


def test_allowed_hosts_extend_the_list(tmp_path: Path) -> None:
    client = client_for(tmp_path, ["tether.home.lan", "box.lan:9000"])
    assert client.get("/api/health", headers={"Host": "tether.home.lan"}).status_code == 200
    assert client.get("/api/health", headers={"Host": "tether.home.lan:8765"}).status_code == 200, "no port: any port"
    assert client.get("/api/health", headers={"Host": "box.lan:9000"}).status_code == 200
    assert client.get("/api/health", headers={"Host": "box.lan:8765"}).status_code == 400, (
        "a port in the entry is exact"
    )
    assert client.get("/api/health", headers={"Host": "other.lan"}).status_code == 400


def test_the_error_does_not_echo_a_long_host(tmp_path: Path) -> None:
    response = client_for(tmp_path).get("/api/health", headers={"Host": "a" * 5000 + ".example"})
    assert response.status_code == 400
    assert len(response.text) < 700


def test_the_helper_functions() -> None:
    assert split_host("Example.COM:80") == ("example.com", "80")
    assert split_host("[::1]:8765") == ("[::1]", "8765")
    assert split_host("[::1]") == ("[::1]", None)
    assert split_host("localhost") == ("localhost", None)
    assert host_allowed(None, []) is False
    assert host_allowed("localhost:0", []) is False
