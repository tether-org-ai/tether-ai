"""`tether handoff`: a short brief instead of the whole conversation (FR-SES-12)."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests.engine.test_snapshot import tree
from tether.cli import app as cli
from tether.domain.identity import session_key

runner = CliRunner()
KEY = session_key("claude", "claude:~/.claude", "2cd4a07e-aabd-4749-a76c-ff895fd69b29")


@pytest.fixture
def home(fixture_home: Callable[..., Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("TETHER_HOME", str(tmp_path / "tether-home"))
    monkeypatch.setenv("TETHER_ENABLE_WRITES", "1")
    return fixture_home("claude/2.1.339", "codex/0.177.4")


def files(home: Path) -> dict[object, object]:
    return {k: v for k, v in tree(home).items() if v[0] != "folder"}


def run(*words: str, given: str | None = None) -> tuple[int, str]:
    done = runner.invoke(cli, ["handoff", *words], input=given)
    return done.exit_code, done.output


def test_print_shows_the_brief_and_writes_nothing_even_when_writes_are_off(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TETHER_ENABLE_WRITES", "0")
    before = tree(home)

    code, text = run(KEY[:10], "--print")

    assert code == 0, text
    assert text.startswith("# Handoff")
    assert "\n## Goal" in text
    assert json.loads(run(KEY, "--print", "--json")[1]) == {"text": text, "characters": len(text)}
    assert tree(home) == before


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_to_starts_a_new_session_and_says_how_to_go_on(home: Path, agent: str) -> None:
    before = files(home)

    code, dry = run(KEY, "--to", agent, "--dry-run")
    assert code == 0, dry
    assert "Dry run: nothing was changed." in dry
    assert files(home) == before

    code, output = run(KEY, "--to", agent, "--yes")
    assert code == 0, output
    assert "To go on from here:" in output
    assert f" && {agent} " in output
    assert files(home) != before
    assert runner.invoke(cli, ["undo", "last", "--yes"]).exit_code == 0
    assert files(home) == before


def test_file_writes_the_text_the_person_gave_in_the_folder_they_are_in(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = home / "project"
    project.mkdir()
    monkeypatch.chdir(project)
    Path("mine.md").write_text("From a file")

    code, output = run(KEY, "--file", "--cwd", ".", "--brief", "mine.md", "--yes")
    assert code == 0, output
    assert (project / "HANDOFF.md").read_text() == "From a file\n"
    assert "To go on" not in output, "no agent was named"

    code, output = run(KEY, "--file", "--cwd", ".", "--to", "codex", "--brief", "-", "--yes", "--json", given="Typed")
    assert code == 0, output
    assert json.loads(output)["next_command"].startswith(f"cd {project} && codex 'Read HANDOFF.md")
    assert (project / "HANDOFF.md").read_text() == "Typed\n"


@pytest.mark.parametrize(
    ("words", "code", "said"),
    [
        ((), 2, "Say where the brief goes"),
        (("--print", "--file"), 2, "--print only prints"),
        (("--to", "codex", "--brief", "not-there.md"), 2, "cannot be read"),
        (("--to", "nobody"), 2, "No profile or agent"),
        (("--file", "--cwd", "/not/there", "--yes"), 1, "is not a folder"),
    ],
)
def test_what_cannot_be_done_says_so(home: Path, words: tuple[str, ...], code: int, said: str) -> None:
    before = files(home)
    got, output = run(KEY, *words)
    assert (got, said in " ".join(output.split())) == (code, True), output
    assert files(home) == before
