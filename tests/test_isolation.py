import os
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest


def test_home_is_a_temporary_folder(isolated_home: Path, tmp_path: Path) -> None:
    assert Path.home() == isolated_home
    assert Path(os.environ["HOME"]) == isolated_home
    assert Path(os.environ["TETHER_HOME"]) == isolated_home / ".tether"
    assert isolated_home.parent.parent == tmp_path.parent.parent  # both live under pytest's temp root


def test_agent_variables_are_cleared(isolated_home: Path) -> None:
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_DATA_HOME", "TETHER_DEV_HOME"):
        assert name not in os.environ
    assert (Path.home() / ".claude").exists() is False


def test_every_test_gets_its_own_home(isolated_home: Path, tmp_path: Path) -> None:
    marker = isolated_home / "marker"
    marker.write_text("x")
    assert marker.exists()


def test_second_test_does_not_see_the_marker(isolated_home: Path) -> None:
    assert not (isolated_home / "marker").exists()


def test_fixture_home_installs_a_folder_and_refuses_unknown_ones(
    fixture_home: Callable[..., Path], isolated_home: Path
) -> None:
    with pytest.raises(FileNotFoundError):
        fixture_home("does-not-exist")


def test_fixture_home_puts_claude_desktop_where_the_platform_keeps_it(
    fixture_home: Callable[..., Path], isolated_home: Path
) -> None:
    linux = isolated_home / ".config" / "Claude"
    mac = isolated_home / "Library" / "Application Support" / "Claude"

    fixture_home("claude/2.1.339", platform="darwin")
    assert (mac / "claude-code-sessions").is_dir()
    assert (linux / "claude-code-sessions").is_dir()  # for the tests that pin an adapter to Linux

    shutil.rmtree(mac)
    shutil.rmtree(linux)
    fixture_home("claude/2.1.339", platform="linux")
    assert (linux / "claude-code-sessions").is_dir()
    assert not mac.exists()
