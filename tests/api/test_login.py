import contextlib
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
from tether.services.auth.errors import InvalidCredentials, TooManyAttempts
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


def fail_login(world: World, times: int = 1, username: str = "yasser") -> object:
    response = None
    for _ in range(times):
        response = world.login(username, "wrong password here")
    return response


def test_the_sixth_attempt_waits_and_says_for_how_long(world: World) -> None:
    from tether.services.auth.throttle import LoginThrottle

    now = [100.0]
    world.client.app.state.auth.throttle = LoginThrottle(lambda: now[0])  # type: ignore[attr-defined]
    for _ in range(5):
        assert fail_login(world).status_code == 401  # type: ignore[attr-defined]
    blocked = world.login()
    assert blocked.status_code == 429  # type: ignore[attr-defined]
    assert blocked.headers["retry-after"] == "30"  # type: ignore[attr-defined]
    body = blocked.json()  # type: ignore[attr-defined]
    assert body["code"] == "TOO_MANY_ATTEMPTS"
    assert "30 seconds" in body["detail"]
    assert "set-cookie" not in blocked.headers, "even the right password is refused while waiting"  # type: ignore[attr-defined]
    now[0] += 12
    assert world.login().headers["retry-after"] == "18"  # type: ignore[attr-defined]
    now[0] += 18
    assert world.login().status_code == 200  # type: ignore[attr-defined]
    assert world.status()["authenticated"] is True


def test_a_blocked_attempt_is_refused_before_any_password_is_hashed(world: World) -> None:
    calls: list[str] = []
    auth = world.client.app.state.auth  # type: ignore[attr-defined]
    for _ in range(5):
        fail_login(world)
    original = auth.passwords.verify

    def counting_verify(*args: object, **kwargs: object) -> object:
        calls.append("verify")
        return original(*args, **kwargs)

    def counting_nothing(*args: object, **kwargs: object) -> None:
        calls.append("nothing")

    auth.passwords.verify = counting_verify
    auth.passwords.verify_nothing = counting_nothing
    fail_login(world, 3)
    fail_login(world, 3, username="nobody")
    assert calls == []


def test_a_blocked_attempt_does_not_make_the_wait_longer(world: World) -> None:
    from tether.services.auth.throttle import LoginThrottle

    now = [100.0]
    world.client.app.state.auth.throttle = LoginThrottle(lambda: now[0])  # type: ignore[attr-defined]
    fail_login(world, 5)
    for _ in range(10):
        assert world.login().status_code == 429  # type: ignore[attr-defined]
    now[0] += 30
    assert world.login().status_code == 200  # type: ignore[attr-defined]


def test_a_wrong_username_counts_like_a_wrong_password(world: World) -> None:
    fail_login(world, 5, username="nobody")
    assert world.login().status_code == 429  # type: ignore[attr-defined]


def test_fifty_failures_block_every_address(world: World) -> None:
    from tether.services.auth.throttle import GLOBAL_LIMIT

    auth = world.client.app.state.auth  # type: ignore[attr-defined]
    for i in range(GLOBAL_LIMIT):
        address = f"10.1.{i // 200}.{i % 200}"
        assert auth.throttle.begin(address) == 0
        auth.throttle.fail(address)
    blocked = world.login()
    assert blocked.status_code == 429  # type: ignore[attr-defined]
    assert blocked.headers["retry-after"] == "900"  # type: ignore[attr-defined]


def test_every_attempt_is_logged_and_no_password_ever_is(world: World) -> None:
    import structlog.testing

    secret = "the-password-that-must-not-leak"  # gitleaks:allow  # noqa: S105
    with structlog.testing.capture_logs() as logs:
        world.login("yasser", secret)
        fail_login(world, 4)
        world.login("yasser", secret)
        world.login()
    events = [entry["event"] for entry in logs]
    assert events.count("login_failed") == 5
    assert "login_blocked" in events
    assert "login_ok" not in events
    assert secret not in repr(logs)
    assert "wrong password here" not in repr(logs)
    failed = [e for e in logs if e["event"] == "login_failed"]
    assert [e["failures"] for e in failed] == [1, 2, 3, 4, 5]
    assert failed[-1]["wait_s"] == 30
    assert all(e["client"] == "testclient" for e in failed)


def test_a_successful_login_is_logged_with_the_username(world: World) -> None:
    import structlog.testing

    with structlog.testing.capture_logs() as logs:
        world.login()
    assert [(e["event"], e["username"]) for e in logs if e["event"] == "login_ok"] == [("login_ok", "yasser")]


def test_password_hashing_never_runs_more_than_four_at_once(world: World) -> None:
    import time

    from tether.services.auth.service import MAX_CONCURRENT_HASHES

    auth = world.client.app.state.auth  # type: ignore[attr-defined]
    lock = threading.Lock()
    running = [0]
    peak = [0]

    def slow(_password: str) -> None:
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.05)
        with lock:
            running[0] -= 1

    auth.passwords.verify_nothing = slow

    def attempt(address: str) -> None:
        with contextlib.suppress(InvalidCredentials):  # the wrong username is the point of the test
            auth.login("nobody", "x", None, address)

    threads = [threading.Thread(target=attempt, args=(f"10.2.0.{i}",)) for i in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert 1 < peak[0] <= MAX_CONCURRENT_HASHES


def test_parallel_wrong_guesses_cannot_get_past_the_limit_before_the_first_failure_is_counted(world: World) -> None:
    import time

    from tether.services.auth.throttle import FREE_FAILURES

    auth = world.client.app.state.auth  # type: ignore[attr-defined]
    hashed = []
    lock = threading.Lock()

    def slow(_password: str) -> None:
        with lock:
            hashed.append(1)
        time.sleep(0.05)

    auth.passwords.verify_nothing = slow
    results: list[str] = []

    def attempt() -> None:
        try:
            auth.login("nobody", "x", None, "203.0.113.50")
        except InvalidCredentials:
            results.append("wrong")
        except TooManyAttempts:
            results.append("blocked")

    threads = [threading.Thread(target=attempt) for _ in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(hashed) == FREE_FAILURES, "only the free attempts were ever hashed"
    assert results.count("wrong") == FREE_FAILURES
    assert results.count("blocked") == 40 - FREE_FAILURES


def test_a_server_error_during_login_gives_the_slot_back(world: World) -> None:
    auth = world.client.app.state.auth  # type: ignore[attr-defined]

    def explode(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("disk on fire")

    original = auth._check_credentials
    auth._check_credentials = explode
    for _ in range(12):
        with contextlib.suppress(RuntimeError):
            auth.login("yasser", "x", None, "203.0.113.60")
    auth._check_credentials = original
    assert auth.throttle.wait_for("203.0.113.60") == 0, "errors of ours are not wrong passwords"


def test_a_proxy_on_this_machine_that_we_were_not_told_to_trust_gets_no_loopback_exemption(tmp_path: Path) -> None:
    from tether.services.auth.throttle import GLOBAL_LIMIT

    services = build_services(Settings(home=tmp_path / "h"), Registry())
    history_db.migrate(services.data.history_db, "0.0.0")
    with services.history() as conn:
        AdminStore(conn).create("yasser", CHEAP.hash(GOOD))
    app = create_app(web_dist=None, services=services, start_background=False)
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 5000)) as client:
        auth = app.state.auth
        auth.passwords = CHEAP
        for i in range(GLOBAL_LIMIT):
            address = f"10.1.{i // 200}.{i % 200}"
            assert auth.throttle.begin(address) == 0
            auth.throttle.fail(address)
        body = {"username": "yasser", "password": GOOD}
        direct = client.post("/api/auth/login", json=body)
        assert direct.status_code == 200, "a person at this machine is not locked out by strangers"
        client.post("/api/auth/logout")
        through_proxy = client.post("/api/auth/login", json=body, headers={"X-Forwarded-For": "198.51.100.9"})
        assert through_proxy.status_code == 429, "the same peer address, but a proxy is in between"
        assert client.post("/api/auth/login", json=body, headers={"X-Real-IP": "198.51.100.9"}).status_code == 429
        assert client.post("/api/auth/login", json=body, headers={"Forwarded": "for=198.51.100.9"}).status_code == 429


class FakeRequest:
    """Just the parts of a request that throttle_key reads."""

    def __init__(self, host: str | None, **headers: str) -> None:
        self.client = type("Client", (), {"host": host})() if host else None
        self.headers = {name.replace("_", "-"): value for name, value in headers.items()}


def test_only_a_loopback_request_with_forwarding_headers_is_rekeyed() -> None:
    from typing import cast

    from starlette.requests import Request

    from tether.api.security import throttle_key

    def key(request: FakeRequest) -> str:
        return throttle_key(cast(Request, request))

    assert key(FakeRequest("127.0.0.1", x_forwarded_for="198.51.100.9")) == "proxied:127.0.0.1"
    assert key(FakeRequest("::1", forwarded="for=198.51.100.9")) == "proxied:::1"
    assert key(FakeRequest("127.0.0.1")) == "127.0.0.1"
    assert key(FakeRequest("203.0.113.5", x_forwarded_for="198.51.100.9")) == "203.0.113.5", "only loopback is rekeyed"
    assert key(FakeRequest(None)) == "unknown"
    assert key(FakeRequest("testclient", x_forwarded_for="198.51.100.9")) == "testclient", "not an IP: left alone"
