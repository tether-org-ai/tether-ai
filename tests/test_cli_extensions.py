import json
import re
import shutil
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from tests.api.test_extensions import (
    ALL_SECRETS,
    DOCS,
    GITHUB_TOKEN,
    OTHER_TOKEN,
    edit_json,
    github,
)
from tether.adapters.claude.profiles import desktop_data_dir
from tether.cli import app

runner = CliRunner()


@pytest.fixture
def home(fixture_home: Callable[..., Path], tmp_path: Path) -> Path:
    """The fixture home with MCP servers in two config files (with secrets) and one skill copied into two projects."""
    root = fixture_home("claude/2.1.339")
    skill = next((root / ".claude" / "skills").iterdir())
    proj_a, proj_b = tmp_path / "proj-a", tmp_path / "proj-b"
    for project in (proj_a, proj_b):
        shutil.copytree(skill, project / ".claude" / "skills" / skill.name)
    only = proj_a / ".claude" / "skills" / "only-here"
    shutil.copytree(skill, only)
    (only / "SKILL.md").write_text(
        re.sub(r"^name: .*$", "name: only-here", (only / "SKILL.md").read_text(), flags=re.M)
    )
    (only / "note\x1b[2J.txt").write_text("x")

    def claude_json(data: dict[str, Any]) -> None:
        data["mcpServers"] = {"github": github(GITHUB_TOKEN), "docs": DOCS}
        data["projects"][str(proj_a)] = {}
        data["projects"][str(proj_b)] = {}

    edit_json(root / ".claude.json", claude_json)
    edit_json(
        desktop_data_dir(root) / "claude_desktop_config.json",
        lambda data: data.update(mcpServers={"github": github(OTHER_TOKEN), "docs": DOCS}),
    )
    return root


def run(*args: str) -> Any:
    return runner.invoke(app, list(args))


def listing(command: str) -> list[dict[str, Any]]:
    result = run(command, "list", "--json")
    assert result.exit_code == 0, result.output
    return json.loads(result.output)  # type: ignore[no-any-return]


def test_skills_list_has_a_row_per_folder(home: Path) -> None:
    rows = listing("skills")
    names = [r["name"] for r in rows]
    assert names == sorted(names, key=str.lower)
    assert "only-here" in names
    same = [n for n in names if names.count(n) > 1]
    assert same, "the copied skill appears once per folder it is in"
    assert {"key", "agent", "scope", "project", "path", "description", "agent_name"} <= set(rows[0])
    table = run("skills", "list").output
    assert "only-here" in table
    assert "Description" in table


def test_skills_list_filters(home: Path) -> None:
    assert [r["name"] for r in json.loads(run("skills", "list", "--project", "proj-a", "--json").output)] == [
        r["name"] for r in listing("skills") if r["project"] and "proj-a" in r["project"]
    ]
    assert json.loads(run("skills", "list", "--agent", "codex", "--json").output) == []
    assert "No skills found." in run("skills", "list", "--agent", "codex").output


def test_skills_show_by_a_unique_name_prints_the_files_and_skill_md(home: Path) -> None:
    result = run("skills", "show", "only-here")
    assert result.exit_code == 0, result.output
    out = result.output
    assert re.search(r"^Name\s+only-here$", out, flags=re.M)
    assert "Files" in out
    assert "SKILL.md" in out
    assert "name: only-here" in out
    assert "\x1b" not in out, "a file name with an escape sequence is shown as an escape"
    assert "\\x1b" in out


def test_skills_show_by_key_prefix_and_json(home: Path) -> None:
    row = next(r for r in listing("skills") if r["name"] == "only-here")
    detail = json.loads(run("skills", "show", row["key"][:7], "--json").output)
    assert detail["key"] == row["key"]
    assert detail["exists"] is True
    assert detail["skill_md"].startswith("---")
    assert any(e["path"] == "SKILL.md" for e in detail["tree"])


def test_a_skill_name_that_exists_in_several_places_lists_the_choices(home: Path) -> None:
    rows = listing("skills")
    name = next(n for n in {r["name"] for r in rows} if sum(r["name"] == n for r in rows) > 1)
    result = run("skills", "show", name)
    assert result.exit_code == 1
    assert "exists in" in result.output
    assert "Give a key" in result.output
    for row in (r for r in rows if r["name"] == name):
        assert row["key"][:6] in result.output


def test_an_unknown_skill_is_an_error(home: Path) -> None:
    result = run("skills", "show", "no-such-skill")
    assert result.exit_code == 1
    assert "No skill is named or keyed" in result.output
    assert run("skills", "show", "   ").exit_code == 2
    assert run("skills", "show", "%%%%%%").exit_code == 1, "SQL wildcards in a key are literal"


def test_mcp_list_shows_every_server_with_no_secret(home: Path) -> None:
    result = run("mcp", "list")
    assert result.exit_code == 0, result.output
    for needle in ("github", "docs", "Transport", "Config file"):
        assert needle in result.output
    for secret in ALL_SECRETS:
        assert secret not in result.output
    rows = json.loads(run("mcp", "list", "--json").output)
    assert len(rows) == 4, "two Desktop accounts share one config file: it is listed once"
    assert {r["name"] for r in rows} == {"github", "docs"}
    for secret in ALL_SECRETS:
        assert secret not in json.dumps(rows)


def test_mcp_show_masks_every_secret_in_every_form(home: Path) -> None:
    key = next(r["key"] for r in listing("mcp") if r["name"] == "docs")
    for form in ((), ("--json",)):
        result = run("mcp", "show", key[:6], *form)
        assert result.exit_code == 0, result.output
        for secret in ALL_SECRETS:
            assert secret not in result.output, form
        assert "••••" in result.output or "\\u2022" in result.output
    plain = run("mcp", "show", key[:6]).output
    assert "Transport" in plain
    assert "Headers" in plain
    assert "docs.example.com" in plain


def test_mcp_show_by_a_name_in_two_files_asks_for_a_key(home: Path) -> None:
    result = run("mcp", "show", "github")
    assert result.exit_code == 1
    assert "exists in 2 places" in result.output
    for secret in ALL_SECRETS:
        assert secret not in result.output


def test_mcp_has_no_way_to_print_a_secret(home: Path) -> None:
    assert run("mcp", "reveal", "x").exit_code == 2


def test_no_secret_reaches_the_index_the_cli_builds(home: Path) -> None:
    run("mcp", "list")
    index = (home / ".tether" / "index.db").read_bytes()
    for secret in ALL_SECRETS:
        assert secret.encode() not in index


def test_mcp_list_filters_by_agent_and_project(home: Path) -> None:
    assert json.loads(run("mcp", "list", "--agent", "codex", "--json").output) == []
    assert "No MCP servers found." in run("mcp", "list", "--agent", "codex").output
    all_rows = listing("mcp")
    project = next((r["project"] for r in all_rows if r["project"]), None)
    if project:
        only = json.loads(run("mcp", "list", "--project", Path(project).name, "--json").output)
        assert only
        assert all(r["project"] and Path(project).name in r["project"] for r in only)


def test_accounts_list_shows_the_profiles(home: Path) -> None:
    accounts = json.loads(run("accounts", "list", "--json").output)["accounts"]
    assert {a["kind"] for a in accounts} == {"config-dir", "desktop-account"}
    table = run("accounts", "list").output
    assert "claude:~/.claude" in table
    assert "user4@example.com" in table


def test_labelling_a_profile_saves_it_and_shows_it(home: Path) -> None:
    pid = "claude:~/.claude"
    result = run("accounts", "label", pid, "Work (Max)")
    assert result.exit_code == 0, result.output
    assert "labelled 'Work (Max)'" in result.output
    assert tomllib.loads((home / ".tether" / "config.toml").read_text())["labels"] == {pid: "Work (Max)"}
    accounts = json.loads(run("accounts", "list", "--json").output)["accounts"]
    assert next(a for a in accounts if a["id"] == pid)["label"] == "Work (Max)"
    changed = json.loads(run("accounts", "label", pid, "Second", "--json").stdout)
    assert changed["label"] == "Second"
    cleared = run("accounts", "label", pid, "--clear")
    assert cleared.exit_code == 0
    assert "label removed" in cleared.output
    assert "labels" not in tomllib.loads((home / ".tether" / "config.toml").read_text()) or not tomllib.loads(
        (home / ".tether" / "config.toml").read_text()
    ).get("labels")


def test_labelling_checks_its_arguments(home: Path) -> None:
    pid = "claude:~/.claude"
    assert run("accounts", "label", pid).exit_code == 2, "neither a label nor --clear"
    assert run("accounts", "label", pid, "x", "--clear").exit_code == 2, "both"
    assert run("accounts", "label", pid, "   ").exit_code == 2, "an empty label"
    assert run("accounts", "label", pid, "x" * 81).exit_code == 2
    unknown = run("accounts", "label", "claude:~/nowhere", "x")
    assert unknown.exit_code == 1
    assert "No profile has the id" in unknown.output
    assert not (home / ".tether" / "config.toml").exists(), "a refused change writes nothing"


def test_an_unwritable_config_file_is_an_error_not_a_traceback(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tether.infra import config_file

    def refuse(path: Path, profile_id: str, label: str | None) -> None:
        raise config_file.ConfigFileError("the config file is read-only")

    monkeypatch.setattr(config_file, "set_label", refuse)
    result = run("accounts", "label", "claude:~/.claude", "x")
    assert result.exit_code == 1
    assert "read-only" in result.output


def test_a_command_keeps_the_terminal_quiet_but_the_log_file_complete(home: Path) -> None:
    result = run("accounts", "label", "claude:~/.claude", "Quiet")
    assert result.exit_code == 0
    assert "profile_labelled" not in result.output, "an info line is not for the terminal"
    log = (home / ".tether" / "logs" / "tether.log").read_text(encoding="utf-8")
    assert "profile_labelled" in log


def test_json_on_stdout_is_never_mixed_with_messages(home: Path) -> None:
    result = run("accounts", "label", "claude:~/.claude", "Pipe", "--json")
    json.loads(result.stdout)
    assert result.stderr == "" or "profile_labelled" not in result.stderr
