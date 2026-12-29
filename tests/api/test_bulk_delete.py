"""Delete several sessions as one change (FR-SES-16, SDD 8.9): one preview, one snapshot, one undo, all or none."""

import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api
from tests.api.test_transfer import CLAUDE_SESSIONS, CODEX_SESSION, all_keys, key_of, scan, wait
from tests.api.test_transfer import both as both

pytestmark = pytest.mark.usefixtures("gate_open")


@pytest.fixture
def keys(both: Api) -> list[str]:
    """Two Claude sessions and one of Codex, which also keeps its sessions in an index file and a database."""
    root = both.home / ".codex"
    lines = [{"id": CODEX_SESSION, "thread_name": "Mine"}, {"id": "another", "thread_name": "Stays"}]
    (root / "session_index.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
    with closing(sqlite3.connect(root / "state_5.sqlite")) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS threads (id TEXT PRIMARY KEY, title TEXT)")
        conn.execute("INSERT OR REPLACE INTO threads (id, title) VALUES (?, ?)", (CODEX_SESSION, "Mine"))
        conn.commit()
    long_ago = time.time() - 3600
    for path in root.rglob("*"):
        os.utime(path, (long_ago, long_ago))
    scan(both)
    return [key_of(both, native) for native in (*CLAUDE_SESSIONS[:2], CODEX_SESSION)]


def plan_of(api: Api, keys: list[str]) -> Any:
    return api.client.post("/api/plans/delete", json={"sessions": keys})


def threads(api: Api) -> list[str]:
    with closing(sqlite3.connect(api.home / ".codex" / "state_5.sqlite")) as conn:
        return [str(row[0]) for row in conn.execute("SELECT id FROM threads ORDER BY id")]


def files(api: Api) -> dict[Path, tuple[bytes, int, int]]:
    """Every file's bytes, permissions and time, but the database's, whose bytes SQLite may arrange anew: its rows are
    compared instead."""
    found = (path for path in api.home.rglob("*") if path.is_file() and "state_5.sqlite" not in path.name)
    return {path: (path.read_bytes(), path.stat().st_mode, path.stat().st_mtime_ns) for path in found}


def test_several_sessions_go_as_one_change_and_one_undo_brings_all_back(both: Api, keys: list[str]) -> None:
    before, rows, everyone = files(both), threads(both), all_keys(both)

    plan = plan_of(both, keys)
    assert plan.status_code == 200, plan.text
    assert plan.json()["title"] == "Delete 3 sessions"
    assert len({item["path"] for item in plan.json()["preview"]}) == len(plan.json()["preview"])
    assert files(both) == before, "a preview writes nothing"

    assert wait(both, both.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    assert all_keys(both) == everyone - set(keys)
    assert (both.home / ".codex" / "session_index.jsonl").read_text().count("\n") == 1
    assert CODEX_SESSION not in threads(both)

    (operation,) = both.client.get("/api/operations").json()["operations"]
    assert wait(both, both.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert (files(both), threads(both), all_keys(both)) == (before, rows, everyone)


def transcript(api: Api, native: str) -> Path:
    return next(api.home.rglob(f"*{native}.jsonl"))


def test_a_session_in_use_is_left_out_and_named(both: Api, keys: list[str]) -> None:
    busy = transcript(both, CLAUDE_SESSIONS[0])
    os.utime(busy)
    title = both.client.get(f"/api/sessions/{keys[0]}").json()["title"]

    plan = plan_of(both, keys).json()

    assert plan["title"] == "Delete 2 sessions"
    assert f"Left out, because it is in use: “{title}”." in plan["cautions"]
    assert wait(both, both.client.post(f"/api/plans/{plan['id']}/apply"))["status"] == "done"
    assert busy.is_file()
    assert keys[0] in all_keys(both)
    assert not {keys[1], keys[2]} & all_keys(both)


def test_when_all_are_in_use_there_is_nothing_to_plan(both: Api, keys: list[str]) -> None:
    os.utime(transcript(both, CLAUDE_SESSIONS[0]))
    refused = plan_of(both, keys[:1])
    assert (refused.status_code, refused.json()["code"]) == (409, "LIVE_TARGET")


@pytest.mark.parametrize("sessions", [[], "abc", [1], [f"k{n}" for n in range(101)]])
def test_a_request_that_names_no_sessions_or_too_many_is_refused(both: Api, sessions: object) -> None:
    refused = both.client.post("/api/plans/delete", json={"sessions": sessions})
    assert (refused.status_code, refused.json()["code"]) == (422, "INVALID_REQUEST")


@pytest.mark.parametrize("point", ["after_start", "after_action:1", "after_action:3", "after_record", "before_commit"])
def test_a_write_that_fails_halfway_leaves_every_session_as_it_was(
    both: Api, keys: list[str], monkeypatch: pytest.MonkeyPatch, point: str
) -> None:
    before, rows = files(both), threads(both)
    plan = plan_of(both, keys).json()
    monkeypatch.setenv("TETHER_DEV", "1")
    monkeypatch.setenv("TETHER_FAULT", point)

    assert wait(both, both.client.post(f"/api/plans/{plan['id']}/apply"))["status"] == "failed"

    monkeypatch.delenv("TETHER_FAULT")
    assert (files(both), threads(both)) == (before, rows)
    scan(both)
    assert set(keys) <= all_keys(both)


def test_the_preview_says_how_much_the_copy_for_undo_takes(both: Api, keys: list[str]) -> None:
    plan = plan_of(both, keys).json()
    going = sum(transcript(both, native).stat().st_size for native in (*CLAUDE_SESSIONS[:2], CODEX_SESSION))
    assert plan["snapshot_bytes"] > going
