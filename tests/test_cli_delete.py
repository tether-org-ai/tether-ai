"""`tether delete <key>`: the plan prompt, the trash and the way back (FR-SES-08, FR-SAFE-07)."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests.engine.test_snapshot import tree
from tether.cli import app as cli

runner = CliRunner()


@pytest.fixture
def home(fixture_home: Callable[..., Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("TETHER_HOME", str(tmp_path / "tether-home"))
    monkeypatch.setenv("TETHER_ENABLE_WRITES", "1")
    return fixture_home("claude/2.1.339")


def a_key() -> str:
    listing = json.loads(runner.invoke(cli, ["list", "--json"]).output)
    items = listing["items"] if isinstance(listing, dict) else listing
    return str(items[0]["key"])


def test_dry_run_shows_what_would_go_and_changes_nothing(home: Path) -> None:
    before = tree(home)

    result = runner.invoke(cli, ["delete", a_key(), "--dry-run"])

    assert result.exit_code == 0, result.output
    assert "Delete “" in result.output
    assert "Dry run: nothing was changed." in result.output
    assert tree(home) == before


def test_delete_asks_then_moves_the_session_and_undo_brings_it_back(home: Path) -> None:
    before = tree(home)

    result = runner.invoke(cli, ["delete", a_key()], input="y\n")

    assert result.exit_code == 0, result.output
    assert "To undo it: tether undo " in result.output
    assert tree(home) != before
    undone = runner.invoke(cli, ["undo", "last", "--yes"])
    assert undone.exit_code == 0, undone.output
    assert tree(home) == before


def test_delete_with_yes_and_json_prints_the_operation(home: Path) -> None:
    result = runner.invoke(cli, ["delete", a_key(), "--yes", "--json"])

    body = json.loads(result.output)
    assert (body["applied"], body["operation"]["kind"]) == (True, "delete")


def test_a_key_that_matches_nothing_exits_1_and_changes_nothing(home: Path) -> None:
    before = tree(home)

    result = runner.invoke(cli, ["delete", "abcdef", "--yes"])

    assert result.exit_code == 1
    assert tree(home) == before


def test_writes_that_are_off_exit_3(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TETHER_ENABLE_WRITES", "0")

    assert runner.invoke(cli, ["delete", "abcdef", "--yes"]).exit_code == 3


def test_rename_changes_the_title_and_undo_puts_it_back(home: Path) -> None:
    before = tree(home)
    key = a_key()

    renamed = runner.invoke(cli, ["rename", key, "A fresh name", "--yes"])

    assert renamed.exit_code == 0, renamed.output
    assert "A fresh name" in runner.invoke(cli, ["show", key]).output
    undone = runner.invoke(cli, ["undo", "last", "--yes"])
    assert undone.exit_code == 0, undone.output
    assert tree(home) == before


def test_rename_with_a_blank_name_is_refused_with_exit_3(home: Path) -> None:
    result = runner.invoke(cli, ["rename", a_key(), "   ", "--yes"])

    assert result.exit_code == 3
    assert "name" in result.output.lower()


def test_fork_dry_run_shows_the_new_session_and_changes_nothing(home: Path) -> None:
    before = tree(home)

    result = runner.invoke(cli, ["fork", a_key(), "--dry-run"])

    assert result.exit_code == 0, result.output
    assert "(fork)" in result.output
    assert tree(home) == before


def test_fork_adds_a_transcript_and_its_desktop_entry_and_undo_removes_both(home: Path) -> None:
    before = tree(home)

    result = runner.invoke(cli, ["fork", a_key(), "--title", "My copy", "--yes"])

    assert result.exit_code == 0, result.output
    after = tree(home)
    assert sorted(Path(p).suffix for p in set(after) - set(before)) == [".json", ".jsonl"]
    assert all(after[p] == before[p] for p in before)
    assert runner.invoke(cli, ["undo", "last", "--yes"]).exit_code == 0
    assert tree(home) == before


def test_fork_into_another_folder_takes_a_path_from_where_the_person_is(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (home / "clone").mkdir()
    monkeypatch.chdir(home)

    result = runner.invoke(cli, ["fork", a_key(), "--cwd", "clone", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert f"to {home / 'clone'}" in " ".join(result.output.split())

    missing = runner.invoke(cli, ["fork", a_key(), "--cwd", "not-there", "--dry-run"])
    assert missing.exit_code == 1
    assert "is not a folder on this computer" in " ".join(missing.output.split())


def test_fork_with_an_unknown_message_is_refused(home: Path) -> None:
    result = runner.invoke(cli, ["fork", a_key(), "--remove", "nope", "--yes"])

    assert result.exit_code == 3
    assert "nope" in result.output


def a_user_message_id(key: str) -> str:
    shown = json.loads(runner.invoke(cli, ["show", key, "--json"]).output)
    messages = shown.get("messages", shown) if isinstance(shown, dict) else shown
    return str(next(m["id"] for m in messages if m["role"] == "user" and any(b["type"] == "text" for b in m["blocks"])))


def test_edit_changes_the_words_and_undo_puts_them_back(home: Path) -> None:
    before = tree(home)
    key = a_key()

    result = runner.invoke(cli, ["edit", key, a_user_message_id(key), "New words", "--yes"])

    assert result.exit_code == 0, result.output
    assert tree(home) != before
    assert runner.invoke(cli, ["undo", "last", "--yes"]).exit_code == 0
    assert tree(home) == before


def test_edit_of_an_unknown_message_is_refused(home: Path) -> None:
    result = runner.invoke(cli, ["edit", a_key(), "nope", "x", "--yes"])

    assert result.exit_code == 1
