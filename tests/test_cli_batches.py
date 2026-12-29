"""The CLI with several sessions at once (FR-SES-16, SDD 8.9)."""

import json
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
