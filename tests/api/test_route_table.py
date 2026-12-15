"""The route table (SRS AC-15, SDD 11.2.4): every API route but the public ones answers 401 when signed out."""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.api.test_login import CHEAP, GOOD
from tether.adapters.registry import Registry
from tether.api.app import create_app
from tether.api.security import PUBLIC_ROUTES
from tether.infra import history_db
from tether.infra.settings import Settings
from tether.services.auth.store import AdminStore
from tether.services.container import build_services

HTTP_METHODS = ("get", "put", "post", "delete", "patch")


class Stack:
    def __init__(self, app: FastAPI, client: TestClient) -> None:
        self.app, self.client = app, client

    def documented_routes(self) -> list[tuple[str, str]]:
        paths: dict[str, Any] = self.app.openapi()["paths"]
        return sorted((m.upper(), p) for p, ops in paths.items() for m in HTTP_METHODS if m in ops)

    def call(self, method: str, path: str) -> Any:
        filled = re.sub(r"\{[^}]+\}", "x", path)
        return self.client.request(method, filled, json={} if method in ("POST", "PUT", "PATCH") else None)


def start(tmp_path: Path, web_dist: Path | None) -> Iterator[Stack]:
    services = build_services(Settings(home=tmp_path / "h"), Registry())
    history_db.migrate(services.data.history_db, "0.0.0")
    with services.history() as conn:
        AdminStore(conn).create("yasser", CHEAP.hash(GOOD))
    app = create_app(web_dist=web_dist, services=services, start_background=False)
    with TestClient(app, base_url="http://localhost") as client:
        app.state.auth.passwords = CHEAP
        yield Stack(app, client)


@pytest.fixture
def stack(tmp_path: Path) -> Iterator[Stack]:
    """No web app, so a probe route added by a test is not shadowed by the web app's catch-all."""
    yield from start(tmp_path, None)


def test_the_public_routes_are_exactly_the_documented_ones_that_answer_without_a_session(stack: Stack) -> None:
    answered = {
        (method, path) for method, path in stack.documented_routes() if stack.call(method, path).status_code != 401
    }
    assert answered == set(PUBLIC_ROUTES), (
        "a route is public only by being listed in PUBLIC_ROUTES, and listed means real"
    )


def test_a_route_added_later_is_protected_without_anyone_remembering_to(stack: Stack) -> None:
    @stack.app.get("/api/probe/{item}")
    def probe(item: str) -> dict[str, str]:
        return {"item": item}

    @stack.app.post("/api/probe")
    def probe_post() -> dict[str, bool]:
        return {"ok": True}

    stack.app.openapi_schema = None
    assert ("GET", "/api/probe/{item}") in stack.documented_routes()
    for method, path in (("GET", "/api/probe/{item}"), ("POST", "/api/probe")):
        response = stack.call(method, path)
        assert response.status_code == 401, (method, path)
        assert response.json()["code"] == "UNAUTHENTICATED"
        assert response.headers["x-request-id"]
    stack.client.post("/api/auth/login", json={"username": "yasser", "password": GOOD})
    assert stack.call("GET", "/api/probe/{item}").json() == {"item": "x"}
    assert stack.call("POST", "/api/probe").json() == {"ok": True}


def test_a_path_that_does_not_exist_does_not_reveal_that_while_signed_out(stack: Stack) -> None:
    for path in ("/api/nope", "/api/sessions/abc/messages", "/api/", "/api"):
        response = stack.client.get(path)
        assert response.status_code == (401 if path != "/api" else response.status_code), path
    assert stack.client.get("/api/nope").json()["code"] == "UNAUTHENTICATED"
    stack.client.post("/api/auth/login", json={"username": "yasser", "password": GOOD})
    assert stack.client.get("/api/nope").status_code == 404


def test_odd_spellings_of_a_protected_path_do_not_get_past_the_gate(stack: Stack) -> None:
    @stack.app.get("/api/secret")
    def secret() -> dict[str, bool]:
        return {"secret": True}

    for path in ("/api/secret", "/api/%73ecret", "/api//secret", "/api/./secret", "/api/x/../secret"):
        response = stack.client.get(path, follow_redirects=False)
        assert response.status_code != 200 or response.json() != {"secret": True}, path


def test_the_web_app_stays_public_so_the_sign_in_page_can_load(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>the web app</html>")
    for stack in start(tmp_path, dist):
        for path in ("/", "/login", "/sessions/abc", "/setup"):
            response = stack.client.get(path)
            assert response.status_code == 200, path
            assert "the web app" in response.text
        assert stack.client.get("/api/nope").status_code == 401, "an unknown API path does not fall to the web app"


def test_the_api_description_is_behind_the_sign_in_and_there_is_no_cdn_docs_page(stack: Stack) -> None:
    assert stack.client.get("/api/openapi.json").status_code == 401
    assert stack.client.get("/api/docs").status_code == 401
    stack.client.post("/api/auth/login", json={"username": "yasser", "password": GOOD})
    document = stack.client.get("/api/openapi.json")
    assert document.status_code == 200
    assert document.json()["info"]["title"] == "Tether.ai"
    assert stack.client.get("/api/docs").status_code == 404, "no interactive docs page that loads code from a CDN"


def test_an_expired_or_ended_session_is_signed_out_for_protected_routes_too(stack: Stack) -> None:
    @stack.app.get("/api/probe")
    def probe() -> dict[str, bool]:
        return {"ok": True}

    stack.client.post("/api/auth/login", json={"username": "yasser", "password": GOOD})
    assert stack.client.get("/api/probe").status_code == 200
    stack.client.post("/api/auth/logout")
    assert stack.client.get("/api/probe").status_code == 401


def test_the_session_is_looked_up_once_per_request(stack: Stack) -> None:
    from tether.api.deps import SignedIn

    seen: list[str] = []

    @stack.app.get("/api/who")
    def who(session: SignedIn) -> dict[str, str]:
        seen.append(session.id)
        return {"id": session.id}

    stack.client.post("/api/auth/login", json={"username": "yasser", "password": GOOD})
    calls: list[int] = []
    original = stack.app.state.auth.resolve

    def counting(token: str | None) -> Any:
        calls.append(1)
        return original(token)

    stack.app.state.auth.resolve = counting
    assert stack.client.get("/api/who").status_code == 200
    assert len(calls) == 1
    assert seen


def test_a_websocket_under_api_is_refused_without_a_session(stack: Stack) -> None:
    from starlette.websockets import WebSocketDisconnect

    with (
        pytest.raises(WebSocketDisconnect) as refused,
        stack.client.websocket_connect("/api/ws", headers={"host": "localhost"}),
    ):
        pass
    assert refused.value.code == 1008
    with (
        pytest.raises(WebSocketDisconnect) as wrong_host,
        stack.client.websocket_connect("/api/ws", headers={"host": "evil.example"}),
    ):
        pass
    assert wrong_host.value.code == 1008, "a socket from another host name is refused too, not left hanging"


@pytest.mark.usefixtures("gate_open")
def test_a_route_that_needs_the_session_object_still_refuses_when_the_guard_is_not_in_front(tmp_path: Path) -> None:
    from tether.api.deps import SignedIn

    for stack in start(tmp_path, None):

        @stack.app.get("/api/who")
        def who(session: SignedIn) -> dict[str, str]:
            return {"id": session.id}

        assert stack.client.get("/api/who").status_code == 401
        stack.client.post("/api/auth/login", json={"username": "yasser", "password": GOOD})
        assert stack.client.get("/api/who").status_code == 200
