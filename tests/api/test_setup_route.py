from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import structlog.testing
from fastapi.testclient import TestClient

from tether.adapters.registry import Registry
from tether.api.app import create_app, display_url
from tether.infra.settings import Settings
from tether.services.auth.passwords import Passwords
from tether.services.container import build_services

GOOD = "correct horse battery staple"


@pytest.fixture
def started(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> Iterator[tuple[TestClient, str]]:
    """A started app with no admin: the test client, and what the server printed."""
    settings = Settings(home=tmp_path / "h", server={"port": 9100})  # type: ignore[arg-type]
    app = create_app(web_dist=None, services=build_services(settings, Registry()), start_background=False)
    with structlog.testing.capture_logs() as logs, TestClient(app, base_url="http://localhost") as client:
        app.state.auth.passwords = Passwords(  # a cheap hasher keeps the tests fast
            Passwords().hasher.__class__(time_cost=1, memory_cost=8, parallelism=1)
        )
        assert any(entry["event"] == "setup_required" for entry in logs)
        yield client, capfd.readouterr().err


def post(client: TestClient, username: str = "yasser", password: str = GOOD, **headers: str) -> Any:
    return client.post("/api/auth/setup", json={"username": username, "password": password}, headers=headers)


def test_the_server_prints_where_to_create_the_admin_and_no_code(started: tuple[TestClient, str]) -> None:
    _, printed = started
    assert "http://127.0.0.1:9100/setup\n" in printed
    assert "code" not in printed


def test_setup_needs_only_a_username_and_a_password(started: tuple[TestClient, str]) -> None:
    client, _ = started
    response = post(client, "Yasser")
    assert response.status_code == 200
    assert response.json() == {"username": "yasser"}
    assert GOOD not in response.text


def test_after_setup_it_answers_409_forever(started: tuple[TestClient, str]) -> None:
    client, _ = started
    assert post(client).status_code == 200
    again = post(client, "second")
    assert again.status_code == 409
    assert again.json()["code"] == "ALREADY_SET_UP"
    assert client.app.state.auth.account().username == "yasser"  # type: ignore[attr-defined]


def test_a_weak_password_is_explained_and_never_echoed(started: tuple[TestClient, str]) -> None:
    client, _ = started
    for weak, kind in [("tiny-pw", "password.too_short"), ("password1234", "password.too_common")]:
        response = post(client, password=weak)
        assert response.status_code == 422
        body = response.json()
        assert body["code"] == "INVALID_REQUEST"
        assert body["errors"] == [{"loc": ["body", "password"], "message": body["detail"], "type": kind}]
        assert weak not in response.text
    assert post(client, username="x").json()["errors"][0]["loc"] == ["body", "username"]
    assert post(client).status_code == 200, "the mistakes did not end setup"


def test_oversized_fields_are_refused_before_any_hashing(started: tuple[TestClient, str]) -> None:
    client, _ = started
    assert post(client, password="x" * 5000).status_code == 422
    assert post(client, username="u" * 500).status_code == 422


@pytest.mark.parametrize(
    ("headers", "status", "code"),
    [({"Origin": "http://evil.example"}, 403, "BAD_ORIGIN"), ({"Host": "evil.example"}, 400, "BAD_HOST")],
)
def test_another_site_open_in_the_browser_cannot_create_the_admin(
    started: tuple[TestClient, str], headers: dict[str, str], status: int, code: str
) -> None:
    """With no code to know, these two checks are what stops a hostile page from claiming a fresh install."""
    client, _ = started
    response = post(client, **headers)
    assert response.status_code == status
    assert response.json()["code"] == code
    assert client.app.state.auth.has_admin() is False  # type: ignore[attr-defined]


def test_the_log_records_setup_without_the_password(started: tuple[TestClient, str]) -> None:
    client, _ = started
    with structlog.testing.capture_logs() as logs:
        post(client)
    assert ("setup_done", "info") in [(e["event"], e["log_level"]) for e in logs]
    assert GOOD not in repr(logs)


def test_display_urls() -> None:
    assert display_url("127.0.0.1", 8765) == "http://127.0.0.1:8765"
    assert display_url("0.0.0.0", 8765) == "http://127.0.0.1:8765"  # noqa: S104
    assert display_url("::", 80) == "http://127.0.0.1:80"
    assert display_url("::1", 8765) == "http://[::1]:8765"
    assert display_url("tether.lan", 8765) == "http://tether.lan:8765"
