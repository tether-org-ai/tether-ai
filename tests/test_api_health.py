from fastapi.testclient import TestClient

from tether import __version__
from tether.api import create_app


def test_health_returns_status_and_version_only() -> None:
    client = TestClient(create_app(), base_url="http://localhost")
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_openapi_needs_a_sign_in() -> None:
    with TestClient(create_app(start_background=False), base_url="http://localhost") as client:
        assert client.get("/api/openapi.json").status_code == 401
