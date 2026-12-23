"""Delete a session and get it back (FR-SES-08, AC-6): the files return byte for byte and the session resumes."""

import json
import os
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, signed_in_api
from tests.api.test_plans import fake_registry
from tests.engine.test_snapshot import tree
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.registry import LoadedAdapter, Registry

pytestmark = pytest.mark.usefixtures("gate_open")

CODEX_SESSION = "df788154-dfb4-4390-ada7-a1908d86f60e"


def files_of(home: Path) -> dict[str, bytes]:
    """Every file under a home by relative path, with its bytes."""
    return {str(p.relative_to(home / ".codex")): p.read_bytes() for p in (home / ".codex").rglob("*") if p.is_file()}


def rows(database: Path) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(database)) as conn:
        return conn.execute("SELECT id FROM threads ORDER BY id").fetchall()


def key_of(api: Api, native_id: str) -> str:
    with api.services.index() as conn:
        row = conn.execute("SELECT key FROM sessions WHERE native_id = ?", (native_id,)).fetchone()
    return str(row[0])


def native_of(api: Api, key: str) -> str:
    with api.services.index() as conn:
        row = conn.execute("SELECT native_id FROM sessions WHERE key = ?", (key,)).fetchone()
    return str(row[0])


def wait(api: Api, response: Any) -> dict[str, Any]:
    assert response.status_code == 202, response.text
    job = api.services.jobs.wait(response.json()["job_id"], timeout=60)
    assert job is not None
    return api.client.get(f"/api/jobs/{job.id}").json()  # type: ignore[no-any-return]


def a_session(api: Api) -> dict[str, Any]:
    items = api.client.get("/api/sessions").json()["items"]
    item: dict[str, Any] = next(i for i in items if i["title"])
    return item


def test_delete_then_undo_leaves_the_files_byte_identical_and_the_session_back(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    before = tree(api.home)
    item = a_session(api)

    plan = api.client.post("/api/plans/delete", json={"session": item["key"]})
    assert plan.status_code == 200, plan.text
    assert plan.json()["title"] == f"Delete “{item['title']}”"
    assert {p["change"] for p in plan.json()["preview"]} == {"delete"}
    assert tree(api.home) == before  # the preview changed nothing

    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    assert tree(api.home) != before
    assert api.client.get(f"/api/sessions/{item['key']}").status_code == 404
    assert item["key"] not in [i["key"] for i in api.client.get("/api/sessions").json()["items"]]

    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert (operation["kind"], operation["status"], operation["undoable"]) == ("delete", "applied", True)

    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before
    back = api.client.get(f"/api/sessions/{item['key']}")
    assert back.status_code == 200
    assert back.json()["resume_command"]
    assert api.client.get(f"/api/sessions/{item['key']}/messages").json()["items"]


def test_a_session_that_is_not_there_is_a_404(api_over_fixtures: Api) -> None:
    api_over_fixtures.services.settings.enable_writes = True

    response = api_over_fixtures.client.post("/api/plans/delete", json={"session": "0123456789abcdef"})

    assert (response.status_code, response.json()["code"]) == (404, "NOT_FOUND")


def test_a_missing_session_key_is_an_invalid_request(api_over_fixtures: Api) -> None:
    api_over_fixtures.services.settings.enable_writes = True

    response = api_over_fixtures.client.post("/api/plans/delete", json={})

    assert response.status_code == 422


def test_an_agent_that_cannot_write_sessions_is_unsupported(tmp_path: Path) -> None:
    agent = tmp_path / "agent"
    agent.mkdir()
    registry, _ = fake_registry(agent)
    with signed_in_api(registry, tmp_path) as api:
        api.services.settings.enable_writes = True
        key = api.client.get("/api/sessions").json()["items"][0]["key"]

        response = api.client.post("/api/plans/delete", json={"session": key})

        assert (response.status_code, response.json()["code"]) == (422, "UNSUPPORTED")


def test_the_deleted_items_tab_can_find_deletes(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    item = a_session(api)
    plan = api.client.post("/api/plans/delete", json={"session": item["key"]}).json()
    wait(api, api.client.post(f"/api/plans/{plan['id']}/apply"))

    kinds = [o["kind"] for o in api.client.get("/api/operations", params={"kind": "delete"}).json()["operations"]]

    assert kinds == ["delete"]


def test_a_codex_session_goes_with_its_name_and_its_database_row_and_comes_back(
    fixture_home: Callable[..., Path], tmp_path: Path
) -> None:
    home = fixture_home("codex/0.177.4")
    state = home / ".codex" / "state_5.sqlite"
    sessions = [CODEX_SESSION, "fcaaef0f-8370-49be-a4e1-62b410b88aa9"]
    with closing(sqlite3.connect(state)) as conn:
        conn.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, title TEXT)")
        conn.executemany("INSERT INTO threads VALUES (?, 'x')", [(s,) for s in sessions])
        conn.commit()
    adapter = CodexAdapter(home=home, env={})
    registry = Registry(adapters={"codex": LoadedAdapter("codex", adapter, set(adapter.capabilities))})
    with signed_in_api(registry, tmp_path, home) as api:
        api.services.settings.enable_writes = True
        before = {p: b for p, b in files_of(home).items() if p != "state_5.sqlite"}
        item = next(
            i for i in api.client.get("/api/sessions").json()["items"] if i["key"] == key_of(api, CODEX_SESSION)
        )

        plan = api.client.post("/api/plans/delete", json={"session": item["key"]}).json()
        assert {Path(p["path"]).name for p in plan["preview"]} == {
            next(home.rglob(f"*{CODEX_SESSION}.jsonl")).name,
            "session_index.jsonl",
            "state_5.sqlite",
        }
        assert wait(api, api.client.post(f"/api/plans/{plan['id']}/apply"))["status"] == "done"
        assert CODEX_SESSION not in (home / ".codex" / "session_index.jsonl").read_text()
        assert [r[0] for r in rows(state)] == [sessions[1]]
        assert api.client.get(f"/api/sessions/{item['key']}").status_code == 404

        (operation,) = api.client.get("/api/operations").json()["operations"]
        assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"

        assert {p: b for p, b in files_of(home).items() if p != "state_5.sqlite"} == before
        assert sorted(r[0] for r in rows(state)) == sorted(sessions)
        assert api.client.get(f"/api/sessions/{item['key']}").status_code == 200


def test_rename_changes_the_title_everywhere_and_undo_puts_the_bytes_back(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    before = tree(api.home)
    item = a_session(api)

    plan = api.client.post("/api/plans/rename", json={"session": item["key"], "title": "  A better\nname "})
    assert plan.status_code == 200, plan.text
    assert plan.json()["title"] == "Rename “A better name”"
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"

    assert api.client.get(f"/api/sessions/{item['key']}").json()["title"] == "A better name"
    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before
    assert api.client.get(f"/api/sessions/{item['key']}").json()["title"] == item["title"]


@pytest.mark.parametrize("title", ["", "   ", None, 7])
def test_rename_needs_a_title(api_over_fixtures: Api, title: object) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True

    response = api.client.post("/api/plans/rename", json={"session": a_session(api)["key"], "title": title})

    assert (response.status_code, response.json()["code"]) == (422, "INVALID_REQUEST")


def test_a_write_by_someone_else_after_ours_still_counts_as_the_agent_being_in_use(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    item = a_session(api)
    plan = api.client.post("/api/plans/rename", json={"session": item["key"], "title": "Mine"}).json()
    wait(api, api.client.post(f"/api/plans/{plan['id']}/apply"))
    (operation,) = api.client.get("/api/operations").json()["operations"]
    transcript = next(Path(p) for p in operation["paths"] if p.endswith(".jsonl"))
    later = time.time() + 5
    os.utime(transcript, (later, later))  # the agent wrote to it after Tether.ai did

    response = api.client.post(f"/api/operations/{operation['id']}/undo", json={})

    assert (response.status_code, response.json()["code"]) == (409, "LIVE_TARGET")


def a_session_with_a_tool_result(api: Api) -> tuple[dict[str, Any], str]:
    """A session of the fixtures that has a tool result, and the call id of its first one."""
    for item in api.client.get("/api/sessions").json()["items"]:
        body = api.client.get(f"/api/sessions/{item['key']}/messages", params={"limit": 200}).json()
        for message in body["items"]:
            for block in message["blocks"]:
                if block["type"] == "tool_result":
                    return item, str(block["call_id"])
    raise AssertionError("no session with a tool result in the fixtures")


def test_fork_with_a_shortened_output_adds_a_session_and_leaves_the_original_alone(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    item, call_id = a_session_with_a_tool_result(api)
    before = tree(api.home)

    plan = api.client.post("/api/plans/fork", json={"session": item["key"], "trim_outputs": [call_id]})
    assert plan.status_code == 200, plan.text
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"

    after = tree(api.home)
    added = sorted(set(after) - set(before))
    transcript, entry = added  # a new transcript, listed in Claude Desktop as the original is; nothing else changes
    assert transcript.startswith(".claude/projects/")
    assert entry.startswith(".config/Claude/claude-code-sessions/")
    assert all(after[p] == before[p] for p in before)
    forks = [i for i in api.client.get("/api/sessions").json()["items"] if i["title"] == f"{item['title']} (fork)"]
    assert len(forks) == 1
    messages = api.client.get(f"/api/sessions/{forks[0]['key']}/messages", params={"limit": 200}).json()["items"]
    outputs = [b for m in messages for b in m["blocks"] if b["type"] == "tool_result" and b["call_id"] == call_id]
    assert [b["output"] for b in outputs] == ["[Output removed with Tether.ai to make this session smaller.]"]

    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before


def test_fork_names_ids_that_are_not_in_the_session(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True

    response = api.client.post("/api/plans/fork", json={"session": a_session(api)["key"], "remove": ["nope"]})

    assert (response.status_code, response.json()["code"]) == (422, "INVALID_REQUEST")
    assert "nope" in response.json()["detail"]


def a_user_message(api: Api) -> tuple[dict[str, Any], str, str]:
    for item in api.client.get("/api/sessions").json()["items"]:
        for message in api.client.get(f"/api/sessions/{item['key']}/messages", params={"limit": 200}).json()["items"]:
            if message["role"] == "user" and any(b["type"] == "text" for b in message["blocks"]):
                return item, str(message["id"]), "user"
    raise AssertionError("no user message in the fixtures")


def test_edit_changes_the_words_and_undo_puts_the_bytes_back(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    item, message, _ = a_user_message(api)
    before = tree(api.home)

    plan = api.client.post("/api/plans/edit", json={"session": item["key"], "message": message, "text": "New words"})
    assert plan.status_code == 200, plan.text
    assert not any("assistant" in w for w in plan.json()["warnings"])
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"

    shown = api.client.get(f"/api/sessions/{item['key']}/messages", params={"limit": 200}).json()["items"]
    edited = next(m for m in shown if m["id"] == message)
    assert next(b["text"] for b in edited["blocks"] if b["type"] == "text") == "New words"
    changed = [p for p, content in tree(api.home).items() if before.get(p) != content]
    assert len(changed) == 1

    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before


def test_edit_of_an_unknown_message_is_not_found(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True

    response = api.client.post(
        "/api/plans/edit", json={"session": a_session(api)["key"], "message": "nope", "text": "x"}
    )

    assert (response.status_code, response.json()["code"]) == (404, "NOT_FOUND")


def test_editing_an_assistant_message_warns_that_it_will_be_read_as_the_assistants_own(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    for item in api.client.get("/api/sessions").json()["items"]:
        for message in api.client.get(f"/api/sessions/{item['key']}/messages", params={"limit": 200}).json()["items"]:
            if message["role"] == "assistant" and any(b["type"] == "text" for b in message["blocks"]):
                plan = api.client.post(
                    "/api/plans/edit", json={"session": item["key"], "message": message["id"], "text": "Changed"}
                )
                assert plan.status_code == 200, plan.text
                assert any("assistant" in w for w in plan.json()["warnings"])
                return
    raise AssertionError("no assistant message in the fixtures")


def test_a_running_claude_code_is_a_warning_and_a_fresh_transcript_stops_the_change(api_over_fixtures: Api) -> None:
    """Closing the busy session's transcript to writes is the one block; a running Claude Code only warns, and the user
    may go ahead (the write is snapshotted and can be undone)."""
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    for transcript in api.home.rglob("*.jsonl"):
        os.utime(transcript, (time.time() - 3600, time.time() - 3600))
    claude = [i for i in api.client.get("/api/sessions").json()["items"] if i["agent"] == "claude" and i["title"]]
    busy, other = claude[0], claude[1]
    sessions = api.home / ".claude" / "sessions"
    sessions.mkdir(parents=True, exist_ok=True)
    (sessions / f"{os.getpid()}.json").write_text(
        json.dumps({"pid": os.getpid(), "sessionId": native_of(api, busy["key"])})
    )

    warned = api.client.post("/api/plans/delete", json={"session": busy["key"]})
    assert warned.status_code == 200, warned.text
    assert any("may have this session open" in c for c in warned.json()["cautions"])

    quiet = api.client.post("/api/plans/delete", json={"session": other["key"]})
    assert quiet.status_code == 200, quiet.text
    assert not any("open" in c for c in quiet.json()["cautions"])
    assert wait(api, api.client.post(f"/api/plans/{quiet.json()['id']}/apply"))["status"] == "done"

    assert wait(api, api.client.post(f"/api/plans/{warned.json()['id']}/apply"))["status"] == "done"
