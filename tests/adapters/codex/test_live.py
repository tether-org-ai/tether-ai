"""Is Codex in use on a home? Its daemon, a running process, recent writes, and the container rule (ADR-16)."""

import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.adapters.codex.rollouts import Rollout
from tests.adapters.codex.test_adapter import adapter_for, age, only_profile

DEAD = 99999999


def idle_home(tmp_path: Path) -> Path:
    age(Rollout(tmp_path / ".codex").user("hi").path)
    return tmp_path / ".codex"


@pytest.fixture
def codex_process(tmp_path: Path) -> Iterator[int]:
    """A real process whose executable is called codex."""
    binary = tmp_path / "bin" / "codex"
    binary.parent.mkdir()
    shutil.copy(shutil.which("sleep") or "/bin/sleep", binary)
    process = subprocess.Popen([str(binary), "30"])  # noqa: S603 - a copy of sleep
    time.sleep(0.2)
    yield process.pid
    process.kill()
    process.wait()


def test_an_idle_home_is_not_live(tmp_path: Path) -> None:
    idle_home(tmp_path)
    adapter = adapter_for(tmp_path)

    status = adapter.live_status(only_profile(adapter))

    assert (status.live, status.reasons, status.process_check) == (False, [], True)


@pytest.mark.skipif(sys.platform == "win32", reason="ps")
def test_a_running_codex_process_makes_it_live(tmp_path: Path, codex_process: int) -> None:
    idle_home(tmp_path)
    adapter = adapter_for(tmp_path)

    status = adapter.live_status(only_profile(adapter))

    assert status.live
    assert any(str(codex_process) in reason for reason in status.reasons)


def test_a_live_daemon_pid_file_makes_it_live(tmp_path: Path) -> None:
    root = idle_home(tmp_path)
    (root / "app-server-daemon").mkdir()
    (root / "app-server-daemon" / "daemon.pid").write_text(f"{os.getpid()}\n")
    adapter = adapter_for(tmp_path)

    assert adapter.live_status(only_profile(adapter)).live
    (root / "app-server-daemon" / "daemon.pid").write_text(f"{DEAD}\n")
    assert not adapter.live_status(only_profile(adapter)).live


def test_a_changed_rollout_history_or_database_log_inside_the_window_makes_it_live(tmp_path: Path) -> None:
    root = idle_home(tmp_path)
    adapter = adapter_for(tmp_path)
    profile = only_profile(adapter)
    for name in ("history.jsonl", "logs_2.sqlite-wal"):
        path = root / name
        path.write_text("x")
        assert adapter.live_status(profile).live, name
        assert not adapter.live_status(profile, window=0).live
        age(path)
        assert not adapter.live_status(profile).live


def test_in_a_container_the_daemon_pid_file_counts_and_the_process_check_is_off(tmp_path: Path) -> None:
    root = idle_home(tmp_path)
    (root / "app-server-daemon").mkdir()
    (root / "app-server-daemon" / "daemon.pid").write_text(f"{DEAD}\n")
    adapter = adapter_for(tmp_path)

    status = adapter.live_status(only_profile(adapter), in_container=True)

    assert status.live
    assert status.process_check is False


@pytest.mark.skipif(sys.platform == "win32", reason="ps")
def test_a_running_codex_is_a_warning_for_a_change_to_sessions_and_blocks_nothing(
    tmp_path: Path, codex_process: int
) -> None:
    idle_home(tmp_path)
    adapter = adapter_for(tmp_path)
    profile = only_profile(adapter)

    for sessions in ([], ["some-session"]):
        status = adapter.live_status(profile, sessions=sessions)
        assert (status.live, len(status.warnings)) == (False, 1)
        assert "close Codex" in status.warnings[0]
    assert adapter.live_status(profile).live, "the files Codex rewrites for every session wait for any use of it"


def test_a_rollout_just_written_stops_a_change_to_that_session_only(tmp_path: Path) -> None:
    rollout = Rollout(tmp_path / ".codex").user("hi")  # written now
    adapter = adapter_for(tmp_path)
    profile = only_profile(adapter)

    assert adapter.live_status(profile, sessions=[rollout.path.stem[-36:]]).live
    assert not adapter.live_status(profile, sessions=["another-session"]).live
    assert not adapter.live_status(profile, sessions=[]).live
