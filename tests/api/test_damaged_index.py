"""A page that meets a damaged index starts its repair and says so (SDD 11.5)."""

import sqlite3
import time
from pathlib import Path

import pytest

from tests.api.conftest import Api
from tests.damage import damage_table


def test_a_request_that_meets_damage_starts_the_repair(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    before = api.client.get("/api/sessions").json()["total"]
    damage_table(api.services.data.index_db, "sessions")

    answer = api.client.get("/api/sessions")

    assert (answer.status_code, answer.json()["code"]) == (503, "INDEX_REBUILDING")
    deadline = time.monotonic() + 10
    while (again := api.client.get("/api/sessions")).status_code != 200 or again.json()["total"] != before:
        assert time.monotonic() < deadline, again.text
        time.sleep(0.05)


REBUILD = "/api/system/index/rebuild"


def wait_for_total(api: Api, total: int) -> None:
    deadline = time.monotonic() + 10
    while (again := api.client.get("/api/sessions")).status_code != 200 or again.json()["total"] != total:
        assert time.monotonic() < deadline, again.text
        time.sleep(0.05)


def damage_twice(api: Api, total: int) -> None:
    """The second time comes soon after the first, so the automatic repair leaves the index as it is."""
    damage_table(api.services.data.index_db, "sessions")
    assert api.client.get("/api/sessions").status_code == 503
    wait_for_total(api, total)
    damage_table(api.services.data.index_db, "sessions")
    assert api.client.get("/api/sessions").status_code == 500


def test_the_index_is_built_again_when_the_person_asks(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    before = api.client.get("/api/sessions").json()["total"]
    with api.services.index() as conn:
        conn.execute("DELETE FROM sessions")
    assert api.client.get("/api/sessions").json()["total"] == 0

    assert api.client.post(REBUILD).status_code == 204

    wait_for_total(api, before)
    assert api.client.get("/api/auth/status").json()["username"] == "yasser", "the sign-in is in history.db"


def test_the_status_still_answers_when_the_repair_gave_up_and_a_rebuild_helps(api_over_fixtures: Api) -> None:
    """The page shows its notice, and the button on it, from the status."""
    api = api_over_fixtures
    before = api.client.get("/api/sessions").json()["total"]
    damage_twice(api, before)

    status = api.client.get("/api/system/status")

    assert status.status_code == 200, status.text
    warnings = {w["code"]: w["message"] for w in status.json()["warnings"]}
    assert set(warnings) == {"index_damaged"}
    assert "another copy of Tether.ai" in warnings["index_damaged"]

    assert api.client.post(REBUILD).status_code == 204

    wait_for_total(api, before)
    assert api.client.get("/api/system/status").json()["warnings"] == []


def test_a_damaged_index_that_cannot_be_repaired_is_said(
    api_over_fixtures: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = api_over_fixtures
    damage_table(api.services.data.index_db, "sessions")

    def full(path: Path) -> None:
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr("tether.index.db.empty", full)

    status = api.client.get("/api/system/status")

    assert status.status_code == 200, status.text
    warnings = {w["code"]: w["message"] for w in status.json()["warnings"]}
    assert set(warnings) == {"index_damaged"}
    assert "database or disk is full" in warnings["index_damaged"]


def test_a_scan_that_failed_for_another_reason_is_not_called_damage(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    state = api.client.app.state.background.state  # type: ignore[attr-defined]
    state.error = "OperationalError: database is locked"
    codes = [w["code"] for w in api.client.get("/api/system/status").json()["warnings"]]
    assert codes == ["scan_crashed"]


def test_a_rebuild_needs_a_sign_in(api_over_fixtures: Api) -> None:
    api_over_fixtures.client.cookies.clear()
    assert api_over_fixtures.client.post(REBUILD).status_code == 401


def test_a_rebuild_is_not_a_change_to_agent_files(api_over_fixtures: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api_over_fixtures.services.settings, "read_only", True)
    assert api_over_fixtures.client.post(REBUILD).status_code == 204


def test_a_rebuild_that_fails_says_why_and_what_to_do(api_over_fixtures: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    def full(path: Path) -> None:
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr("tether.index.db.empty", full)

    answer = api_over_fixtures.client.post(REBUILD)

    assert (answer.status_code, answer.json()["code"]) == (500, "INDEX_REBUILD_FAILED")
    assert "database or disk is full" in answer.json()["detail"]
    assert "tether index rebuild" in answer.json()["detail"]
