"""What Cursor's files keep secret reaches no output, no index and no log (task 23.2.4). Both fixtures plant a value
where the real apps keep a token, an extension's secret, MCP OAuth state and the keys of a chat's blobs."""

import logging
import sqlite3
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, signed_in_api
from tether.adapters.base import AgentAdapter
from tether.adapters.cursor import database
from tether.adapters.cursor.adapter import Adapter as CursorAdapter
from tether.adapters.cursor_cli.adapter import Adapter as CursorCliAdapter
from tether.adapters.registry import LoadedAdapter, Registry

PLANTED = "planted-planted"


@pytest.fixture
def home(fixture_home: Callable[..., Path]) -> Path:
    return fixture_home("cursor/3.35.11", "cursor-cli/2.0.21")


@pytest.fixture
def api(home: Path, tmp_path: Path) -> Iterator[Api]:
    adapters: list[AgentAdapter] = [CursorAdapter(home=home, env={}), CursorCliAdapter(home=home, env={})]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as running:
        yield running


def get(api: Api, path: str, **params: str) -> Any:
    response = api.client.get(path, params=params)
    assert response.status_code == 200, f"{path}: {response.text}"
    return response


def test_no_planted_value_is_answered_stored_or_logged(
    api: Api, home: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG)
    sessions = get(api, "/api/sessions", archived="true", limit="100").json()["items"]
    assert {s["agent"] for s in sessions} == {"cursor", "cursor-cli"}
    answers = [get(api, path).text for path in ("/api/sessions", "/api/accounts", "/api/skills", "/api/mcp")]
    for session in sessions:
        key = session["key"]
        answers.append(get(api, f"/api/sessions/{key}").text)
        answers.append(get(api, f"/api/sessions/{key}/messages").text)
        answers.append(get(api, f"/api/sessions/{key}/export", format="md").text)
        answers.append(get(api, f"/api/sessions/{key}/export", format="uir").text)

    assert not [a for a in answers if PLANTED in a]
    # everything Tether.ai wrote: the test's folder without the agents' own
    written = [p for p in tmp_path.rglob("*") if p.is_file() and not p.is_relative_to(home)]
    assert any(p.stat().st_size for p in written), "the index is among them"
    assert not [p for p in written if PLANTED.encode() in p.read_bytes()]
    printed = capsys.readouterr()
    assert PLANTED not in caplog.text + printed.out + printed.err


def rows(db: sqlite3.Connection, query: str) -> list[Any]:
    return db.execute(query).fetchall()


def test_the_table_of_logins_can_not_be_read(home: Path) -> None:
    path = database.file_of(home / ".config" / "Cursor")

    for query in ("SELECT value FROM ItemTable", "SELECT * FROM ItemTable WHERE key LIKE 'secret://%'"):
        with pytest.raises(sqlite3.DatabaseError, match="prohibited"):
            database.read(path, partial(rows, query=query))

    assert sorted(database.account_values(path)) == sorted(database.ACCOUNT_KEYS)


def test_a_chats_record_comes_without_its_keys(home: Path) -> None:
    path = database.file_of(home / ".config" / "Cursor")

    records = database.read(path, lambda db: [database.composer(db, r["composerId"]) for r, _ in database.headers(db)])

    assert all(records)
    assert not [r for r in records if set(database.FORBIDDEN) & set(r)]
    assert PLANTED not in str(records)
