"""Is Claude in use on a profile? Process, lock files, recent writes, and the rule for a container (ADR-16)."""

import json
import os
import time
from collections.abc import Callable
from pathlib import Path

from tests.adapters.claude.test_sessions import SID, user, write_transcript
from tests.adapters.fakes import FakeAdapter
from tether.adapters.base import live_status_of
from tether.adapters.claude.adapter import Adapter
from tether.domain.identity import Profile

DEAD = 99999999  # no such process


def profile_of(home: Path, kind: str = "config-dir") -> tuple[Adapter, Profile]:
    adapter = Adapter(home=home, env={}, platform="linux")
    return adapter, next(p for p in adapter.detect() if p.kind == kind)


def old(path: Path) -> None:
    stamp = time.time() - 3600
    os.utime(path, (stamp, stamp))


def claim(home: Path, pid: int, folder: str = "sessions", name: str | None = None) -> Path:
    where = home / ".claude" / folder
    where.mkdir(parents=True, exist_ok=True)
    path = where / (name or f"{pid}.json")
    path.write_text(json.dumps({"pid": pid, "sessionId": SID}))
    return path


def test_an_idle_profile_is_not_live(isolated_home: Path) -> None:
    old(write_transcript(isolated_home, [user("hello")]))
    adapter, profile = profile_of(isolated_home)

    status = adapter.live_status(profile)

    assert (status.live, status.reasons, status.process_check) == (False, [], True)


def test_a_running_session_process_makes_it_live(isolated_home: Path) -> None:
    old(write_transcript(isolated_home, [user("hello")]))
    claim(isolated_home, os.getpid())
    claim(isolated_home, DEAD)
    adapter, profile = profile_of(isolated_home)

    status = adapter.live_status(profile)

    assert status.live
    assert [r for r in status.reasons if f"pid {os.getpid()}" in r]
    assert not [r for r in status.reasons if str(DEAD) in r]


def test_a_live_editor_lock_file_makes_it_live(isolated_home: Path) -> None:
    old(write_transcript(isolated_home, [user("hello")]))
    claim(isolated_home, os.getpid(), folder="ide", name="56005.lock")
    adapter, profile = profile_of(isolated_home)

    assert adapter.live_status(profile).live


def test_a_file_changed_inside_the_window_makes_it_live_and_outside_it_does_not(isolated_home: Path) -> None:
    path = write_transcript(isolated_home, [user("hello")])
    adapter, profile = profile_of(isolated_home)

    assert adapter.live_status(profile).live
    assert not adapter.live_status(profile, window=0).live
    old(path)
    assert not adapter.live_status(profile).live


def test_in_a_container_any_session_file_counts_because_pids_cannot_be_checked(isolated_home: Path) -> None:
    old(write_transcript(isolated_home, [user("hello")]))
    claim(isolated_home, DEAD)
    adapter, profile = profile_of(isolated_home)

    status = adapter.live_status(profile, in_container=True)

    assert status.live
    assert status.process_check is False
    assert not adapter.live_status(profile).live  # on the host the pid is checked, and it is gone


def test_claude_desktop_cannot_be_checked_from_a_container_so_a_whole_account_change_only_warns(
    fixture_home: Callable[..., Path],
) -> None:
    home = fixture_home("claude/2.1.339")
    adapter = Adapter(home=home, env={}, platform="linux")
    (account,) = [p for p in adapter.detect() if p.kind == "desktop-account"][:1]

    in_container = adapter.live_status(account, in_container=True)

    assert not in_container.live
    assert in_container.reasons == []
    assert any("Claude Desktop cannot be checked from a container" in warning for warning in in_container.warnings)
    assert not in_container.process_check
    assert not adapter.live_status(account).live
    assert adapter.live_status(account).warnings == []


def test_a_change_to_named_sessions_of_a_desktop_account_goes_ahead_with_a_caution_in_a_container(
    fixture_home: Callable[..., Path],
) -> None:
    home = fixture_home("claude/2.1.339")
    adapter = Adapter(home=home, env={}, platform="linux")
    (account,) = [p for p in adapter.detect() if p.kind == "desktop-account"][:1]

    for sessions in ([], ["a-session"]):
        inside = adapter.live_status(account, in_container=True, sessions=sessions)
        assert not inside.live
        assert any("restart it" in w for w in inside.warnings)
        outside = adapter.live_status(account, sessions=sessions)
        assert not outside.live
        assert outside.warnings == []


def test_an_adapter_that_only_has_is_live_still_gets_a_status(tmp_path: Path) -> None:
    fake = FakeAdapter(tmp_path)
    (profile,) = fake.detect()

    assert live_status_of(fake, profile, in_container=True).process_check is False
    assert live_status_of(fake, profile).live is fake.is_live(profile)


OTHER = "11111111-2222-4333-8444-555555555555"


def test_a_running_claude_code_is_a_warning_for_its_own_session_and_blocks_nothing(isolated_home: Path) -> None:
    """A single-session change is stopped only by that session's transcript changing; a process or a stale pid file is a
    warning the user may go ahead past."""
    old(write_transcript(isolated_home, [user("hello")]))
    claim(isolated_home, os.getpid())  # a running Claude Code, in session SID
    adapter, profile = profile_of(isolated_home)

    mine = adapter.live_status(profile, sessions=[SID])
    elsewhere = adapter.live_status(profile, sessions=[OTHER])
    makes_new = adapter.live_status(profile, sessions=[])

    assert (mine.live, len(mine.warnings)) == (False, 1)
    assert "may have this session open" in mine.warnings[0]
    assert (elsewhere.live, elsewhere.warnings) == (False, [])
    assert (makes_new.live, makes_new.warnings) == (False, [])
    assert adapter.live_status(profile).live, "a change to settings still waits for any use of the profile"


def test_a_transcript_just_written_stops_a_change_to_that_session_only(isolated_home: Path) -> None:
    write_transcript(isolated_home, [user("hello")])  # written now, as SID
    adapter, profile = profile_of(isolated_home)

    assert adapter.live_status(profile, sessions=[SID]).live
    assert not adapter.live_status(profile, sessions=[OTHER]).live
    assert not adapter.live_status(profile, sessions=[]).live


def test_in_a_container_a_stale_session_file_is_only_a_warning(isolated_home: Path) -> None:
    old(write_transcript(isolated_home, [user("hello")]))
    claim(isolated_home, DEAD)  # the pid cannot be checked from a container
    adapter, profile = profile_of(isolated_home)

    inside = adapter.live_status(profile, in_container=True, sessions=[SID])
    assert (inside.live, len(inside.warnings), inside.process_check) == (False, 1, False)
    assert adapter.live_status(profile, in_container=True, sessions=[OTHER]).warnings == []
    assert adapter.live_status(profile, sessions=[SID]).warnings == [], "on the host the pid is checked, and it is gone"
