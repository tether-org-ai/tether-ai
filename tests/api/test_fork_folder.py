"""Fork a session into another project folder: what a person needs after moving or cloning a project (FR-SES-13)."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from tests.adapters.codex.test_thread_row import COLUMNS
from tests.api.conftest import Api
from tests.api.test_transfer import CLAUDE_SESSIONS, CODEX_SESSION, all_keys, both, folder, key_of, new_sessions, wait
from tests.engine.test_snapshot import tree
from tether.index.repo import Repo

__all__ = ["both"]
pytestmark = pytest.mark.usefixtures("gate_open")


def apply_fork(api: Api, native: str, cwd: str) -> tuple[Path, list[str]]:
    """The new session's transcript and the notes of the preview."""
    before = all_keys(api)
    plan = api.client.post("/api/plans/fork", json={"session": key_of(api, native), "cwd": cwd, "title": "Moved"})
    assert plan.status_code == 200, plan.text
    done = wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))
    assert done["status"] == "done", done
    (new,) = new_sessions(api, before)
    with api.services.index() as conn:
        meta = Repo(conn).get_session(new)
    assert meta is not None
    assert (str(meta.cwd), meta.title) == (cwd, "Moved")
    return next(s.path for s in meta.sources if s.role == "transcript"), plan.json()["warnings"]


def digest(api: Api, native: str) -> str:
    return hashlib.sha256(next(api.home.rglob(f"*{native}.jsonl")).read_bytes()).hexdigest()


def test_a_claude_fork_is_kept_and_listed_under_the_new_folder_in_code_and_desktop(both: Api) -> None:
    api = both
    native = next(n for n in CLAUDE_SESSIONS if any(n in p.read_text() for p in api.home.rglob("local_*.json")))
    old = api.client.get(f"/api/sessions/{key_of(api, native)}").json()["cwd"]
    original, pointers = digest(api, native), set(api.home.rglob("local_*.json"))
    state = tree(api.home)
    there = folder(api, "new-place")

    transcript, notes = apply_fork(api, native, there)

    assert transcript.parent.name.endswith("-new-place"), "Claude Code finds a session by its folder's name"
    records = [json.loads(line) for line in transcript.read_text().splitlines()]
    assert {r["cwd"] for r in records if "cwd" in r} == {there}
    assert any(old in n and there in n and "conversation" in n for n in notes)
    (pointer,) = set(api.home.rglob("local_*.json")) - pointers
    listed = json.loads(pointer.read_text())
    assert (listed["cwd"], listed["originCwd"], listed["cliSessionId"]) == (there, there, transcript.stem)
    assert digest(api, native) == original

    operation = api.client.get("/api/operations").json()["operations"][0]["id"]
    assert wait(api, api.client.post(f"/api/operations/{operation}/undo", json={}))["status"] == "done"
    after = tree(api.home)
    assert {k: v for k, v in after.items() if v[0] != "folder"} == {k: v for k, v in state.items() if v[0] != "folder"}


def test_a_codex_fork_has_the_new_folder_in_its_rollout_and_its_row(both: Api) -> None:
    api = both
    database = api.home / ".codex" / "state_5.sqlite"
    with closing(sqlite3.connect(database)) as conn:
        conn.execute("DROP TABLE IF EXISTS threads")
        conn.execute(f"CREATE TABLE threads ({COLUMNS})")
        conn.commit()
    original = digest(api, CODEX_SESSION)
    old = api.client.get(f"/api/sessions/{key_of(api, CODEX_SESSION)}").json()["cwd"]
    there = folder(api, "new-place")

    rollout, _notes = apply_fork(api, CODEX_SESSION, there)

    records = [json.loads(line) for line in rollout.read_text().splitlines()]
    folders = {r["payload"]["cwd"] for r in records if "cwd" in r.get("payload", {})}
    assert folders == {there}
    assert f'"{old}"' not in rollout.read_text()
    with closing(sqlite3.connect(database)) as conn:
        assert conn.execute("SELECT cwd FROM threads").fetchall() == [(there,)]
    assert digest(api, CODEX_SESSION) == original


def test_a_folder_that_does_not_exist_is_refused_and_the_same_folder_is_a_plain_fork(both: Api) -> None:
    api = both
    key = key_of(api, CLAUDE_SESSIONS[0])
    own = api.client.get(f"/api/sessions/{key}").json()["cwd"]

    refused = api.client.post("/api/plans/fork", json={"session": key, "cwd": str(api.home / "not-there")})
    assert (refused.status_code, refused.json()["code"]) == (422, "FOLDER_NOT_FOUND")

    same = api.client.post("/api/plans/fork", json={"session": key, "cwd": own})
    assert same.status_code == 200, same.text
    assert not any("working folder changes" in w for w in same.json()["warnings"])
