import sqlite3
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.api.conftest import Api
from tether.services.background import Background
from tether.services.scanner import UNREAD


def get_status(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/system/status")
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def test_status_needs_a_session(api_over_fixtures: Api) -> None:
    signed_out = TestClient(api_over_fixtures.client.app, base_url="http://localhost")
    assert signed_out.get("/api/system/status").status_code == 401


def test_status_lists_the_adapters_the_index_and_no_secrets(api_over_fixtures: Api) -> None:
    body = get_status(api_over_fixtures.client)
    assert set(body) == {"version", "read_only", "writes_enabled", "adapters", "warnings", "index"}
    assert body["read_only"] is False
    claude = next(a for a in body["adapters"] if a["id"] == "claude")
    assert claude["name"] == "Claude"
    assert "sessions.read" in claude["capabilities"]
    assert claude["writable"] is True, "the adapter can make changes; whether the app lets it is writes_enabled"
    assert claude["profiles"] >= 1
    assert body["index"]["sessions"] == 5, "the fixture has six, one of them archived"
    assert body["index"]["last_full_scan"] is not None
    assert body["index"]["scan"]["running"] is False
    assert body["index"]["scan"]["started_at"] is None, "no background scan was started in this test"
    assert body["index"]["watcher"] == "off"
    assert str(api_over_fixtures.home) not in str(body), "no path of the user's machine is revealed"


def test_the_counts_leave_out_archived_and_hidden_sessions(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    before = get_status(client)["index"]["sessions"]
    with api_over_fixtures.services.index() as conn:
        first, second = [
            r[0] for r in conn.execute("SELECT key FROM sessions WHERE hidden = 0 AND archived = 0 LIMIT 2")
        ]
        conn.execute("UPDATE sessions SET archived = 1 WHERE key = ?", (first,))
        conn.execute("UPDATE sessions SET hidden = 1 WHERE key = ?", (second,))

    assert get_status(client)["index"]["sessions"] == before - 2
    assert client.get("/api/sessions").json()["total"] == before - 2, "the same number as the list itself"


def test_only_profiles_with_a_session_in_the_list_are_counted(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    accounts = client.get("/api/accounts").json()["accounts"]
    active = [a["id"] for a in accounts if a["sessions"]]
    assert get_status(client)["index"]["profiles"] == len(active)

    emptied = next(a["id"] for a in accounts if a["kind"] == "config-dir")
    with api_over_fixtures.services.index() as conn:
        conn.execute("UPDATE sessions SET archived = 1 WHERE listed_in = '[]' AND profile_id = ?", (emptied,))
    assert get_status(client)["index"]["profiles"] == len(active) - 1

    with api_over_fixtures.services.index() as conn:
        conn.execute("UPDATE sessions SET archived = 1")
    index = get_status(client)["index"]
    assert (index["sessions"], index["profiles"]) == (0, 0)


def test_an_agent_newer_than_the_tested_versions_is_shown_and_not_warned_about(
    api_over_fixtures: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tether.adapters.claude.adapter.run_version_command", lambda command: "9.9.9 (Claude Code)")
    body = get_status(api_over_fixtures.client)
    claude = next(a for a in body["adapters"] if a["id"] == "claude")
    assert claude["version"] == "9.9.9 (Claude Code)"
    assert "version_status" not in claude
    assert body["warnings"] == []


def test_an_adapter_that_failed_to_load_is_reported(api_over_fixtures: Api) -> None:
    api_over_fixtures.services.registry.failures["cursor"] = "ImportError: nope"
    warnings = get_status(api_over_fixtures.client)["warnings"]
    assert any(w["code"] == "adapter_failed" and "cursor" in w["message"] for w in warnings)


def test_sessions_that_could_not_be_read_are_counted(api_over_fixtures: Api) -> None:
    conn = sqlite3.connect(api_over_fixtures.services.data.index_db)
    conn.execute(
        "UPDATE sessions SET fingerprint = ? || fingerprint WHERE key = (SELECT min(key) FROM sessions)", (UNREAD,)
    )
    conn.commit()
    conn.close()
    warnings = get_status(api_over_fixtures.client)["warnings"]
    assert any(w["code"] == "unreadable_sessions" and w["message"].startswith("1 ") for w in warnings)


def test_scan_failures_and_a_degraded_watcher_show_in_the_status(api_over_fixtures: Api) -> None:
    background = Background(api_over_fixtures.services, watch=False)
    background.state.failures = 2
    background.state.error = "OSError: disk"
    background.watcher = SimpleNamespace(degraded=True)  # type: ignore[assignment]
    cast(FastAPI, api_over_fixtures.client.app).state.background = background
    body = get_status(api_over_fixtures.client)
    assert body["index"]["scan"]["failures"] == 2
    assert body["index"]["watcher"] == "degraded"
    assert {"scan_crashed", "scan_failures", "watcher_degraded"} <= {w["code"] for w in body["warnings"]}


def test_read_only_mode_is_visible(api_over_fixtures: Api) -> None:
    api_over_fixtures.services.settings.read_only = True
    assert get_status(api_over_fixtures.client)["read_only"] is True


def test_the_index_says_when_it_last_changed(api_over_fixtures: Api) -> None:
    conn = sqlite3.connect(api_over_fixtures.services.data.index_db)
    try:
        newest = conn.execute("SELECT max(indexed_at) FROM sessions").fetchone()[0]
    finally:
        conn.close()
    last_change = get_status(api_over_fixtures.client)["index"]["last_change"]
    assert last_change is not None
    assert newest is not None
    assert datetime.fromisoformat(last_change) == datetime.fromisoformat(newest).replace(tzinfo=UTC)


def test_status_says_whether_changes_can_be_made(api_over_fixtures: Api) -> None:
    api = api_over_fixtures

    assert api.client.get("/api/system/status").json()["writes_enabled"] is True, "on by default since 0.2.0"

    api.services.settings.enable_writes = False
    assert api.client.get("/api/system/status").json()["writes_enabled"] is False

    api.services.settings.enable_writes = True

    api.services.settings.read_only = True
    assert api.client.get("/api/system/status").json()["writes_enabled"] is False


def test_the_first_scan_tells_the_screens_that_it_is_getting_on(
    api_over_fixtures: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    services = api_over_fixtures.services
    services.data.index_db.unlink()
    monkeypatch.setattr("tether.services.background.PROGRESS_S", 0.0)
    background = Background(services, watch=False)
    with services.bus.subscribe() as events:
        background.start()
        try:
            assert background.first_scan_done.wait(20)
        finally:
            background.stop()
        told = []
        while (event := events.get(0.05)) is not None:
            told.append((event.data["scan"], event.data["new"]))
    assert told == [*(("running", n) for n in range(1, 7)), ("done", 6)]
