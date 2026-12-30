"""`tether mcp sync` and `tether skills sync` (task 26.4): show the drift of the groups in config.toml, then fix it."""

import json
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tether.cli import app as cli
from tether.domain.sync import SyncGroup, SyncKind
from tether.infra import sync_store

runner = CliRunner()
SECRET = "sk-abcdefghijklmnop1234"  # gitleaks:allow
CLAUDE_JSON = json.dumps({"mcpServers": {"files": {"command": "npx", "args": ["-y", "files"], "env": {"K": SECRET}}}})
CODEX = '# c\nmodel = "x"  # d\n'
SKILL = "---\nname: review\ndescription: Review a change\n---\nLook.\n"


@pytest.fixture
def home(isolated_home: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for folder in (".claude/skills/review", ".codex"):
        (isolated_home / folder).mkdir(parents=True)
    (isolated_home / ".claude.json").write_text(CLAUDE_JSON)
    (isolated_home / ".claude" / "skills" / "review" / "SKILL.md").write_text(SKILL)
    (isolated_home / ".codex" / "config.toml").write_text(CODEX)
    monkeypatch.setenv("TETHER_ENABLE_WRITES", "1")
    return isolated_home


def group(home: Path, kind: SyncKind, item: str) -> None:
    places = ["claude:~/.claude", "codex:~/.codex"]
    made = SyncGroup(kind=kind, name="core", items=[item], profiles=places, source=places[0])
    sync_store.save(home / ".tether" / "config.toml", made)


def test_without_a_group_the_command_says_where_to_make_one(home: Path) -> None:
    result = runner.invoke(cli, ["mcp", "sync"])

    assert result.exit_code == 1
    assert "config.toml" in result.output


def test_an_unknown_group_is_said(home: Path) -> None:
    group(home, "mcp", "files")

    result = runner.invoke(cli, ["mcp", "sync", "other"])

    assert result.exit_code == 1
    assert "other" in result.output


def test_a_dry_run_shows_the_drift_and_changes_nothing(home: Path) -> None:
    group(home, "mcp", "files")

    result = runner.invoke(cli, ["mcp", "sync", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert "missing" in result.output
    assert "codex:~/.codex" in result.output
    assert SECRET not in result.output
    assert (home / ".codex" / "config.toml").read_text() == CODEX


def test_the_servers_are_fixed_then_in_sync_then_undone(home: Path) -> None:
    group(home, "mcp", "files")

    fixed = runner.invoke(cli, ["mcp", "sync", "core", "--yes"])
    again = runner.invoke(cli, ["mcp", "sync", "--yes"])

    assert fixed.exit_code == 0, fixed.output
    servers = tomllib.loads((home / ".codex" / "config.toml").read_text())["mcp_servers"]
    assert servers["files"]["env"] == {"K": SECRET}
    assert (again.exit_code, "In sync" in again.output) == (0, True), again.output
    assert runner.invoke(cli, ["undo", "last", "--yes"]).exit_code == 0
    assert (home / ".codex" / "config.toml").read_text() == CODEX


def test_the_skills_are_fixed_and_the_answer_can_be_read_by_a_program(home: Path) -> None:
    group(home, "skills", "review")

    dry = runner.invoke(cli, ["skills", "sync", "--dry-run", "--json"])
    fixed = runner.invoke(cli, ["skills", "sync", "--yes", "--json"])
    again = runner.invoke(cli, ["skills", "sync", "--json"])

    assert json.loads(dry.output)["groups"][0]["items"]["review"]["codex:~/.codex"]["state"] == "missing"
    assert json.loads(fixed.output)["applied"] is True
    assert (home / ".codex" / "skills" / "review" / "SKILL.md").read_text() == SKILL
    assert json.loads(again.output)["plan"] is None


def test_a_question_left_unanswered_changes_nothing(home: Path) -> None:
    group(home, "skills", "review")

    result = runner.invoke(cli, ["skills", "sync"], input="n\n")

    assert result.exit_code == 1
    assert not (home / ".codex" / "skills").exists()
