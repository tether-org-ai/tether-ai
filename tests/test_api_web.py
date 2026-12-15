from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tether.api import create_app

pytestmark = pytest.mark.usefixtures("gate_open")


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>Tether.ai</title>")
    (dist / "assets" / "app.js").write_text("console.log('app')")
    (dist / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("outside the build")
    return TestClient(create_app(web_dist=dist), base_url="http://localhost")


def test_root_serves_index(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "<title>Tether.ai</title>" in response.text


def test_client_routes_fall_back_to_index(client: TestClient) -> None:
    assert "<title>Tether.ai</title>" in client.get("/sessions/abc123").text


def test_static_files_are_served(client: TestClient) -> None:
    assert client.get("/assets/app.js").text == "console.log('app')"
    assert client.get("/favicon.svg").text == "<svg/>"


def test_api_routes_win_and_unknown_api_paths_are_404(client: TestClient) -> None:
    assert client.get("/api/health").json()["status"] == "ok"
    response = client.get("/api/nope")
    assert response.status_code == 404
    assert "Tether.ai" not in response.text


def test_files_outside_the_build_are_never_served(client: TestClient) -> None:
    response = client.get("/..%2fsecret.txt")
    assert "outside the build" not in response.text


def test_no_build_means_api_only(tmp_path: Path) -> None:
    client = TestClient(create_app(web_dist=tmp_path / "missing"), base_url="http://localhost")
    assert client.get("/").status_code == 404
    assert client.get("/api/health").status_code == 200
