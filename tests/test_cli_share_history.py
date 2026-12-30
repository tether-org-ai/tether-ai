"""`tether accounts share-history` (task 27.6): Claude Code profiles come to share one history."""

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tether.cli import app as cli

runner = CliRunner()
FIRST = "11111111-1111-4111-8111-111111111111"
SECOND = "22222222-2222-4222-8222-222222222222"


@pytest.fixture
def home(isolated_home: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name, session in ((".claude", FIRST), (".claude-work", SECOND)):
        project = isolated_home / name / "projects" / "-home-me-code"
        project.mkdir(parents=True)
        record = {
            "type": "user",
            "uuid": "u1",
            "sessionId": session,
            "cwd": "/home/me/code",
            "timestamp": "2026-12-01T10:00:00Z",
            "message": {"role": "user", "content": "Hello"},
        }
        transcript = project / f"{session}.jsonl"
        transcript.write_text(json.dumps(record) + "\n")
        os.utime(transcript, (1_798_000_000, 1_798_000_000))
        (isolated_home / name / "settings.json").write_text("{}\n")
    monkeypatch.setenv("TETHER_ENABLE_WRITES", "1")
    return isolated_home


def share(*args: str) -> tuple[int, str]:
    result = runner.invoke(cli, ["accounts", "share-history", *args])
    return result.exit_code, result.output


def test_two_profiles_named_by_their_folders_share_one_history_and_undo(home: Path) -> None:
    code, said = share(".claude", "claude:~/.claude-work", "--yes")

    assert code == 0, said
    assert "undo" in said.lower()
    assert (home / ".claude" / "projects").resolve() == (home / ".claude-shared" / "projects").resolve()
    assert (home / ".claude-work" / "projects" / "-home-me-code" / f"{FIRST}.jsonl").is_file()

    assert runner.invoke(cli, ["undo", "last", "--yes"]).exit_code == 0
    assert not (home / ".claude" / "projects").is_symlink()
    assert (home / ".claude-work" / "projects" / "-home-me-code" / f"{SECOND}.jsonl").is_file()
    assert not (home / ".claude-shared").exists()


def test_a_dry_run_shows_what_would_move_and_changes_nothing(home: Path) -> None:
    code, said = share(str(home / ".claude"), "~/.claude-work", "--shared", "~/history", "--dry-run")

    assert code == 0, said
    assert "projects" in said
    assert "history" in said
    assert not (home / "history").exists()
    assert not (home / ".claude" / "projects").is_symlink()


def test_an_unknown_profile_is_said(home: Path) -> None:
    code, said = share(".claude", ".claude-nothing", "--yes")

    assert code == 2
    assert ".claude-nothing" in said


def test_one_profile_is_not_enough(home: Path) -> None:
    code, said = share(".claude", "--yes")

    assert code != 0
    assert "two" in said
    assert not (home / ".claude-shared").exists()
