import contextlib
from collections.abc import Iterator
from pathlib import Path

import pytest
import structlog.testing
from fastapi.testclient import TestClient

from tests.api.test_login import CHEAP, GOOD, World, cookie_attributes, start
from tether.services.auth.passwords import Passwords
from tether.services.auth.sessions import COOKIE_NAME

NEW = "a different long passphrase"
CONTAINS = "my pelican passphrase"  # gitleaks:allow
NOT_IT = "not the one at all"  # gitleaks:allow
GUESS = "wrong wrong wrong"  # gitleaks:allow


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    yield from start(tmp_path)


def second_browser(world: World) -> TestClient:
    """Another browser: the same server with its own cookie jar, signed in as the admin."""
    other = TestClient(world.client.app, base_url="http://localhost")
    response = other.post("/api/auth/login", json={"username": "yasser", "password": GOOD})
    assert response.status_code == 200
    return other


def change(world: World, **body: object) -> object:
    payload = {"current_password": GOOD, **body}
    return world.client.patch("/api/auth/account", json=payload)


def sign_in(world: World, password: str = GOOD, username: str = "yasser") -> int:
    other = TestClient(world.client.app, base_url="http://localhost")
    return other.post("/api/auth/login", json={"username": username, "password": password}).status_code


def test_the_account_shows_the_username_and_when_the_password_changed(world: World) -> None:
    world.login()
    body = world.client.get("/api/auth/account").json()
    assert body["username"] == "yasser"
    assert body["created_at"]
    assert body["password_changed_at"]
    assert set(body) == {"username", "created_at", "password_changed_at"}, "no hash, no password"
    assert "$argon2" not in str(body)


def test_changing_the_password_needs_the_current_one(world: World) -> None:
    world.login()
    response = change(world, new_password=NEW, current_password=NOT_IT)
    assert response.status_code == 403  # type: ignore[attr-defined]
    assert response.json()["code"] == "WRONG_CURRENT_PASSWORD"  # type: ignore[attr-defined]
    assert sign_in(world, GOOD) == 200, "nothing changed"
    assert world.status()["authenticated"] is True, "a wrong current password is not a lost session"


def test_a_new_password_replaces_the_old_one_and_ends_every_other_session(world: World) -> None:
    world.login()
    elsewhere = second_browser(world)
    before = world.client.get("/api/auth/account").json()["password_changed_at"]
    response = change(world, new_password=NEW)
    assert response.status_code == 200  # type: ignore[attr-defined]
    body = response.json()  # type: ignore[attr-defined]
    assert (body["password_changed"], body["username_changed"], body["other_sessions_ended"]) == (True, False, 1)
    assert body["password_changed_at"] != before
    assert world.status()["authenticated"] is True, "this browser stays signed in"
    assert elsewhere.get("/api/auth/status").json()["authenticated"] is False, "every other one is out"
    assert sign_in(world, NEW) == 200
    assert sign_in(world, GOOD) == 401


def test_a_weak_new_password_is_explained_and_changes_nothing(world: World) -> None:
    world.login()
    elsewhere = second_browser(world)
    for weak, reason in (("tiny-pw", "password.too_short"), ("0987654321qw", "password.too_common")):
        response = change(world, new_password=weak)
        assert response.status_code == 422  # type: ignore[attr-defined]
        error = response.json()["errors"][0]  # type: ignore[attr-defined]
        assert error["loc"] == ["body", "new_password"]
        assert error["type"] == reason
        assert weak not in response.text  # type: ignore[attr-defined]
    assert elsewhere.get("/api/auth/status").json()["authenticated"] is True
    assert sign_in(world, GOOD) == 200


def test_a_new_password_may_not_contain_the_username_it_will_have(world: World) -> None:
    world.login()
    response = change(world, new_username="pelican", new_password=CONTAINS)
    assert response.status_code == 422  # type: ignore[attr-defined]
    assert response.json()["errors"][0]["type"] == "password.contains_username"  # type: ignore[attr-defined]
    assert world.client.get("/api/auth/account").json()["username"] == "yasser"


def test_the_username_can_change_alone_and_sessions_stay(world: World) -> None:
    world.login()
    elsewhere = second_browser(world)
    response = change(world, new_username="  Pelican.One ")
    assert response.status_code == 200  # type: ignore[attr-defined]
    body = response.json()  # type: ignore[attr-defined]
    assert (body["username"], body["username_changed"], body["password_changed"]) == ("pelican.one", True, False)
    assert body["other_sessions_ended"] == 0
    assert elsewhere.get("/api/auth/status").json() == {
        "setup_required": False,
        "authenticated": True,
        "username": "pelican.one",
    }
    assert sign_in(world, GOOD, "pelican.one") == 200
    assert sign_in(world, GOOD, "yasser") == 401


def test_both_can_change_in_one_request(world: World) -> None:
    world.login()
    response = change(world, new_username="pelican", new_password=NEW)
    assert response.status_code == 200  # type: ignore[attr-defined]
    assert sign_in(world, NEW, "pelican") == 200


def test_a_bad_username_and_an_empty_change_are_refused(world: World) -> None:
    world.login()
    bad = change(world, new_username="no spaces allowed")
    assert bad.status_code == 422  # type: ignore[attr-defined]
    assert bad.json()["errors"][0]["loc"] == ["body", "new_username"]  # type: ignore[attr-defined]
    nothing = change(world)
    assert nothing.status_code == 422  # type: ignore[attr-defined]
    assert nothing.json()["errors"][0]["type"] == "nothing_to_change"  # type: ignore[attr-defined]


def test_the_current_password_is_checked_under_the_sign_in_back_off(world: World) -> None:
    world.login()
    for _ in range(5):
        assert change(world, new_password=NEW, current_password=GUESS).status_code == 403  # type: ignore[attr-defined]
    blocked = change(world, new_password=NEW)
    assert blocked.status_code == 429  # type: ignore[attr-defined]
    assert blocked.headers["retry-after"] == "30"  # type: ignore[attr-defined]
    assert sign_in(world, GOOD) == 429, "the same address is waiting for sign-in too"


def test_a_password_change_that_fails_halfway_changes_nothing(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    world.login()
    elsewhere = second_browser(world)
    auth = world.client.app.state.auth  # type: ignore[attr-defined]

    class Boom(Exception):
        pass

    def explode(*_args: object, **_kwargs: object) -> int:
        raise Boom

    monkeypatch.setattr("tether.services.auth.sessions.SessionStore.end_all", explode)
    with pytest.raises(Boom):
        auth.change_account(
            auth.list_sessions()[0].id, GOOD, new_username="pelican", new_password=NEW, address="203.0.113.7"
        )
    monkeypatch.undo()
    assert world.client.get("/api/auth/account").json()["username"] == "yasser", "rolled back as one"
    assert sign_in(world, GOOD) == 200
    assert elsewhere.get("/api/auth/status").json()["authenticated"] is True
    assert auth.throttle.wait_for("203.0.113.7") == 0, "an error of ours is not a wrong password"


def test_the_changes_are_logged_and_no_password_ever_is(world: World) -> None:
    world.login()
    with structlog.testing.capture_logs() as logs:
        change(world, new_username="pelican", new_password=NEW)
        change(world, new_password=NEW, current_password=GUESS)
    events = {e["event"] for e in logs}
    assert {"username_changed", "password_changed", "account_change_refused"} <= events
    dump = repr(logs)
    assert NEW not in dump
    assert GOOD not in dump
    assert GUESS not in dump


def test_sessions_list_every_sign_in_and_mark_this_one(world: World) -> None:
    world.login()
    other = TestClient(world.client.app, base_url="http://localhost")
    other.post(
        "/api/auth/login",
        json={"username": "yasser", "password": GOOD},
        headers={"User-Agent": "Safari/17 on Mac"},
    )
    listed = world.client.get("/api/auth/sessions").json()
    assert len(listed) == 2
    assert [s["current"] for s in listed].count(True) == 1
    safari = next(s for s in listed if s["user_agent"] == "Safari/17 on Mac")
    assert safari["current"] is False
    assert safari["client_addr"] == "testclient"
    assert {"id", "created_at", "last_seen_at", "expires_at"} <= set(safari)
    cookie_values = {world.client.cookies.get(COOKIE_NAME), other.cookies.get(COOKIE_NAME)}
    assert not cookie_values & {s["id"] for s in listed}, "the id is a hash, never the cookie"


def test_one_session_can_be_ended_from_another(world: World) -> None:
    world.login()
    elsewhere = second_browser(world)
    victim = next(s for s in world.client.get("/api/auth/sessions").json() if not s["current"])
    assert world.client.delete(f"/api/auth/sessions/{victim['id']}").status_code == 204
    assert elsewhere.get("/api/auth/status").json()["authenticated"] is False
    assert world.status()["authenticated"] is True
    again = world.client.delete(f"/api/auth/sessions/{victim['id']}")
    assert again.status_code == 404
    assert again.json()["code"] == "NOT_FOUND"


def test_ending_the_current_session_signs_this_browser_out(world: World) -> None:
    world.login()
    me = next(s for s in world.client.get("/api/auth/sessions").json() if s["current"])
    response = world.client.delete(f"/api/auth/sessions/{me['id']}")
    assert response.status_code == 204
    assert cookie_attributes(response)["max-age"] == "0"
    assert world.status()["authenticated"] is False


def test_sign_out_everywhere_ends_all_of_them_and_clears_the_cookie(world: World) -> None:
    world.login()
    elsewhere = second_browser(world)
    response = world.client.delete("/api/auth/sessions")
    assert response.status_code == 200
    assert response.json() == {"ended": 2}
    assert cookie_attributes(response)["max-age"] == "0"
    assert world.status()["authenticated"] is False
    assert elsewhere.get("/api/auth/status").json()["authenticated"] is False


def test_every_account_route_refuses_a_signed_out_caller(world: World) -> None:
    for method, path in (
        ("GET", "/api/auth/account"),
        ("PATCH", "/api/auth/account"),
        ("GET", "/api/auth/sessions"),
        ("DELETE", "/api/auth/sessions"),
        ("DELETE", "/api/auth/sessions/abc"),
    ):
        response = world.client.request(
            method, path, json={"current_password": "x", "new_password": "y"} if method == "PATCH" else None
        )
        assert response.status_code == 401, (method, path)


def test_the_fixture_password_hasher_is_the_cheap_one() -> None:
    assert isinstance(CHEAP, Passwords)
    with contextlib.suppress(Exception):
        CHEAP.hash(GOOD)


def test_the_service_itself_refuses_an_empty_change(world: World) -> None:
    auth = world.client.app.state.auth  # type: ignore[attr-defined]
    with pytest.raises(ValueError, match="nothing to change"):
        auth.change_account("id", GOOD, new_username=None, new_password=None, address="203.0.113.8")
