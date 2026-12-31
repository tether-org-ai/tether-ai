"""The shared adapter contract against both Antigravity fixtures, and what is particular to their listing."""

import shutil
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tether.adapters.antigravity.adapter import Adapter
from tether.adapters.antigravity_cli.adapter import Adapter as CliAdapter
from tether.adapters.base import AgentAdapter
from tether.adapters.sdk.contract import AdapterContract
from tether.domain.identity import SessionRef
from tether.domain.session import SessionMeta
from tether.domain.uir import TextBlock

DESKTOP, CLI_FIXTURE = "antigravity/2.39.0", "antigravity-cli/1.5.30"
PLAIN = "a1000000-0000-4000-8000-000000000001"
BARE = "a1000000-0000-4000-8000-000000000002"
CHILD = "a1000000-0000-4000-8000-000000000003"
ARCHIVED = "a1000000-0000-4000-8000-000000000004"
CLI = "c1000000-0000-4000-8000-000000000001"


class TestAntigravityHome(AdapterContract):
    @pytest.fixture
    def adapter(self, fixture_home: Callable[..., Path]) -> AgentAdapter:
        return Adapter(home=fixture_home(DESKTOP, CLI_FIXTURE))


class TestAntigravityCliHome(AdapterContract):
    @pytest.fixture
    def adapter(self, fixture_home: Callable[..., Path]) -> AgentAdapter:
        return CliAdapter(home=fixture_home(DESKTOP, CLI_FIXTURE))


@pytest.fixture
def home(fixture_home: Callable[..., Path]) -> Path:
    return fixture_home(DESKTOP, CLI_FIXTURE)


def listed(adapter: AgentAdapter) -> dict[str, SessionMeta]:
    (profile,) = adapter.detect()
    return {m.ref.native_id: m for m in adapter.list_sessions(profile)}


def summaries(home: Path) -> Path:
    return home / ".gemini" / "antigravity" / "conversation_summaries.db"


@pytest.mark.parametrize("with_summaries", [True, False], ids=["from the summaries", "from the conversations"])
def test_the_desktop_apps_conversations_are_listed(home: Path, with_summaries: bool) -> None:
    if not with_summaries:
        summaries(home).unlink()

    found = listed(Adapter(home=home))

    assert sorted(found) == [PLAIN, BARE, ARCHIVED], "a sub-agent counts as part of what started it"
    plain = found[PLAIN]
    assert plain.title == "Add a greeting"
    assert plain.cwd == Path("/home/user/p")
    assert plain.created_at == datetime(2026, 12, 8, 10, 0, tzinfo=UTC)
    assert plain.updated_at == datetime(2026, 12, 8, 10, 0, 50, tzinfo=UTC)
    assert plain.message_count == 4
    assert plain.models == ["gemini-4-hydrogen-high"]
    assert plain.surfaces == ["desktop"]
    assert [native for native, m in found.items() if m.archived] == [ARCHIVED]
    assert found[BARE].title == "Explain the build"
    assert found[BARE].message_count == 0


def test_the_clis_list_has_its_own_conversations_once(home: Path) -> None:
    found = listed(CliAdapter(home=home))

    assert list(found) == [CLI], "the desktop one its database also names is the desktop's"
    one = found[CLI]
    assert (one.title, one.surfaces, one.message_count) == ("List the files", ["cli"], 4)
    assert one.cwd is None, "a conversation without a project has no folder"


def test_a_name_given_by_the_person_wins_and_a_change_is_noticed(home: Path) -> None:
    adapter = Adapter(home=home)
    before = listed(adapter)[PLAIN]
    annotation = home / ".gemini" / "antigravity" / "annotations" / f"{PLAIN}.pbtxt"
    annotation.write_text('title:"A \\"new\\" name" pinned:true\n')

    after = listed(adapter)[PLAIN]

    assert after.title == 'A "new" name'
    assert after.fingerprint != before.fingerprint


def test_a_sub_agent_is_listed_by_itself_once_its_parent_is_gone(home: Path) -> None:
    (home / ".gemini" / "antigravity" / "conversations" / f"{PLAIN}.db").unlink()

    found = listed(Adapter(home=home))

    assert CHILD in found
    assert PLAIN not in found, "a row the summaries database still has is not a conversation"


def test_a_conversation_without_a_transcript_says_so(home: Path) -> None:
    adapter = Adapter(home=home)

    session = adapter.read_session(listed(adapter)[BARE].ref)

    (only,) = session.messages
    assert only.role == "system"
    assert isinstance(only.blocks[0], TextBlock)
    assert only.blocks[0].text.startswith("Content not supported yet")


def test_a_damaged_file_hides_no_other(home: Path) -> None:
    app = home / ".gemini" / "antigravity"
    (app / "conversations" / f"{PLAIN}.db").write_bytes(b"not a database, not at all")
    summaries(home).write_bytes(b"nor this")
    (app / "brain" / ARCHIVED / ".system_generated" / "logs" / "transcript_full.jsonl").write_text("{")

    found = listed(Adapter(home=home))

    assert {PLAIN, BARE, ARCHIVED} <= set(found)
    assert found[PLAIN].title == "Add a greeting"


def test_a_summaries_database_of_another_shape_is_left_alone(home: Path) -> None:
    db = sqlite3.connect(summaries(home))
    db.execute("ALTER TABLE conversation_summaries RENAME COLUMN last_modified_time TO modified")
    db.commit()
    db.close()

    assert listed(Adapter(home=home))[PLAIN].updated_at == datetime(2026, 12, 8, 10, 0, 50, tzinfo=UTC)


def test_the_commands_of_each(home: Path) -> None:
    desktop, cli = Adapter(home=home), CliAdapter(home=home)
    (mine,), (theirs,) = desktop.detect(), cli.detect()
    ref = SessionRef(agent="antigravity-cli", profile_id=theirs.id, native_id=CLI)

    assert cli.resume_command(ref) == f"agy --conversation {CLI}"
    assert cli.start_command(theirs, "/w") == "cd /w && agy"
    assert cli.start_command(theirs, "/w", prompt="Go on") == "cd /w && agy --prompt-interactive 'Go on'"
    assert desktop.start_command(mine, "/w") is None
    assert mine.id == "antigravity:~/.gemini/antigravity"
    with pytest.raises(KeyError):
        cli.resume_command(ref.model_copy(update={"profile_id": "antigravity-cli:nowhere"}))


def test_nothing_is_found_where_antigravity_never_ran(tmp_path: Path) -> None:
    (tmp_path / ".gemini" / "config").mkdir(parents=True)
    assert Adapter(home=tmp_path).detect() == []
    assert CliAdapter(home=tmp_path).detect() == []


def test_a_folder_moved_elsewhere_can_be_added(home: Path, tmp_path: Path) -> None:
    moved = tmp_path / "other" / "antigravity"
    shutil.move(str(home / ".gemini" / "antigravity"), moved)

    (profile,) = Adapter(home=home, extra_profiles=[moved]).detect()

    assert profile.root == moved


@pytest.mark.parametrize(
    "folder", [".config/Antigravity", "Library/Application Support/Antigravity", "AppData/Roaming/Antigravity"]
)
def test_the_account_is_the_one_that_signed_in_last(home: Path, tmp_path: Path, folder: str) -> None:
    settings = home / ".config" / "Antigravity" / "app_storage.json"
    there = home / folder / "app_storage.json"
    there.parent.mkdir(parents=True, exist_ok=True)
    settings.replace(there)

    for adapter in (Adapter(home=home), CliAdapter(home=home)):
        (profile,) = adapter.detect()
        assert profile.account is not None
        assert profile.account == adapter.account(profile)
        assert (profile.account.email, profile.account.display_name) == ("dana@example.com", "dana@example.com")
        assert "planted" not in profile.model_dump_json(), "nothing else of the file is kept"


@pytest.mark.parametrize(
    "content", ["{", "[]", "{}", '{"agy.onboarding.lastLoginUsername": ""}', '{"agy.onboarding.lastLoginUsername": 5}']
)
def test_without_a_name_there_is_no_account(home: Path, content: str) -> None:
    (home / ".config" / "Antigravity" / "app_storage.json").write_text(content)

    assert Adapter(home=home).detect()[0].account is None
