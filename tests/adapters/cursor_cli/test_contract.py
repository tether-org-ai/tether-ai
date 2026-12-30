"""The shared adapter contract against the recorded Cursor CLI sessions, and what is particular to their listing."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.adapters.sdk_cursor_sessions import CHILD, COMPACTED, FAILED, FORK, PICTURE, PLAIN, PLAN, TOOLS
from tether.adapters.base import AgentAdapter
from tether.adapters.cursor_cli.adapter import Adapter
from tether.adapters.sdk.contract import AdapterContract
from tether.domain.identity import Profile, SessionRef
from tether.domain.session import SessionMeta

FIXTURE = "cursor-cli/2.0.21"


class TestCursorCliHome(AdapterContract):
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


def session_folder(profile: Profile, native: str) -> Path:
    return profile.root / "agent-host" / "sessions" / native


def test_sessions_are_listed_from_their_own_folders(adapter: Adapter, profile: Profile) -> None:
    found = listed(adapter, profile)

    assert sorted(found) == sorted([PLAIN, TOOLS, FAILED, PLAN, PICTURE, COMPACTED, FORK])
    assert [native for native, m in found.items() if m.archived] == [FAILED]
    plain = found[PLAIN]
    assert plain.title == "A short title"
    assert plain.cwd == Path("/home/user/p")
    assert plain.message_count == 4
    assert plain.models == ["scripted", "other"]
    assert plain.surfaces == ["cli"]


def test_a_helpers_session_is_part_of_the_one_that_started_it(adapter: Adapter, profile: Profile) -> None:
    before = listed(adapter, profile)[COMPACTED]
    assert CHILD not in listed(adapter, profile)

    with (session_folder(profile, CHILD) / "meta.json").open("a") as handle:
        handle.write("\n")
    assert listed(adapter, profile)[COMPACTED].fingerprint != before.fingerprint

    shutil.rmtree(session_folder(profile, COMPACTED))
    alone = listed(adapter, profile)[CHILD]
    assert alone.title, "a session without a title is called by its first prompt"


def test_a_session_of_another_version_is_listed_and_not_read(adapter: Adapter, profile: Profile) -> None:
    path = session_folder(profile, PLAIN) / "meta.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"schemaVersion": 2}))

    meta = listed(adapter, profile)[PLAIN]

    assert meta.message_count == 0
    assert meta.title == "A short title"
    with pytest.raises(ValueError, match="version 2"):
        adapter.read_session(meta.ref)


def test_a_damaged_session_hides_no_other(adapter: Adapter, profile: Profile) -> None:
    (session_folder(profile, PLAIN) / "session.sqlite").write_bytes(b"not a database, not at all")
    (session_folder(profile, TOOLS) / "meta.json").write_text("{")

    found = listed(adapter, profile)

    assert found[PLAIN].message_count == 0
    assert TOOLS not in found
    assert found[PICTURE].message_count == 2
    with pytest.raises(ValueError, match="could not be read"):
        adapter.read_session(found[PLAIN].ref)


def test_the_commands_name_another_folder(adapter: Adapter, profile: Profile, tmp_path: Path) -> None:
    ref = SessionRef(agent="cursor-cli", profile_id=profile.id, native_id=PLAIN)
    assert adapter.resume_command(ref) == f"agent --resume {PLAIN}"
    assert adapter.start_command(profile, "/w") == "cd /w && agent"
    assert adapter.start_command(profile, "/w", prompt="- a list") == "cd /w && agent -- '- a list'"

    moved = tmp_path / "other grok"
    profile.root.rename(moved)
    other = Adapter(home=adapter.home, env={"GROK_HOME": str(moved)})
    (away,) = other.detect()

    expected = f"GROK_HOME='{moved}' agent --resume {PLAIN}"
    assert other.resume_command(ref.model_copy(update={"profile_id": away.id})) == expected
    with pytest.raises(KeyError):
        other.resume_command(ref)


def test_the_version_is_read_and_the_program_not_run(adapter: Adapter) -> None:
    assert adapter.installed_version() == "2.0.21"
