import re
from collections.abc import Iterator
from pathlib import Path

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
def started(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> Iterator[tuple[TestClient, str, str]]:
    """A started app with no admin: the test client, the setup code, and what the server printed."""
    settings = Settings(home=tmp_path / "h", server={"port": 9100})  # type: ignore[arg-type]
    app = create_app(web_dist=None, services=build_services(settings, Registry()), start_background=False)
    with structlog.testing.capture_logs() as logs, TestClient(app, base_url="http://localhost") as client:
        app.state.auth.passwords = Passwords(  # a cheap hasher keeps the tests fast
            Passwords().hasher.__class__(time_cost=1, memory_cost=8, parallelism=1)
        )
        printed = capfd.readouterr().err
        match = re.search(r"#code=(\S+)", printed)
        assert match, printed
        assert any(entry["event"] == "setup_required" for entry in logs)
        yield client, match.group(1), printed


def post(client: TestClient, code: str, username: str = "yasser", password: str = GOOD) -> object:
    return client.post("/api/auth/setup", json={"code": code, "username": username, "password": password})


def test_the_server_prints_the_setup_link_with_the_real_port(started: tuple[TestClient, str, str]) -> None:
    _, code, printed = started
    assert f"http://127.0.0.1:9100/setup#code={code}" in printed


def test_setup_creates_the_admin_and_returns_the_username(started: tuple[TestClient, str, str]) -> None:
    client, code, _ = started
    response = post(client, code, "Yasser")
    assert response.status_code == 200  # type: ignore[attr-defined]
    assert response.json() == {"username": "yasser"}  # type: ignore[attr-defined]
    assert GOOD not in response.text  # type: ignore[attr-defined]


def test_without_the_code_there_is_no_admin(started: tuple[TestClient, str, str]) -> None:
    client, _, _ = started
    response = post(client, "not-the-code")
    assert response.status_code == 403  # type: ignore[attr-defined]
    assert response.json()["code"] == "SETUP_CODE_INVALID"  # type: ignore[attr-defined]
    assert client.app.state.auth.has_admin() is False  # type: ignore[attr-defined]


def test_after_setup_it_answers_409_forever_even_with_the_right_code(started: tuple[TestClient, str, str]) -> None:
    client, code, _ = started
    assert post(client, code).status_code == 200  # type: ignore[attr-defined]
    again = post(client, code, "second")
    assert again.status_code == 409  # type: ignore[attr-defined]
    assert again.json()["code"] == "ALREADY_SET_UP"  # type: ignore[attr-defined]
    assert post(client, "wrong").status_code == 409  # type: ignore[attr-defined]


def test_a_weak_password_is_explained_and_never_echoed(started: tuple[TestClient, str, str]) -> None:
    client, code, _ = started
    for weak, kind in [("tiny-pw", "password.too_short"), ("password1234", "password.too_common")]:
        response = post(client, code, password=weak)
        assert response.status_code == 422  # type: ignore[attr-defined]
        body = response.json()  # type: ignore[attr-defined]
        assert body["code"] == "INVALID_REQUEST"
        assert body["errors"] == [{"loc": ["body", "password"], "message": body["detail"], "type": kind}]
        assert weak not in response.text  # type: ignore[attr-defined]
    bad_name = post(client, code, username="x")
    assert bad_name.json()["errors"][0]["loc"] == ["body", "username"]  # type: ignore[attr-defined]
    assert post(client, code).status_code == 200  # type: ignore[attr-defined]  # the code survived the mistakes


def test_oversized_fields_are_refused_before_any_hashing(started: tuple[TestClient, str, str]) -> None:
    client, code, _ = started
    assert post(client, code, password="x" * 5000).status_code == 422  # type: ignore[attr-defined]
    assert post(client, "c" * 500).status_code == 422  # type: ignore[attr-defined]


def test_setup_checks_the_origin_like_every_state_changing_request(started: tuple[TestClient, str, str]) -> None:
    client, code, _ = started
    response = client.post(
        "/api/auth/setup",
        json={"code": code, "username": "yasser", "password": GOOD},
        headers={"Origin": "http://evil.example"},
    )
    assert response.status_code == 403
    assert response.json()["code"] == "BAD_ORIGIN"
    assert client.app.state.auth.has_admin() is False  # type: ignore[attr-defined]


def test_the_log_records_setup_without_the_password(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    settings = Settings(home=tmp_path / "h")
    app = create_app(web_dist=None, services=build_services(settings, Registry()), start_background=False)
    with TestClient(app, base_url="http://localhost") as client:
        app.state.auth.passwords = Passwords(Passwords().hasher.__class__(time_cost=1, memory_cost=8, parallelism=1))
        code = re.search(r"#code=(\S+)", capfd.readouterr().err).group(1)  # type: ignore[union-attr]
        with structlog.testing.capture_logs() as logs:
            post(client, "wrong")
            post(client, code)
    events = [(e["event"], e["log_level"]) for e in logs]
    assert ("setup_refused", "warning") in events
    assert ("setup_done", "info") in events
    assert GOOD not in repr(logs)


def test_display_urls() -> None:
    assert display_url("127.0.0.1", 8765) == "http://127.0.0.1:8765"
    assert display_url("0.0.0.0", 8765) == "http://127.0.0.1:8765"  # noqa: S104
    assert display_url("::", 80) == "http://127.0.0.1:80"
    assert display_url("::1", 8765) == "http://[::1]:8765"
    assert display_url("tether.lan", 8765) == "http://tether.lan:8765"
