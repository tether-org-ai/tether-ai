"""The shared adapter contract against the scrubbed OpenCode fixture, and how its sessions are started and labelled."""

import json
import os
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from tether.adapters.base import AgentAdapter
from tether.adapters.opencode.adapter import Adapter
from tether.adapters.sdk.contract import AdapterContract
from tether.domain.identity import Profile, SessionRef

FIXTURE = "opencode/2.5.1"
SWITCHED = "ses_qjxb2j3x1o0yvsxwi9ue6iis8m"
PARENT, CHILD = "ses_r3i4qak9d81oapt7p3fjax2ofz", "ses_al5nsi4yxbk9ccyubj5fo2x0d8"


class TestOpenCodeHome(AdapterContract):
    @pytest.fixture
    def adapter(self, fixture_home: Callable[..., Path]) -> AgentAdapter:
        return Adapter(home=fixture_home(FIXTURE), env={})


@pytest.fixture
def adapter(fixture_home: Callable[..., Path]) -> Adapter:
    return Adapter(home=fixture_home(FIXTURE), env={})


@pytest.fixture
def profile(adapter: Adapter) -> Profile:
    return adapter.detect()[0]


def change(profile: Profile, statement: str, *values: object) -> None:
    with closing(sqlite3.connect(profile.root / "opencode.db")) as db:
        assert db.execute(statement, values).rowcount
        db.commit()


# --- where a session ran ------------------------------------------------------------------------


def test_a_prompt_typed_in_the_desktop_app_labels_the_session(adapter: Adapter, profile: Profile) -> None:
    assert {tuple(m.surfaces) for m in adapter.list_sessions(profile)} == {("cli",)}
    data = {"text": "And now?", "files": [], "metadata": {"displayText": "And now?", "comments": [], "attachments": []}}
    change(
        profile,
        "UPDATE session_message SET data = ?, time_updated = time_updated + 1 WHERE seq = 17 AND session_id = ?",
        json.dumps(data),
        SWITCHED,
    )

    (meta,) = [m for m in adapter.list_sessions(profile) if m.ref.native_id == SWITCHED]

    assert meta.surfaces == ["cli", "desktop"], "started in the CLI and continued in the app"
    assert [m.surface for m in adapter.read_session(meta.ref).messages] == ["cli", "cli", *["desktop"] * 3]


def test_the_commands_name_another_data_folder(adapter: Adapter, profile: Profile, tmp_path: Path) -> None:
    ref = SessionRef(agent="opencode", profile_id=profile.id, native_id=SWITCHED)
    assert adapter.resume_command(ref) == f"opencode --session {SWITCHED}"

    moved = tmp_path / "other data" / "opencode"
    moved.parent.mkdir()
    profile.root.rename(moved)
    other = Adapter(home=adapter.home, env={}, extra_profiles=[moved])
    (away,) = other.detect()

    env = f"XDG_DATA_HOME='{moved.parent}'"
    assert (
        other.resume_command(ref.model_copy(update={"profile_id": away.id})) == f"{env} opencode --session {SWITCHED}"
    )
    assert other.start_command(away, "/w", prompt="Hi") == f"cd /w && {env} opencode --prompt Hi"
    with pytest.raises(KeyError):
        other.resume_command(ref)


# --- in use? ------------------------------------------------------------------------------------


def test_only_a_session_that_was_just_written_to_is_in_use(adapter: Adapter, profile: Profile) -> None:
    now = int(time.time() * 1000)
    assert not adapter.live_status(profile, sessions=[SWITCHED, PARENT]).live
    change(profile, "UPDATE session_v2 SET time_updated = ? WHERE id = ?", now, CHILD)

    assert adapter.live_status(profile, sessions=[PARENT]).live, "its sub-agent is at work"
    assert not adapter.live_status(profile, sessions=[SWITCHED]).live
    assert not adapter.live_status(profile, sessions=[]).live
    database = profile.root / "opencode.db"
    assert not adapter.live_status(profile, sessions=[PARENT], ignore=[database]).live, "Tether.ai wrote it"


def test_a_running_service_is_a_caution_and_no_more(adapter: Adapter, profile: Profile) -> None:
    state = adapter.home / ".local" / "state" / "opencode" / "service.json"
    state.parent.mkdir(parents=True)
    state.write_text(json.dumps({"pid": os.getpid(), "password": "planted" * 3}), encoding="utf-8")

    session, settings = adapter.live_status(profile, sessions=[SWITCHED]), adapter.live_status(profile)

    assert not session.live
    assert session.warnings == ["OpenCode is running. Open the session again to see this change."]
    assert "opencode reload" in settings.warnings[0]
    assert "planted" not in session.model_dump_json() + settings.model_dump_json()


def test_settings_someone_is_changing_are_in_use(adapter: Adapter, profile: Profile) -> None:
    config = adapter.home / ".config" / "opencode" / "opencode.jsonc"
    os.utime(config, (1, 1))
    assert not adapter.is_live(profile)

    os.utime(config)

    assert adapter.is_live(profile)
    assert not adapter.live_status(profile, ignore=[config]).live
