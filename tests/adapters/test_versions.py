import sys
from pathlib import Path

import pytest

from tether.adapters.versions import run_version_command


def test_version_command_runs_with_a_timeout_and_is_cached() -> None:
    run_version_command.cache_clear()
    assert run_version_command((sys.executable, "--version")) is not None
    assert run_version_command(("definitely-not-a-command-xyz", "--version")) is None
    assert run_version_command((sys.executable, "-c", "import time; time.sleep(5)"), 0.2) is None


def test_asking_for_a_version_writes_nothing_in_the_agents_folders(
    isolated_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Codex makes helper files in its folder and OpenCode a log each time it starts, `--version` included."""
    folders = [isolated_home / "codex", isolated_home / "claude", isolated_home / "data"]
    for name, folder in zip(("CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_DATA_HOME"), folders, strict=True):
        folder.mkdir()
        monkeypatch.setenv(name, str(folder))
    script = (  # writes where an agent would: the folder its variable names, or the one under the home
        "import os, pathlib\n"
        "home = pathlib.Path(os.environ['HOME'])\n"
        "for name, default in (('CODEX_HOME', '.codex'), ('CLAUDE_CONFIG_DIR', '.claude'),\n"
        "                      ('XDG_DATA_HOME', '.local/share'), ('XDG_STATE_HOME', '.local/state')):\n"
        "    folder = pathlib.Path(os.environ.get(name) or home / default)\n"
        "    folder.mkdir(parents=True, exist_ok=True)\n"
        "    (folder / 'written').write_text('x')\n"
        "print('agent 1.2.3')\n"
    )
    before = sorted(isolated_home.rglob("*"))

    assert run_version_command((sys.executable, "-c", script), timeout=30) == "agent 1.2.3"

    assert sorted(isolated_home.rglob("*")) == before
