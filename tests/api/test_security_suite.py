"""The API's security tests as one suite (SRS AC-15, NFR-SEC-01 to 04, SDD 11 and 19).

Other files test each guard on its own. This one checks them against the real route table, so a route added later is
covered without anybody remembering to test it, and it runs the acceptance scenario in the order the SRS lists it.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
import structlog.testing
from fastapi import FastAPI
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from tests.api.conftest import Api
from tests.api.test_extensions import ALL_SECRETS, extensions  # noqa: F401 - a fixture
from tests.api.test_login import CHEAP, GOOD
from tether.adapters.registry import Registry
from tether.api.app import create_app
from tether.api.errors import PROBLEM_JSON
from tether.api.security import PUBLIC_ROUTES
from tether.cli import app as cli
from tether.infra.settings import load_settings
from tether.services.auth.throttle import LoginThrottle
from tether.services.container import build_services

STATE_CHANGING = ("POST", "PUT", "PATCH", "DELETE")
NEW_PASSWORD = "a brand new long passphrase"  # gitleaks:allow
runner = CliRunner()


def documented_routes(client: TestClient) -> list[tuple[str, str]]:
    paths: dict[str, Any] = cast(FastAPI, client.app).openapi()["paths"]
    return sorted(
        (m.upper(), p) for p, ops in paths.items() for m in ("get", "put", "post", "delete", "patch") if m in ops
    )


def call(client: TestClient, method: str, path: str, **kwargs: Any) -> Any:
    filled = re.sub(r"\{[^}]+\}", "x", path)
    body: dict[str, Any] | None = {} if method in ("POST", "PUT", "PATCH") else None
    return client.request(method, filled, json=body, **kwargs)


def signed_out(client: TestClient) -> TestClient:
    return TestClient(client.app, base_url="http://localhost")


# --- the guards, against every route in the table ---------------------------------------------------------------


def test_every_route_refuses_a_host_name_that_is_not_this_machines(api_over_fixtures: Api) -> None:
    """DNS rebinding: a hostile page whose name resolves to 127.0.0.1 still sends its own name in Host."""
    client = api_over_fixtures.client
    routes = documented_routes(client)
    assert len(routes) >= 20, "the sweep must be looking at the real route table"
    for method, path in routes:
        response = call(client, method, path, headers={"Host": "evil.example"})
        assert response.status_code == 400, (method, path)
        assert response.json()["code"] == "BAD_HOST", (method, path)


def test_every_state_changing_route_refuses_another_origin_even_with_a_valid_session(api_over_fixtures: Api) -> None:
    """Cross-site request forgery: the cookie goes along with a forged request, the Origin header does not match."""
    client = api_over_fixtures.client
    changing = [(m, p) for m, p in documented_routes(client) if m in STATE_CHANGING]
    assert ("POST", "/api/auth/login") in changing
    assert ("POST", "/api/auth/setup") in changing
    assert ("POST", "/api/mcp/reveal") in changing
    for method, path in changing:
        for origin in ("http://evil.example", "null", "http://localhost:1"):
            response = call(client, method, path, headers={"Origin": origin})
            assert response.status_code == 403, (method, path, origin)
            assert response.json()["code"] == "BAD_ORIGIN", (method, path, origin)


def test_a_forged_login_is_refused_before_its_password_is_looked_at(
    api_over_fixtures: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    hashed: list[str] = []
    auth = api_over_fixtures.client.app.state.auth  # type: ignore[attr-defined]
    real = auth.passwords.verify

    def counting(*args: Any, **kwargs: Any) -> Any:
        hashed.append("x")
        return real(*args, **kwargs)

    monkeypatch.setattr(auth.passwords, "verify", counting)
    response = signed_out(api_over_fixtures.client).post(
        "/api/auth/login", json={"username": "yasser", "password": GOOD}, headers={"Origin": "http://evil.example"}
    )
    assert response.status_code == 403
    assert hashed == []


def test_reads_do_not_need_an_origin_but_are_still_signed_in_only(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    assert client.get("/api/sessions", headers={"Origin": "http://evil.example"}).status_code == 200, (
        "Origin is checked on writes: a read with another Origin gets nothing the page can read (no CORS headers)"
    )
    response = client.get("/api/sessions", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers, "no CORS: another site can never read an answer"
    assert "access-control-allow-credentials" not in response.headers


# --- default deny -----------------------------------------------------------------------------------------------


def test_signed_out_every_route_but_the_public_ones_answers_401_and_says_nothing_else(api_over_fixtures: Api) -> None:
    anonymous = signed_out(api_over_fixtures.client)
    for method, path in documented_routes(anonymous):
        if (method, path) in PUBLIC_ROUTES:
            continue
        response = call(anonymous, method, path)
        assert response.status_code == 401, (method, path)
        assert response.headers["content-type"].startswith(PROBLEM_JSON)
        assert response.json()["code"] == "UNAUTHENTICATED", (method, path)
        assert set(response.json()) <= {"type", "title", "status", "detail", "instance", "code", "request_id"}


def test_default_deny_covers_routes_that_do_not_exist_so_nothing_leaks_about_the_route_table(
    api_over_fixtures: Api,
) -> None:
    anonymous = signed_out(api_over_fixtures.client)
    for path in ("/api/nope", "/api/admin", "/api/sessions/../auth/account", "/api/%2e%2e/system/status", "/api/"):
        assert anonymous.get(path).status_code == 401, path
        assert anonymous.post(path, json={}).status_code == 401, path


@pytest.mark.parametrize(
    "cookie",
    [
        "",
        "x",
        "tether_session=",
        "tether_session=not-a-real-value",
        "tether_session=" + "A" * 5000,
        "tether_session=%00",
    ],
)
def test_a_missing_forged_or_oversized_cookie_is_the_same_401(api_over_fixtures: Api, cookie: str) -> None:
    anonymous = signed_out(api_over_fixtures.client)
    response = anonymous.get("/api/sessions", headers={"Cookie": cookie} if cookie else {})
    assert response.status_code == 401


def test_a_session_id_is_not_accepted_as_a_cookie_value_when_it_is_the_stored_hash(api_over_fixtures: Api) -> None:
    """Only a hash of the cookie is stored, so reading the database must not be enough to sign in."""
    services = api_over_fixtures.services
    with services.history() as conn:
        stored = conn.execute("SELECT id_hash FROM auth_sessions").fetchone()[0]
    anonymous = signed_out(api_over_fixtures.client)
    assert anonymous.get("/api/sessions", headers={"Cookie": f"tether_session={stored}"}).status_code == 401


# --- what an error says -----------------------------------------------------------------------------------------


def test_errors_are_problem_documents_that_carry_no_internals_and_never_echo_a_password(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    secret_in_body = "hunter2-should-never-come-back"  # gitleaks:allow
    probes = [
        client.get("/api/sessions/does-not-exist"),
        client.get("/api/sessions", params={"limit": "many"}),
        client.get("/api/search", params={"q": "x" * 10_000}),
        client.post("/api/mcp/reveal", json={"key": 5, "field": secret_in_body}),
        signed_out(client).post("/api/auth/login", json={"username": ["a"], "password": {"p": secret_in_body}}),
        signed_out(client).post("/api/auth/login", content=b"{not json" + secret_in_body.encode()),
        client.patch("/api/auth/account", json={"current_password": 7, "new_password": secret_in_body}),
    ]
    for response in probes:
        assert 400 <= response.status_code < 500, response.text
        assert response.headers["content-type"].startswith(PROBLEM_JSON), response.text
        text = response.text
        assert secret_in_body not in text, "a submitted value is never sent back"
        for needle in ("Traceback", 'File "', "/app/src", "site-packages", "sqlite3.", "pydantic_core"):
            assert needle not in text, needle
        assert response.json()["code"]


def test_a_server_error_is_a_plain_500_with_a_request_id_and_no_detail(
    api_over_fixtures: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("secret internals /home/someone/token=abc123")

    monkeypatch.setattr("tether.api.sessions.listing.list_sessions", boom)
    client = TestClient(api_over_fixtures.client.app, base_url="http://localhost", raise_server_exceptions=False)
    client.cookies.update(api_over_fixtures.client.cookies)
    response = client.get("/api/sessions")
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert response.json()["request_id"]
    assert "internals" not in response.text
    assert "abc123" not in response.text


# --- secrets ------------------------------------------------------------------------------------------------------


def read_paths(api: Api) -> list[str]:
    client = api.client
    paths = ["/api/system/status", "/api/sessions", "/api/accounts", "/api/skills", "/api/mcp", "/api/openapi.json"]
    paths += [f"/api/search?q={word}" for word in ("github", "token", "docs", "Authorization", "mcpServers")]
    for key in [r["key"] for r in api_rows(client, "/api/mcp")]:
        paths.append(f"/api/mcp/{key}")
    for key in [r["key"] for r in api_rows(client, "/api/skills")]:
        paths.append(f"/api/skills/{key}")
    paths.append("/api/mcp/not-a-key")
    return paths


def api_rows(client: TestClient, path: str) -> list[dict[str, str]]:
    matrix = client.get(path).json()
    return [{"key": cell["key"]} for row in matrix["rows"] for cell in row["cells"].values() if cell["key"]]


def test_no_secret_is_in_any_read_response_or_in_the_log(extensions: Api) -> None:  # noqa: F811
    with structlog.testing.capture_logs() as logs:
        bodies = {path: extensions.client.get(path) for path in read_paths(extensions)}
    assert any(path.startswith("/api/mcp/") and r.status_code == 200 for path, r in bodies.items())
    for path, response in bodies.items():
        for secret in ALL_SECRETS:
            assert secret not in response.text, (path, secret)
    assert not any(secret in json.dumps(logs, default=str) for secret in ALL_SECRETS)


def test_the_index_file_holds_no_secret(extensions: Api) -> None:  # noqa: F811
    index = extensions.services.data.index_db
    raw = b"".join(p.read_bytes() for p in index.parent.glob(f"{index.name}*") if p.is_file())
    assert raw, "the index must have been built"
    for secret in ALL_SECRETS:
        assert secret.encode() not in raw, secret


def test_revealing_a_secret_needs_a_session_an_own_origin_and_leaves_no_value_in_the_log(extensions: Api) -> None:  # noqa: F811
    client = extensions.client
    key = next(r["key"] for r in api_rows(client, "/api/mcp"))
    body = {"key": key, "field": "env", "name": "GITHUB_TOKEN"}
    assert signed_out(client).post("/api/mcp/reveal", json=body).status_code == 401
    assert client.post("/api/mcp/reveal", json=body, headers={"Origin": "http://evil.example"}).status_code == 403
    with structlog.testing.capture_logs() as logs:
        answered = client.post("/api/mcp/reveal", json=body)
    assert answered.status_code in (200, 404)
    for secret in ALL_SECRETS:
        assert secret not in json.dumps(logs, default=str)
    assert any(entry["event"] == "mcp_secret_revealed" for entry in logs) or answered.status_code == 404


# --- the acceptance scenario ----------------------------------------------------------------------------------


@pytest.fixture
def fresh_server(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, str, list[float]]]:
    """A started server on an empty data folder: the client, the setup code it printed, and the throttle's clock."""
    monkeypatch.setenv("TETHER_HOME", str(tmp_path / "data"))
    app = create_app(web_dist=None, services=build_services(load_settings(), Registry()), start_background=False)
    now = [1000.0]
    with TestClient(app, base_url="http://localhost") as client:
        app.state.auth.passwords = CHEAP
        app.state.auth.throttle = LoginThrottle(lambda: now[0])
        match = re.search(r"#code=(\S+)", capfd.readouterr().err)
        assert match, "the server must print the setup link"
        yield client, match.group(1), now


def test_ac15_setup_needs_the_code_the_api_is_closed_wrong_passwords_wait_and_a_reset_ends_everything(
    fresh_server: tuple[TestClient, str, list[float]],
) -> None:
    client, code, now = fresh_server
    anonymous = signed_out(client)

    # 1. Setup without the code is refused, and nothing was created.
    refused = anonymous.post("/api/auth/setup", json={"code": "guess", "username": "yasser", "password": GOOD})
    assert refused.status_code == 403
    assert refused.json()["code"] == "SETUP_CODE_INVALID"
    assert anonymous.get("/api/auth/status").json()["setup_required"] is True

    # 2. Before an admin exists the API is closed too: only health, status and setup answer.
    assert anonymous.get("/api/sessions").status_code == 401
    assert anonymous.get("/api/health").status_code == 200

    # 3. With the code the admin is created and the app opens.
    created = client.post("/api/auth/setup", json={"code": code, "username": "yasser", "password": GOOD})
    assert created.status_code == 200
    assert client.get("/api/sessions").status_code == 200
    first_browser = dict(client.cookies)
    assert anonymous.post("/api/auth/setup", json={"code": code, "username": "x", "password": GOOD}).status_code == 409

    # 4. Call the API without signing in: every route except health, status, setup, login and logout answers 401.
    for method, path in documented_routes(anonymous):
        if (method, path) not in PUBLIC_ROUTES:
            assert call(anonymous, method, path).status_code == 401, (method, path)

    # 5. Sign in with a wrong password 6 times: the sixth has to wait.
    wrong = {"username": "yasser", "password": "not the password at all"}
    for attempt in range(1, 6):
        assert anonymous.post("/api/auth/login", json=wrong).status_code == 401, attempt
    sixth = anonymous.post("/api/auth/login", json=wrong)
    assert sixth.status_code == 429
    assert int(sixth.headers["retry-after"]) > 0
    assert anonymous.post("/api/auth/login", json={"username": "yasser", "password": GOOD}).status_code == 429, (
        "the right password waits too"
    )

    # 6. `tether admin reset-password`: the old password and every earlier sign-in stop working.
    reset = runner.invoke(cli, ["admin", "reset-password"], input=f"{NEW_PASSWORD}\n{NEW_PASSWORD}\n")
    assert reset.exit_code == 0, reset.output
    assert NEW_PASSWORD not in reset.output
    assert client.get("/api/sessions").status_code == 401, "the session from before the reset is gone"
    stale = TestClient(client.app, base_url="http://localhost")
    stale.cookies.update(first_browser)
    assert stale.get("/api/sessions").status_code == 401
    now[0] += 3600
    assert anonymous.post("/api/auth/login", json={"username": "yasser", "password": GOOD}).status_code == 401
    now[0] += 3600
    back = anonymous.post("/api/auth/login", json={"username": "yasser", "password": NEW_PASSWORD})
    assert back.status_code == 200
    assert anonymous.get("/api/sessions").status_code == 200
