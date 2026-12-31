"""Chats that the desktop app keeps in its newer store, next to those still in its database."""

import json
import os
import shutil
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from tests.adapters.cursor.new_store import TURN, add_chat, sessions_of
from tests.adapters.cursor.test_contract import FIXTURE, HELPED, PLAIN, listed
from tests.adapters.sdk_cursor_sessions import CHILD, COMPACTED, TOOLS, read
from tests.adapters.sdk_cursor_sessions import PLAIN as RECORDED
from tether.adapters.base import AgentAdapter
from tether.adapters.cursor.adapter import Adapter
from tether.adapters.cursor_cli.adapter import Adapter as CliAdapter
from tether.adapters.sdk.contract import AdapterContract
from tether.adapters.sdk.forking import ImportRefused
from tether.domain.identity import Profile
from tether.domain.uir import TextBlock

NEW = "d0000001-0000-4000-8000-000000000001"
LATER = {"updatedAtMs": 4_000_000_000_000}


class TestCursorHomeWithTheNewStore(AdapterContract):
    @pytest.fixture
    def adapter(self, fixture_home: Callable[..., Path]) -> AgentAdapter:
        home = fixture_home(FIXTURE)
        add_chat(home, NEW, TOOLS)
        add_chat(home, PLAIN, RECORDED, meta=LATER)
        return Adapter(home=home, env={})


@pytest.fixture
def adapter(fixture_home: Callable[..., Path]) -> Adapter:
    return Adapter(home=fixture_home(FIXTURE), env={})


@pytest.fixture
def profile(adapter: Adapter) -> Profile:
    return adapter.detect()[0]


def test_a_chat_of_the_new_store_is_listed_and_read(adapter: Adapter, profile: Profile) -> None:
    before = set(listed(adapter, profile))
    add_chat(adapter.home, NEW, TOOLS)

    found = listed(adapter, profile)

    assert set(found) == before | {NEW}
    meta, expected = found[NEW], read(TOOLS).messages
    assert meta.message_count == len(expected)
    assert meta.surfaces == ["desktop"]
    assert meta.cwd == Path("/home/user/p")
    session = adapter.read_session(meta.ref)
    assert session.messages == expected
    assert session.source.agent == "cursor"
    assert session.source.agent_version == adapter.installed_version()


def test_a_chat_with_one_turn_has_only_a_last_turn(adapter: Adapter, profile: Profile) -> None:
    folder = add_chat(adapter.home, NEW, RECORDED, turns=[0, 0])

    session = adapter.read_session(listed(adapter, profile)[NEW].ref)

    assert session.messages == [
        m.model_copy(update={"parent_id": session.messages[0].id if i else None})
        for i, m in enumerate(read(RECORDED).messages[2:])
    ]
    assert folder.is_dir()


def test_the_summary_and_every_turn_of_a_compacted_chat_are_read(adapter: Adapter, profile: Profile) -> None:
    add_chat(adapter.home, NEW, COMPACTED)
    session = adapter.read_session(listed(adapter, profile)[NEW].ref)
    assert session.messages == read(COMPACTED).messages
    assert [r.format for r in session.passthrough] == ["cursor-compaction"]


def test_a_chat_in_both_stores_is_listed_once_as_it_is_now(adapter: Adapter, profile: Profile) -> None:
    old = listed(adapter, profile)[PLAIN]
    folder = add_chat(adapter.home, PLAIN, TOOLS, meta=LATER | {"title": "Went on in the new store"})

    chats = [m for m in adapter.list_sessions(profile) if m.ref.native_id == PLAIN]

    assert [m.title for m in chats] == ["Went on in the new store"]
    assert chats[0].fingerprint != old.fingerprint
    assert adapter.read_session(chats[0].ref).messages == read(TOOLS).messages

    said = json.loads((folder / "meta.json").read_text())
    (folder / "meta.json").write_text(json.dumps(said | {"updatedAtMs": 2, "createdAtMs": 1}))
    assert listed(adapter, profile)[PLAIN].title == old.title, "Cursor went on in the database"
    assert adapter.read_session(old.ref).title == old.title


def test_a_helper_in_the_new_store_is_part_of_its_chat(adapter: Adapter, profile: Profile) -> None:
    add_chat(adapter.home, NEW, COMPACTED)
    add_chat(adapter.home, CHILD, CHILD)
    with closing(sqlite3.connect(sessions_of(adapter.home).parent / "data.sqlite")) as db:
        db.execute("CREATE TABLE ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)")
        db.execute("INSERT INTO ItemTable VALUES (?, ?)", (f"agentHostDaemon:subagentChild:{NEW}:call", f'"{CHILD}"'))
        db.commit()

    found = listed(adapter, profile)

    assert NEW in found
    assert HELPED in found
    assert CHILD not in found


def test_a_turn_that_is_missing_is_noted(adapter: Adapter, profile: Profile) -> None:
    folder = add_chat(adapter.home, NEW, TOOLS)
    with closing(sqlite3.connect(folder / "session.sqlite")) as db:
        assert db.execute("DELETE FROM cursorDiskKV WHERE key = ?", (f"{TURN}{0:012d}",)).rowcount
        db.commit()

    session = adapter.read_session(listed(adapter, profile)[NEW].ref)

    assert session.messages
    assert [r.data.get("unreadable") for r in session.passthrough] == [True]


def test_a_root_of_a_later_version_is_not_guessed_at(adapter: Adapter, profile: Profile) -> None:
    add_chat(adapter.home, NEW, TOOLS, version=2)

    meta = listed(adapter, profile)[NEW]

    assert meta.message_count == 0
    with pytest.raises(ValueError, match="version 2"):
        adapter.read_session(meta.ref)


def test_what_can_not_be_read_comes_from_the_text_mirror(adapter: Adapter, profile: Profile) -> None:
    add_chat(adapter.home, NEW, TOOLS, version=2)
    mirror = sessions_of(adapter.home).parent / "projects/home-user-p/agent-transcripts" / NEW / f"{NEW}.jsonl"
    mirror.parent.mkdir(parents=True)
    said = {"role": "user", "message": {"content": [{"type": "text", "text": "Only this is left"}]}}
    mirror.write_text(json.dumps(said))

    meta = listed(adapter, profile)[NEW]
    session = adapter.read_session(meta.ref)

    assert meta.message_count == 1
    assert session.messages[0].blocks == [TextBlock(text="Only this is left")]
    assert [r.format for r in session.passthrough] == ["cursor-mirror"]


def test_the_new_store_is_watched_and_tells_that_cursor_is_in_use(adapter: Adapter, profile: Profile) -> None:
    add_chat(adapter.home, NEW, TOOLS)
    store = sessions_of(adapter.home)
    assert {store, store.parent / "data.sqlite"} <= set(adapter.watched_files(profile))

    os.utime(profile.root / "User/globalStorage/state.vscdb", (0, 0))  # else it is as new as the checkout

    status = adapter.live_status(profile, window=600)

    assert status.reasons == ["a Cursor chat changed in the last 600 seconds"]
    assert not adapter.live_status(profile, window=600, sessions=[PLAIN]).live


def test_the_chats_belong_to_the_usual_folder_only(adapter: Adapter, profile: Profile, tmp_path: Path) -> None:
    other = tmp_path / "second"
    shutil.copytree(profile.root, other)
    two = Adapter(home=adapter.home, env={}, extra_profiles=[other])
    add_chat(adapter.home, NEW, TOOLS)

    first, second = two.detect()

    assert NEW in listed(two, first)
    assert NEW not in listed(two, second)


def test_the_cli_reads_the_newer_root_and_does_not_change_it(fixture_home: Callable[..., Path]) -> None:
    home = fixture_home("cursor-cli/2.0.21")
    made = add_chat(home, NEW, TOOLS)
    made.rename(home / ".grok" / "agent-host" / "sessions" / NEW)
    cli = CliAdapter(home=home, env={})

    meta = {m.ref.native_id: m for m in cli.list_sessions(cli.detect()[0])}[NEW]
    session = cli.read_session(meta.ref)

    assert session.messages == read(TOOLS).messages
    with pytest.raises(ImportRefused, match="can't change"):
        cli.plan_edit(meta, session.messages[0].id, "New", 0)
