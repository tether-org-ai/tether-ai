"""What OpenCode's sessions look like in the list, from the scrubbed database of a real 2.5.1."""

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tether.adapters.opencode.adapter import Adapter
from tether.adapters.opencode.messages import MessageRow, message_rows
from tether.domain.identity import Profile
from tether.domain.session import SessionMeta

FIXTURE = "opencode/2.5.1"
PARENT, CHILD = "ses_r3i4qak9d81oapt7p3fjax2ofz", "ses_al5nsi4yxbk9ccyubj5fo2x0d8"
SWITCHED = "ses_qjxb2j3x1o0yvsxwi9ue6iis8m"
ARCHIVED = "ses_7gkkmv9uo6fudqu2k1xmiyo1ci"
IN_SUBFOLDER = "ses_sx23x8znlplh4bwuglfphmkpyl"


@pytest.fixture
def adapter(fixture_home: Callable[..., Path]) -> Adapter:
    return Adapter(home=fixture_home(FIXTURE), env={})


@pytest.fixture
def profile(adapter: Adapter) -> Profile:
    return adapter.detect()[0]


@pytest.fixture
def path(profile: Profile) -> Path:
    return profile.root / "opencode.db"


def listed(adapter: Adapter, profile: Profile) -> dict[str, SessionMeta]:
    return {m.ref.native_id: m for m in adapter.list_sessions(profile)}


def change(path: Path, statement: str, *values: object) -> None:
    with closing(sqlite3.connect(path)) as db:
        assert db.execute(statement, values).rowcount
        db.commit()


def test_a_session_is_listed_with_what_opencode_shows(adapter: Adapter, profile: Profile, path: Path) -> None:
    meta = listed(adapter, profile)[SWITCHED]

    assert meta.key == meta.ref.key
    assert (meta.title, meta.cwd) == ("N eiuqt dtdqt", Path("/home/user/dir1"))
    assert meta.created_at == datetime.fromtimestamp(1798569280.286, tz=UTC)
    assert meta.updated_at == datetime.fromtimestamp(1798569402.504, tz=UTC)
    assert meta.models == ["lurd", "etsa8"], "in the order they were used"
    assert meta.message_count == 5, "two prompts and three replies; that the model was switched is not a message"
    assert not meta.archived
    assert meta.in_database
    assert [(s.path, s.db_row) for s in meta.sources] == [(path, SWITCHED)]


def test_an_archived_session_says_so(adapter: Adapter, profile: Profile) -> None:
    assert [i for i, m in listed(adapter, profile).items() if m.archived] == [ARCHIVED]


def test_a_session_started_in_a_subfolder_keeps_that_folder(adapter: Adapter, profile: Profile) -> None:
    assert listed(adapter, profile)[IN_SUBFOLDER].cwd == Path("/home/user/dir1/dir6")


def test_a_sub_agent_belongs_to_the_session_that_started_it(adapter: Adapter, profile: Profile, path: Path) -> None:
    before = listed(adapter, profile)
    assert CHILD not in before
    assert len(before) == 14

    change(path, "UPDATE session_v2 SET time_updated = time_updated + 5 WHERE id = ?", CHILD)
    after = listed(adapter, profile)

    assert [i for i in before if before[i].fingerprint != after[i].fingerprint] == [PARENT]
    change(path, "DELETE FROM session_v2 WHERE id = ?", PARENT)
    assert CHILD in listed(adapter, profile), "nothing else shows it once its parent is gone"


def test_a_session_nobody_named_is_called_by_its_first_prompt(adapter: Adapter, profile: Profile, path: Path) -> None:
    change(path, "UPDATE session_v2 SET title = NULL WHERE id = ?", SWITCHED)

    assert listed(adapter, profile)[SWITCHED].title == "Ma siiea"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE session_v2 SET title = 'Another' WHERE id = ?",
        "UPDATE session_v2 SET time_archived = 5 WHERE id = ?",
        "UPDATE session_v2 SET directory = '/elsewhere' WHERE id = ?",
        "UPDATE session_message SET time_updated = time_updated + 1 WHERE seq = 4 AND session_id = ?",
        "INSERT INTO session_message SELECT 'msg_new', session_id, type, 999, time_created, time_updated, data"
        " FROM session_message WHERE seq = 4 AND session_id = ?",
        "DELETE FROM session_message WHERE seq = 4 AND session_id = ?",
    ],
)
def test_a_change_to_one_session_changes_only_its_fingerprint(
    adapter: Adapter, profile: Profile, path: Path, statement: str
) -> None:
    before = listed(adapter, profile)

    change(path, statement, SWITCHED)

    after = listed(adapter, profile)
    assert [i for i in before if before[i].fingerprint != after[i].fingerprint] == [SWITCHED]


def test_a_session_without_a_message_is_not_listed(adapter: Adapter, profile: Profile, path: Path) -> None:
    change(path, "DELETE FROM session_message WHERE session_id = ?", SWITCHED)

    assert SWITCHED not in listed(adapter, profile)


def test_a_message_that_is_not_json_hides_nothing_else(adapter: Adapter, profile: Profile, path: Path) -> None:
    change(path, "UPDATE session_message SET data = '{oh' WHERE seq = 4 AND session_id = ?", SWITCHED)

    after = listed(adapter, profile)

    assert len(after) == 14
    assert after[SWITCHED].message_count == 4
    session = adapter.read_session(after[SWITCHED].ref)
    assert {"id", "type", "data"} <= session.passthrough[0].data.keys()
    assert session.passthrough[0].data["data"] == "{oh"


def test_a_session_is_read_again_only_when_it_changed(
    adapter: Adapter, profile: Profile, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    read: list[str] = []

    def counted(db: sqlite3.Connection, native: str) -> list[MessageRow]:
        read.append(native)
        return message_rows(db, native)

    monkeypatch.setattr("tether.adapters.opencode.sessions.message_rows", counted)
    first = listed(adapter, profile)
    assert len(read) == 15
    read.clear()

    change(path, "UPDATE session_v2 SET time_updated = time_updated + 1 WHERE id = ?", SWITCHED)

    assert listed(adapter, profile)[PARENT] == first[PARENT]
    assert read == [SWITCHED]


def test_a_folder_without_a_database_has_no_sessions(tmp_path: Path) -> None:
    (tmp_path / ".local" / "share" / "opencode").mkdir(parents=True)
    adapter = Adapter(home=tmp_path, env={})

    assert list(adapter.list_sessions(adapter.detect()[0])) == []


def test_a_database_from_before_the_part_table_is_read(adapter: Adapter, profile: Profile, path: Path) -> None:
    with closing(sqlite3.connect(path)) as db:
        for message, data in db.execute("SELECT id, data FROM session_message WHERE type = 'assistant'").fetchall():
            parts = db.execute("SELECT data FROM session_part WHERE message_id = ? ORDER BY ordinal", (message,))
            whole = {**json.loads(data), "content": [json.loads(p[0]) for p in parts]}
            db.execute("UPDATE session_message SET data = ? WHERE id = ?", (json.dumps(whole), message))
        expected = {i: (m.message_count, m.models) for i, m in listed(adapter, profile).items()}
        db.execute("DROP TABLE session_part")
        db.commit()

    fresh = Adapter(home=adapter.home, env={})

    assert {i: (m.message_count, m.models) for i, m in listed(fresh, profile).items()} == expected
