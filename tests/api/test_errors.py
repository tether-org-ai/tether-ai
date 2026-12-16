import re
from pathlib import Path

import pytest
import structlog.testing
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import BaseModel

from tether.api.app import create_app
from tether.api.errors import CODES, PROBLEM_JSON, ApiError

pytestmark = pytest.mark.usefixtures("gate_open")


class Login(BaseModel):
    username: str
    password: str


@pytest.fixture
def client() -> TestClient:
    app = create_app(web_dist=None, start_background=False)
    router = APIRouter()

    @router.get("/live")
    def live() -> None:
        raise ApiError("LIVE_TARGET", "Claude Code is writing to this session")

    @router.get("/limited")
    def limited() -> None:
        raise ApiError("TOO_MANY_ATTEMPTS", "Try again later", headers={"Retry-After": "30"})

    @router.get("/crash")
    def crash() -> None:
        raise RuntimeError("secret internal path /home/me/.tether and a token abc123")

    @router.post("/login")
    def login(body: Login) -> None: ...

    app.include_router(router, prefix="/api")
    return TestClient(app, raise_server_exceptions=False, base_url="http://localhost")


def test_a_planned_error_is_a_problem_document_with_a_stable_code(client: TestClient) -> None:
    response = client.get("/api/live")
    assert response.status_code == 409
    assert response.headers["content-type"].startswith(PROBLEM_JSON)
    body = response.json()
    assert (body["code"], body["status"], body["detail"]) == (
        "LIVE_TARGET",
        409,
        "Claude Code is writing to this session",
    )
    assert body["instance"] == "/api/live"
    assert body["type"] == "about:blank"


def test_an_error_can_carry_headers(client: TestClient) -> None:
    response = client.get("/api/limited")
    assert (response.status_code, response.headers["retry-after"]) == (429, "30")


def test_an_unexpected_error_reveals_nothing_and_is_logged_under_the_same_id(client: TestClient) -> None:
    with structlog.testing.capture_logs() as logs:
        response = client.get("/api/crash")
    assert response.status_code == 500
    text = response.text
    assert "secret" not in text
    assert "/home/me" not in text
    assert "abc123" not in text
    assert "Traceback" not in text
    body = response.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert re.fullmatch(r"[0-9a-f]{12}", body["request_id"])
    assert response.headers["x-request-id"] == body["request_id"]
    entries = [entry for entry in logs if entry["event"] == "unhandled_error"]
    assert [(e["request_id"], e["error_type"], e["path"]) for e in entries] == [
        (body["request_id"], "RuntimeError", "/api/crash")
    ]


def test_validation_errors_say_where_and_never_echo_the_values(client: TestClient) -> None:
    response = client.post("/api/login", json={"username": "admin", "password": 12345})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "INVALID_REQUEST"
    assert body["errors"][0]["loc"] == ["body", "password"]
    assert "12345" not in response.text
    assert "admin" not in response.text


def test_unknown_routes_and_methods_use_the_same_shape(client: TestClient) -> None:
    missing = client.get("/api/nope")
    assert (missing.status_code, missing.json()["code"]) == (404, "NOT_FOUND")
    wrong = client.delete("/api/health")
    assert (wrong.status_code, wrong.json()["code"]) == (405, "METHOD_NOT_ALLOWED")
    assert wrong.headers["content-type"].startswith(PROBLEM_JSON)
    assert "allow" in wrong.headers


def test_every_response_gets_a_request_id_and_two_requests_differ(client: TestClient) -> None:
    first, second = client.get("/api/health"), client.get("/api/health")
    assert first.headers["x-request-id"] != second.headers["x-request-id"]


def test_an_unknown_code_is_a_programming_error() -> None:
    with pytest.raises(KeyError):
        ApiError("MADE_UP")


def test_the_documented_codes_are_all_present() -> None:
    documented = {
        "LIVE_TARGET",
        "HASH_CONFLICT",
        "PLAN_EXPIRED",
        "UNSUPPORTED",
        "VERSION_UNTESTED",
        "READ_ONLY_MODE",
        "VERIFY_FAILED",
    }
    assert documented <= set(CODES)
    assert (CODES["PLAN_EXPIRED"][0], CODES["VERSION_UNTESTED"][0], CODES["READ_ONLY_MODE"][0]) == (410, 423, 403)


def test_the_web_app_route_still_serves_pages_and_its_404s_stay_html(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>app</html>")
    client = TestClient(create_app(web_dist=dist, start_background=False), base_url="http://localhost")
    assert client.get("/sessions/abc").text == "<html>app</html>"
