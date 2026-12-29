"""Tether.ai opens only the agents' own folders and files in the home folder.

The sample Compose file mounts the whole home folder read-only, so the container can see `~/.ssh` and the rest. That is
safe only while the app never looks there. This test plants files where people keep secrets, runs the commands that
read the agents, and fails if any of them is opened or listed."""

import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from tether.cli import app, inspect

runner = CliRunner()

PLANTED = {
    ".ssh": "id_ed25519",
    ".aws": "credentials",
    ".gnupg": "private-keys.gpg",
    ".config/gh": "hosts.yml",
    ".config/Other": "data.json",
    ".local/share/keyrings": "login.keyring",
    "Documents": "notes.txt",
}
PLANTED_FILES = {".bash_history", ".netrc", ".npmrc"}
READS = ("open", "os.listdir", "os.scandir")


@pytest.fixture
def home_with_secrets(fixture_home: Callable[..., Path]) -> Path:
    home = fixture_home("claude/2.1.339", "codex/0.177.4", "opencode/2.5.1")
    for folder, name in PLANTED.items():
        (home / folder).mkdir(parents=True, exist_ok=True)
        (home / folder / name).write_text("secret")
    for name in PLANTED_FILES:
        (home / name).write_text("secret")
    return home


@pytest.fixture
def reads() -> Iterator[list[str]]:
    """Every path the process opens or lists while the test runs."""
    seen: list[str] = []
    active = True

    def hook(event: str, args: tuple[Any, ...]) -> None:
        if active and event in READS and args and isinstance(args[0], str | bytes | os.PathLike):
            seen.append(os.fsdecode(args[0]))

    sys.addaudithook(hook)
    try:
        yield seen
    finally:
        active = False  # an audit hook cannot be removed; this one now does nothing


def test_the_commands_that_read_the_agents_never_touch_the_rest_of_the_home_folder(
    home_with_secrets: Path, reads: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(inspect, "server_running", lambda settings: False)
    secret_folders = {str(home_with_secrets / folder) for folder in PLANTED}
    secret_files = {str(home_with_secrets / name) for name in PLANTED_FILES}

    for command in (["doctor"], ["init"], ["list", "--all"], ["search", "hello"]):
        result = runner.invoke(app, command)
        assert result.exit_code == 0, (command, result.output)

    mine = [p for p in reads if p.startswith(str(home_with_secrets))]
    assert mine, "the commands read nothing: the check proves nothing"
    touched = [p for p in mine if p in secret_files or any(p == f or p.startswith(f + os.sep) for f in secret_folders)]
    assert touched == []


def test_the_check_itself_sees_a_read_of_a_secret(home_with_secrets: Path, reads: list[str]) -> None:
    secret = home_with_secrets / ".ssh" / "id_ed25519"
    secret.read_text()
    list((home_with_secrets / ".aws").iterdir())
    assert str(secret) in reads
    assert str(home_with_secrets / ".aws") in reads
