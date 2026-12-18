"""Is Claude in use on a profile? Process, lock files, recent writes, and the rule for a container (ADR-16)."""

import json
import os
import time
from collections.abc import Callable
from pathlib import Path

from tests.adapters.claude.test_sessions import SID, user, write_transcript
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


def test_claude_desktop_cannot_be_checked_from_a_container_so_its_writes_are_refused(
    fixture_home: Callable[..., Path],
) -> None:
    home = fixture_home("claude/2.1.339")
    adapter = Adapter(home=home, env={}, platform="linux")
    (account,) = [p for p in adapter.detect() if p.kind == "desktop-account"][:1]

    in_container = adapter.live_status(account, in_container=True)

    assert in_container.live
    assert any("Desktop" in reason for reason in in_container.reasons)
    assert not adapter.live_status(account).live


def test_an_adapter_that_only_has_is_live_still_gets_a_status(tmp_path: Path) -> None:
    from tests.adapters.fakes import FakeAdapter
    from tether.adapters.base import live_status_of

    fake = FakeAdapter(tmp_path)
    (profile,) = fake.detect()

    assert live_status_of(fake, profile, in_container=True).process_check is False
    assert live_status_of(fake, profile).live is fake.is_live(profile)
