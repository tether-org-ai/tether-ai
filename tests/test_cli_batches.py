"""The CLI with several sessions at once (FR-SES-16, SDD 8.9)."""

import json
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from tests.engine.test_snapshot import tree
from tether.cli import app as cli
from tether.cli.changes import ready_services
from tether.cli.world import refresh_index
from tether.domain.identity import session_key

runner = CliRunner()
NATIVE = (
    "dd7f4159-a88b-4efd-aa97-b13ae13160f9",
    "d7afa19a-b296-4261-aa15-53e5ff43b65e",
    "2cd4a07e-aabd-4749-a76c-ff895fd69b29",
)
KEYS = [session_key("claude", "claude:~/.claude", native) for native in NATIVE]


@pytest.fixture
def home(fixture_home: Callable[..., Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("TETHER_HOME", str(tmp_path / "tether-home"))
    monkeypatch.setenv("TETHER_ENABLE_WRITES", "1")
    return fixture_home("claude/2.1.339", "codex/0.177.4")


def files(home: Path) -> dict[object, object]:
    return {k: v for k, v in tree(home).items() if v[0] != "folder"}


def run(*words: str, given: str | None = None) -> tuple[int, str]:
    done = runner.invoke(cli, list(words), input=given)
    return done.exit_code, done.output


def sent() -> str:
    """Three sessions sent to Codex; the id of the batch."""
    services = ready_services()
    refresh_index(services)
    with services.index() as conn:
        target = conn.execute("SELECT id FROM profiles WHERE agent = 'codex'").fetchone()[0]
    batch = services.batches.prepare("transfer", {"sessions": KEYS, "target": target})
    services.batches.apply_now(batch.id)
    return batch.id


@pytest.mark.parametrize("name", ["whole", "last"])
def test_undo_takes_back_all_that_was_done_together(home: Path, name: str) -> None:
    before = files(home)
    batch = sent()
    asked = "last" if name == "last" else batch.lower()

    code, output = run("undo", asked, "--dry-run")
    assert (code, output.count("Send “")) == (0, 3)
    assert files(home) != before

    code, output = run("undo", asked, "--yes")
    assert code == 0, output
    assert "Undone: 3 of 3." in output
    assert files(home) == before
    assert run("undo", batch, "--yes")[0] == 1


def test_one_of_them_can_be_undone_alone_and_the_rest_later(home: Path) -> None:
    before = files(home)
    batch = sent()
    first: dict[str, Any] = json.loads(run("history", "--json")[1])["operations"][0]
    assert first["batch"] == batch

    assert run("undo", first["id"], "--yes")[0] == 0
    assert json.loads(run("undo", batch, "--yes", "--json")[1]) == {"undone": 2, "failed": []}
    assert files(home) == before


def test_delete_takes_several_keys_as_one_change(home: Path) -> None:
    before = files(home)
    code, output = run("delete", *(key[:10] for key in KEYS), "--yes")
    assert code == 0, output
    assert len(json.loads(run("history", "--json")[1])["operations"]) == 1
    # On macOS the fixtures keep the Linux Desktop folder too (conftest), and no adapter running there reads it.
    unread = ".config/Claude/" if sys.platform == "darwin" else None
    left = [str(path) for path in files(home) if unread is None or not str(path).startswith(unread)]
    assert not [path for path in left if any(native in path for native in NATIVE)]
    assert run("undo", "last", "--yes")[0] == 0
    assert files(home) == before


@pytest.mark.parametrize("command", ["transfer", "handoff"])
def test_several_are_sent_after_one_question_and_undone_together(home: Path, command: str) -> None:
    before = files(home)

    code, output = run(command, *KEYS, "--to", "codex", "--dry-run")
    assert code == 0, output
    assert "Dry run: nothing was changed." in output
    code, output = run(command, *KEYS, "--to", "codex", given="n\n")
    assert (code, "Cancelled. Nothing was changed." in output) == (1, True)
    assert files(home) == before

    code, output = run(command, *KEYS, "--to", "codex", given="y\n")
    assert code == 0, output
    assert "Done: 3 of 3. To undo all: tether undo " in output
    assert run("undo", "last", "--yes")[0] == 0
    assert files(home) == before


def test_one_that_cannot_go_is_named_and_the_exit_code_says_so(home: Path) -> None:
    services = ready_services()
    refresh_index(services)
    with services.index() as conn:
        codex = conn.execute(
            "SELECT s.key FROM sessions s JOIN profiles p ON p.id = s.profile_id WHERE p.agent = 'codex'"
        ).fetchone()[0]

    code, output = run("transfer", KEYS[0], codex, "--to", "codex", "--yes", "--json")

    items = json.loads(output)["batch"]["items"]
    assert code == 1
    assert [item["code"] for item in items] == [None, "UNSUPPORTED"]
    assert [item["operation_id"] is not None for item in items] == [True, False]


def test_what_is_said_about_one_session_is_refused_for_several(home: Path) -> None:
    before = files(home)
    for words in (
        ("transfer", *KEYS, "--to", "codex", "--title", "One name"),
        ("handoff", *KEYS, "--file"),
        ("handoff", *KEYS, "--print"),
        ("transfer", *KEYS, "--to", "codex", "--json"),
        ("export", *KEYS),
    ):
        assert run(*words)[0] == 2, words
    assert files(home) == before


def test_export_writes_a_zip_for_several_and_a_file_for_one(home: Path, tmp_path: Path) -> None:
    code, output = run("export", *KEYS, "-o", str(tmp_path / "all.zip"))
    assert code == 0, output
    assert "with 3 sessions" in output
    with zipfile.ZipFile(tmp_path / "all.zip") as archive:
        assert len(archive.namelist()) == 3
    assert (tmp_path / "all.zip").stat().st_mode & 0o777 == 0o600
    assert run("export", *KEYS, "-o", str(tmp_path / "all.zip"))[0] == 4

    assert run("export", KEYS[0], KEYS[0][:12], "-o", str(tmp_path / "one.md"))[0] == 0
    assert (tmp_path / "one.md").read_text() == run("export", KEYS[0])[1]
