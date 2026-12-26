"""A session sent to Codex gets the row Codex lists it from (`threads` in `state_5.sqlite`)."""

import json
import shutil
import sqlite3
import subprocess
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from tests.adapters.codex.test_importer import claude_session
from tether.adapters.codex import importer
from tether.adapters.codex.adapter import _thread_row_actions
from tether.domain.uir import UIRSession
from tether.engine.executor import _run_sql

COLUMNS = """
  id TEXT PRIMARY KEY, rollout_path TEXT NOT NULL, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL,
  source TEXT NOT NULL, model_provider TEXT NOT NULL, cwd TEXT NOT NULL, title TEXT NOT NULL,
  sandbox_policy TEXT NOT NULL, approval_mode TEXT NOT NULL, tokens_used INTEGER NOT NULL DEFAULT 0,
  has_user_event INTEGER NOT NULL DEFAULT 0, archived INTEGER NOT NULL DEFAULT 0, cli_version TEXT NOT NULL DEFAULT '',
  first_user_message TEXT NOT NULL DEFAULT '', memory_mode TEXT NOT NULL DEFAULT 'enabled', model TEXT,
  created_at_ms INTEGER, updated_at_ms INTEGER, thread_source TEXT, preview TEXT NOT NULL DEFAULT '',
  recency_at INTEGER NOT NULL DEFAULT 0, recency_at_ms INTEGER NOT NULL DEFAULT 0,
  history_mode TEXT NOT NULL DEFAULT 'legacy', name TEXT, is_pinned INTEGER NOT NULL DEFAULT 0, originator TEXT
"""


def database(tmp_path: Path, columns: str = COLUMNS) -> Path:
    path = tmp_path / "state_5.sqlite"
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(f"CREATE TABLE threads ({columns})")
        conn.commit()
    return path


def row_of(path: Path, cwd: str = "/w") -> dict[str, Any]:
    built = importer.rebuild(claude_session(1), "01a29000-0000-7000-8000-000000000001", cwd=cwd, version="0.179.0")
    return importer.thread_row(built.content, tmp_rollout(path))


def without_a_prompt() -> UIRSession:
    """A session in which nobody typed anything: the assistant spoke first, as after a cut or a scheduled run."""
    session = claude_session(1)
    return session.model_copy(update={"messages": [m for m in session.messages if m.role != "user"]})


def tmp_rollout(path: Path) -> Path:
    return path.parent / "sessions" / "rollout-x.jsonl"


def run(actions: list[Any]) -> None:
    for action in actions:
        _run_sql(action.path, action.sql, 5.0)


def test_the_row_is_what_codex_stores_for_a_rollout_it_finds(tmp_path: Path) -> None:
    row = row_of(database(tmp_path))
    assert row["id"] == "01a29000-0000-7000-8000-000000000001"
    assert row["title"] == row["first_user_message"] == row["preview"] == "question 0"
    assert (row["source"], row["originator"], row["cwd"], row["history_mode"]) == ("cli", "codex-tui", "/w", "legacy")
    assert json.loads(str(row["sandbox_policy"]))["network"] == "restricted", "the narrowest sandbox, as Codex sets"


def test_a_session_with_no_typed_message_is_previewed_by_its_title() -> None:
    built = importer.rebuild(without_a_prompt(), "01a29000-0000-7000-8000-000000000001", cwd="/w", version="0.180.0")

    row = importer.thread_row(built.content, Path("/x/rollout-n.jsonl"), "Nightly check")

    assert (row["preview"], row["first_user_message"]) == ("Nightly check", "")
    assert b'"user_message"' not in built.content, "no message is made up for the person"
    assert importer.thread_row(built.content, Path("/x/rollout-n.jsonl"))["preview"] == ""


def test_a_session_is_added_once_and_a_row_codex_made_is_kept(tmp_path: Path) -> None:
    db = database(tmp_path)
    row = row_of(db)
    (action,) = _thread_row_actions(db, str(row["id"]), row, update=False)
    run([action])
    run([action])  # twice: the second finds the row
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("UPDATE threads SET name = 'mine', is_pinned = 1")
        conn.commit()
        assert conn.execute("SELECT count(*) FROM threads").fetchone() == (1,)
    run([action])
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT name, is_pinned FROM threads").fetchone() == ("mine", 1)


def test_an_update_rewrites_what_the_conversation_decides_and_keeps_the_rest(tmp_path: Path) -> None:
    db = database(tmp_path)
    first = row_of(db, "/first")
    run(_thread_row_actions(db, str(first["id"]), first, update=False))
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("UPDATE threads SET name = 'mine', is_pinned = 1")
        conn.commit()
    second = row_of(db, "/second")
    run(_thread_row_actions(db, str(second["id"]), second, update=True))
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT cwd, name, is_pinned FROM threads").fetchone() == ("/second", "mine", 1)


def test_no_database_or_a_table_it_cannot_fill_means_no_row(tmp_path: Path) -> None:
    row = row_of(tmp_path / "state_5.sqlite")
    assert _thread_row_actions(tmp_path / "missing.sqlite", str(row["id"]), row, update=False) == []
    odd = database(tmp_path, COLUMNS + ", brand_new TEXT NOT NULL")
    assert _thread_row_actions(odd, str(row["id"]), row, update=False) == []
    empty = tmp_path / "other.sqlite"
    with closing(sqlite3.connect(empty)) as conn:
        conn.execute("CREATE TABLE unrelated (a)")
    assert _thread_row_actions(empty, str(row["id"]), row, update=False) == []


def _server(home: Path) -> tuple[subprocess.Popen[str], Any]:
    process = subprocess.Popen(  # noqa: S603 - the Codex found on PATH, with a throwaway home
        [shutil.which("codex") or "codex", "app-server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={"PATH": "/usr/bin:/bin", "HOME": str(home), "CODEX_HOME": str(home)},
        text=True,
    )
    assert process.stdin is not None
    assert process.stdout is not None
    count = [0]

    def ask(method: str, params: dict[str, Any]) -> dict[str, Any]:
        count[0] += 1
        process.stdin.write(json.dumps({"id": count[0], "method": method, "params": params}) + "\n")  # type: ignore[union-attr]
        process.stdin.flush()  # type: ignore[union-attr]
        deadline = time.time() + 60
        while time.time() < deadline:
            reply = json.loads(process.stdout.readline())  # type: ignore[union-attr]
            if reply.get("id") == count[0]:
                assert "error" not in reply, reply
                return reply["result"]  # type: ignore[no-any-return]
        raise AssertionError("Codex did not answer")

    ask(
        "initialize", {"clientInfo": {"name": "tether-test", "version": "0"}, "capabilities": {"experimentalApi": True}}
    )
    process.stdin.write(json.dumps({"method": "initialized"}) + "\n")
    process.stdin.flush()
    return process, ask


@pytest.mark.skipif(shutil.which("codex") is None, reason="needs a Codex on PATH; run on a machine that has one")
def test_a_real_codex_lists_a_sent_session_from_its_database_only_with_the_row(tmp_path: Path) -> None:
    """The desktop app and the terminal ask for the list with `useStateDbOnly`: they do not read the rollout folder, so
    a session written after Codex first indexed its folder is only listed once it has a row."""
    home = tmp_path / "codex"
    home.mkdir()
    process, ask = _server(home)
    try:
        ask("thread/list", {"limit": 5})  # the first start: Codex builds its database and indexes the folder
        for _ in range(60):
            with closing(sqlite3.connect(home / "state_5.sqlite")) as conn:
                done = conn.execute("SELECT status FROM backfill_state").fetchone()
            if done and done[0] == "complete":
                break
            time.sleep(0.5)
        assert done == ("complete",)
        lone, with_row, titled, untitled = (f"01a29000-0000-7000-8000-0000000000a{n}" for n in range(1, 5))
        for native in (lone, with_row, titled, untitled):
            path = importer.rollout_path(home, native, datetime.now(UTC))
            session = claude_session(1) if native in (lone, with_row) else without_a_prompt()
            built = importer.rebuild(session, native, cwd="/w", version="0.179.0")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(built.content)
            if native != lone:
                row = importer.thread_row(built.content, path, "Nightly check" if native == titled else None)
                run(_thread_row_actions(home / "state_5.sqlite", native, row, update=False))

        listed = {t["id"] for t in ask("thread/list", {"limit": 50, "useStateDbOnly": True})["data"]}
        assert with_row in listed
        assert lone not in listed, "the control: without its row the session is not in the list the clients ask for"
        assert titled in listed, "nobody typed in it, and its title is the preview"
        assert untitled not in listed, "the control: a row with an empty preview is left out"
    finally:
        process.terminate()
        process.wait(timeout=10)
        process.stdin.close()  # type: ignore[union-attr]
        process.stdout.close()  # type: ignore[union-attr]


def test_an_update_moves_the_row_to_the_top_of_what_codex_lists_by_recency(tmp_path: Path) -> None:
    db = database(tmp_path)
    first = row_of(db)
    run(_thread_row_actions(db, str(first["id"]), first, update=False))
    time.sleep(0.01)
    second = row_of(db)
    assert second["recency_at_ms"] > first["recency_at_ms"]
    run(_thread_row_actions(db, str(second["id"]), second, update=True))
    with closing(sqlite3.connect(db)) as conn:
        got = conn.execute("SELECT updated_at_ms, recency_at, recency_at_ms FROM threads").fetchone()
    assert got == (second["updated_at_ms"], second["recency_at"], second["recency_at_ms"])


def test_the_row_of_a_paginated_rollout_has_its_prompt_and_its_history_mode() -> None:
    """Codex 0.179 writes the prompt as a completed item; without a preview in the row, Codex does not list it."""
    said = {"type": "UserMessage", "id": "i", "content": [{"type": "text", "text": "hello there"}]}
    lines: list[dict[str, Any]] = [
        {"type": "session_meta", "payload": {"id": "n", "cwd": "/w", "source": "exec", "history_mode": "paginated"}},
        {"type": "event_msg", "payload": {"type": "item_completed", "item": {"type": "AgentMessage", "content": []}}},
        {"type": "event_msg", "payload": {"type": "item_completed", "item": said}},
    ]

    row = importer.thread_row("".join(json.dumps(line) + "\n" for line in lines).encode(), Path("/x/rollout-n.jsonl"))

    assert (row["title"], row["preview"], row["history_mode"]) == ("hello there", "hello there", "paginated")
