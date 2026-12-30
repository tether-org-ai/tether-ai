"""The shared adapter contract against the built Cursor desktop fixture, and what is particular to the app."""

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from tether.adapters.base import AgentAdapter
from tether.adapters.cursor.adapter import Adapter
from tether.adapters.sdk.contract import AdapterContract
from tether.domain.identity import Profile
from tether.domain.session import SessionMeta
from tether.domain.uir import TextBlock, ToolCallBlock

FIXTURE = "cursor/3.35.11"
PLAIN, TOOLS, PICTURE, HELPED, HELPER, UNUSED, TEXT_ONLY = (
    f"c000000{n}-0000-4000-8000-00000000000{n}" for n in range(1, 8)
)


class TestCursorHome(AdapterContract):
    @pytest.fixture
    def adapter(self, fixture_home: Callable[..., Path]) -> AgentAdapter:
        return Adapter(home=fixture_home(FIXTURE), env={})


@pytest.fixture
def adapter(fixture_home: Callable[..., Path]) -> Adapter:
    return Adapter(home=fixture_home(FIXTURE), env={})


@pytest.fixture
def profile(adapter: Adapter) -> Profile:
    return adapter.detect()[0]


def listed(adapter: Adapter, profile: Profile) -> dict[str, SessionMeta]:
    return {m.ref.native_id: m for m in adapter.list_sessions(profile)}


def change(profile: Profile, statement: str, *values: object) -> None:
    with closing(sqlite3.connect(profile.root / "User/globalStorage/state.vscdb")) as db:
        assert db.execute(statement, values).rowcount
        db.commit()


def test_chats_come_from_the_headers_table(adapter: Adapter, profile: Profile) -> None:
    found = listed(adapter, profile)

    assert sorted(found) == [PLAIN, TOOLS, PICTURE, HELPED, TEXT_ONLY]
    assert [native for native, m in found.items() if m.archived] == [PICTURE]
    plain = found[PLAIN]
    assert plain.title == "What a greeting is"
    assert plain.cwd == Path("/home/user/p")
    assert plain.message_count == 4
    assert plain.surfaces == ["desktop"]
    assert found[PICTURE].cwd is None, "a chat in a window without a folder"


def test_the_folder_is_the_workspaces(adapter: Adapter, profile: Profile) -> None:
    (workspace,) = (profile.root / "User/workspaceStorage").iterdir()
    (workspace / "workspace.json").write_text(json.dumps({"folder": "file:///home/user/moved%20here"}))

    assert listed(adapter, profile)[PLAIN].cwd == Path("/home/user/moved here")


def test_a_chat_whose_messages_are_gone_is_read_from_the_text_mirror(adapter: Adapter, profile: Profile) -> None:
    meta = listed(adapter, profile)[TEXT_ONLY]

    session = adapter.read_session(meta.ref)

    assert [m.role for m in session.messages][:2] == ["user", "assistant"]
    assert [r.format for r in session.passthrough] == ["cursor-mirror"]
    first = session.messages[0].blocks[0]
    assert isinstance(first, TextBlock)
    assert "<user_query>" not in first.text


def test_a_helpers_chat_is_part_of_the_one_that_started_it(adapter: Adapter, profile: Profile) -> None:
    before = listed(adapter, profile)[HELPED]
    change(profile, "UPDATE composerHeaders SET lastUpdatedAt = lastUpdatedAt + 1 WHERE composerId = ?", HELPER)
    assert listed(adapter, profile)[HELPED].fingerprint != before.fingerprint

    change(profile, "DELETE FROM composerHeaders WHERE composerId = ?", HELPED)
    assert HELPER in listed(adapter, profile)


def test_an_unknown_version_of_the_chat_is_listed_and_not_read(adapter: Adapter, profile: Profile) -> None:
    change(
        profile,
        "UPDATE cursorDiskKV SET value = replace(value, '\"_v\": 18', '\"_v\": 99') WHERE key = ?",
        f"composerData:{PLAIN}",
    )

    meta = listed(adapter, profile)[PLAIN]

    assert meta.message_count == 0
    with pytest.raises(ValueError, match="version 99"):
        adapter.read_session(meta.ref)


def test_the_chat_is_opened_in_the_app_and_not_from_a_shell(adapter: Adapter, profile: Profile) -> None:
    meta = listed(adapter, profile)[TOOLS]
    assert adapter.resume_command(meta.ref) == ""
    assert adapter.start_command(profile, "/w", prompt="Hi") is None


def test_the_calls_of_a_chat_are_read(adapter: Adapter, profile: Profile) -> None:
    session = adapter.read_session(listed(adapter, profile)[TOOLS].ref)
    assert [b for m in session.messages for b in m.blocks if isinstance(b, ToolCallBlock)]


def test_the_macos_folder_is_found_too(adapter: Adapter, profile: Profile) -> None:
    moved = adapter.home / "Library/Application Support/Cursor"
    moved.parent.mkdir(parents=True)
    profile.root.rename(moved)

    (found,) = adapter.detect()

    assert found.root == moved
    assert UNUSED not in listed(adapter, found)
