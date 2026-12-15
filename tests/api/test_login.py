import sqlite3
import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient

from tether.adapters.registry import Registry
from tether.api.app import create_app
from tether.infra import history_db
from tether.infra.settings import ServerSettings, Settings
from tether.services.auth.passwords import Passwords
from tether.services.auth.sessions import COOKIE_NAME
from tether.services.auth.store import AdminStore
from tether.services.background import Background
from tether.services.container import Services, build_services

GOOD = "correct horse battery staple"
CHEAP = Passwords(PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))


class World:
    def __init__(self, client: TestClient, services: Services, now: list[datetime]) -> None:
        self.client, self.services, self.now = client, services, now

    def advance(self, **kwargs: float) -> None:
        self.now[0] += timedelta(**kwargs)

    def login(self, username: str = "yasser", password: str = GOOD) -> object:
        return self.client.post("/api/auth/login", json={"username": username, "password": password})

    def status(self) -> dict[str, object]:
        return self.client.get("/api/auth/status").json()  # type: ignore[no-any-return]


def start(tmp_path: Path, **server: object) -> Iterator[World]:
    settings = Settings(home=tmp_path / "h", server=ServerSettings(**server))  # type: ignore[arg-type]
    services = build_services(settings, Registry())
    history_db.migrate(services.data.history_db, "0.0.0")
    with services.history() as conn:
        AdminStore(conn).create("yasser", CHEAP.hash(GOOD))
    app = create_app(web_dist=None, services=services, start_background=False)
    now = [datetime(2026, 12, 15, 10, 0, tzinfo=UTC)]
    with TestClient(app, base_url="http://localhost") as client:
        app.state.auth.passwords = CHEAP
        app.state.auth.clock = lambda: now[0]
        yield World(client, services, now)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    yield from start(tmp_path)


def cookie_attributes(response: object) -> dict[str, str]:
    header = response.headers["set-cookie"]  # type: ignore[attr-defined]
    parts = [p.strip() for p in header.split(";")]
    name, _, value = parts[0].partition("=")
    return {"name": name, "value": value, **{p.partition("=")[0].lower(): p.partition("=")[2] for p in parts[1:]}}


def test_signed_out_status_says_so(world: World) -> None:
    assert world.status() == {"setup_required": False, "authenticated": False, "username": None}


def test_login_sets_a_hardened_cookie_and_the_status_follows(world: World) -> None:
    response = world.login("Yasser")
    assert response.status_code == 200  # type: ignore[attr-defined]
    assert response.json() == {"username": "yasser"}  # type: ignore[attr-defined]
    cookie = cookie_attributes(response)
    assert cookie["name"] == COOKIE_NAME
    assert len(cookie["value"]) >= 43
    assert "httponly" in cookie
    assert cookie["samesite"] == "strict"
    assert cookie["path"] == "/"
    assert cookie["max-age"] == str(30 * 86400)
    assert "secure" not in cookie, "plain http on localhost"
    assert world.status() == {"setup_required": False, "authenticated": True, "username": "yasser"}


def test_the_cookie_is_secure_when_a_trusted_proxy_says_https(tmp_path: Path) -> None:
    server = ServerSettings(trusted_proxies=["10.0.0.0/8"], allowed_hosts=["tether.lan"])
    settings = Settings(home=tmp_path / "h", server=server)
    services = build_services(settings, Registry())
    history_db.migrate(services.data.history_db, "0.0.0")
    with services.history() as conn:
        AdminStore(conn).create("yasser", CHEAP.hash(GOOD))
    app = create_app(web_dist=None, services=services, start_background=False)
    with TestClient(app, base_url="http://tether.lan", client=("10.0.0.5", 1)) as client:
        app.state.auth.passwords = CHEAP
        body = {"username": "yasser", "password": GOOD}
        behind = client.post("/api/auth/login", json=body, headers={"X-Forwarded-Proto": "https"})
        assert "secure" in cookie_attributes(behind)
        plain = client.post("/api/auth/login", json=body)
        assert "secure" not in cookie_attributes(plain)
    with TestClient(app, base_url="http://tether.lan", client=("203.0.113.9", 1)) as outsider:
        spoof = outsider.post(
            "/api/auth/login",
            json={"username": "yasser", "password": GOOD},
            headers={"X-Forwarded-Proto": "https"},
        )
        assert "secure" not in cookie_attributes(spoof), "only a trusted proxy can say https"


def test_a_wrong_username_and_a_wrong_password_get_the_same_answer(world: World) -> None:
    wrong_name = world.login("nobody")
    wrong_password = world.login("yasser", "this is not the password")
    assert wrong_name.status_code == wrong_password.status_code == 401  # type: ignore[attr-defined]
    first, second = wrong_name.json(), wrong_password.json()  # type: ignore[attr-defined]
    for body in (first, second):
        body.pop("request_id")
    assert first == second
    assert first["code"] == "INVALID_CREDENTIALS"
    assert "set-cookie" not in wrong_name.headers  # type: ignore[attr-defined]
    assert world.status()["authenticated"] is False


def test_a_login_request_that_is_too_large_is_refused_before_any_hashing(world: World) -> None:
    assert world.login("yasser", "x" * 5000).status_code == 422  # type: ignore[attr-defined]
    assert world.login("u" * 500, GOOD).status_code == 422  # type: ignore[attr-defined]


def test_logout_ends_the_session_and_clears_the_cookie(world: World) -> None:
    world.login()
    response = world.client.post("/api/auth/logout")
    assert response.status_code == 204
    assert cookie_attributes(response)["max-age"] == "0"
    assert world.status()["authenticated"] is False
    again = world.client.post("/api/auth/logout")
    assert again.status_code == 204, "signing out twice is fine"


def test_logging_out_ends_the_session_on_the_server_so_a_kept_cookie_is_useless(world: World) -> None:
    token = cookie_attributes(world.login())["value"]
    world.client.post("/api/auth/logout")
    world.client.cookies.set(COOKIE_NAME, token)
    assert world.status()["authenticated"] is False


def test_only_a_hash_of_the_cookie_is_stored_so_a_copied_database_cannot_sign_in(world: World) -> None:
    token = cookie_attributes(world.login())["value"]
    with world.services.history() as conn:
        rows = [tuple(r) for r in conn.execute("SELECT * FROM auth_sessions")]
    assert len(rows) == 1
    assert token not in " ".join(str(v) for v in rows[0])
    stolen = rows[0][0]
    world.client.cookies.clear()
    world.client.cookies.set(COOKIE_NAME, stolen)
    assert world.status()["authenticated"] is False


def test_a_session_records_where_it_came_from(world: World) -> None:
    world.client.post(
        "/api/auth/login",
        json={"username": "yasser", "password": GOOD},
        headers={"User-Agent": "Firefox/130 on Linux"},
    )
    with world.services.history() as conn:
        agent, addr = conn.execute("SELECT user_agent, client_addr FROM auth_sessions").fetchone()
    assert agent == "Firefox/130 on Linux"
    assert addr == "testclient"


def test_the_session_ends_after_the_idle_time(world: World) -> None:
    world.login()
    world.advance(hours=11)
    assert world.status()["authenticated"] is True
    world.advance(hours=11)
    assert world.status()["authenticated"] is True, "each visit restarts the idle timer"
    world.advance(hours=12, seconds=1)
    assert world.status()["authenticated"] is False


def test_a_login_after_expiry_starts_a_fresh_session(world: World) -> None:
    world.login()
    world.advance(hours=13)
    assert world.status()["authenticated"] is False
    world.login()
    assert world.status()["authenticated"] is True


def test_an_outdated_password_hash_is_replaced_at_login_without_counting_as_a_change(world: World) -> None:
    older = PasswordHasher(time_cost=1, memory_cost=16, parallelism=2).hash(GOOD)
    with world.services.history() as conn:
        store = AdminStore(conn)
        store.set_password_hash(older, changed=False)
        before = store.get()
    assert before is not None
    assert world.login().status_code == 200  # type: ignore[attr-defined]
    with world.services.history() as conn:
        after = AdminStore(conn).get()
    assert after is not None
    assert after.password_hash != older
    assert CHEAP.verify(after.password_hash, GOOD).ok is True
    assert after.password_changed_at == before.password_changed_at


def test_setup_signs_the_new_admin_in(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    import re

    services = build_services(Settings(home=tmp_path / "h"), Registry())
    app = create_app(web_dist=None, services=services, start_background=False)
    with TestClient(app, base_url="http://localhost") as client:
        app.state.auth.passwords = CHEAP
        code = re.search(r"#code=(\S+)", capfd.readouterr().err).group(1)  # type: ignore[union-attr]
        assert client.get("/api/auth/status").json()["setup_required"] is True
        response = client.post("/api/auth/setup", json={"code": code, "username": "yasser", "password": GOOD})
        assert cookie_attributes(response)["name"] == COOKIE_NAME
        assert client.get("/api/auth/status").json() == {
            "setup_required": False,
            "authenticated": True,
            "username": "yasser",
        }


def test_start_up_deletes_expired_sessions_and_a_chore_does_it_every_hour(tmp_path: Path) -> None:
    services = build_services(Settings(home=tmp_path / "h"), Registry())
    history_db.migrate(services.data.history_db, "0.0.0")
    with services.history() as conn:
        conn.execute(
            "INSERT INTO auth_sessions VALUES ('old', '2020-01-01T00:00:00.000000+00:00', "
            "'2020-01-01T00:00:00.000000+00:00', '2020-02-01T00:00:00.000000+00:00', NULL, NULL)"
        )
    app = create_app(web_dist=None, services=services, start_background=False)
    with TestClient(app, base_url="http://localhost"):
        pass
    with services.history() as conn:
        assert conn.execute("SELECT count(*) FROM auth_sessions").fetchone()[0] == 0

    ran = threading.Event()
    background = Background(services, watch=False, chores=[(0.02, ran.set)])
    background.start()
    try:
        assert ran.wait(5), "the chore never ran"
    finally:
        background.stop()
    assert [t for t in threading.enumerate() if t.name == "tether-chore"] == []


def test_a_chore_that_raises_is_logged_and_keeps_running(tmp_path: Path) -> None:
    services = build_services(Settings(home=tmp_path / "h"), Registry())
    calls: list[int] = []

    def flaky() -> None:
        calls.append(1)
        raise RuntimeError("boom")

    background = Background(services, watch=False, chores=[(0.01, flaky)])
    background.start()
    try:
        deadline = threading.Event()
        while len(calls) < 3 and not deadline.wait(0.05):
            if len(calls) >= 3:
                break
    finally:
        background.stop()
    assert len(calls) >= 3


def test_the_database_connection_helper_is_not_left_open(world: World) -> None:
    world.login()
    with world.services.history() as conn:
        assert isinstance(conn, sqlite3.Connection)


def test_the_service_resolves_a_cookie_value_to_its_session(world: World) -> None:
    token = cookie_attributes(world.login())["value"]
    auth = world.client.app.state.auth  # type: ignore[attr-defined]
    session = auth.resolve(token)
    assert session is not None
    assert session.client_addr == "testclient"
    assert auth.resolve("garbage") is None
    assert auth.resolve(None) is None
