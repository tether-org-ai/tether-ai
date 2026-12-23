import json
import stat
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import typer
from typer.testing import CliRunner

from tether.api.search import run_search
from tether.cli import app
from tether.cli import sessions as cli_sessions
from tether.index import listing
from tether.index.query import Query
from tether.infra.settings import load_settings
from tether.services import export as export_service
from tether.services.container import build_services

runner = CliRunner()


@pytest.fixture(autouse=True)
def home(fixture_home: Callable[..., Path]) -> Path:
    return fixture_home("claude/2.1.339")


def run(*args: str) -> Any:
    return runner.invoke(app, list(args))


def listed() -> list[dict[str, Any]]:
    result = run("list", "--json", "--all")
    assert result.exit_code == 0, result.output
    return json.loads(result.output)["items"]  # type: ignore[no-any-return]


def test_list_shows_the_same_sessions_as_the_api_in_the_same_order() -> None:
    items = listed()
    assert len(items) == 5
    stamps = [i["updated_at"] for i in items]
    assert stamps == sorted(stamps, reverse=True)
    with build_services(load_settings()).index() as conn:
        api_keys = [i.meta.key for i in listing.list_sessions(conn, Query()).items]
    assert [i["key"] for i in items] == api_keys


def test_list_human_output_has_short_keys_and_no_markup() -> None:
    result = run("list")
    assert result.exit_code == 0
    first = listed()[0]
    assert first["key"][:6] in result.output
    assert first["key"] not in result.output, "the table shows the short form"
    assert "Key" in result.output
    assert "Msgs" in result.output
    assert "Claude" in result.output


def test_list_limit_says_how_many_more_there_are() -> None:
    result = runner.invoke(app, ["list", "--limit", "2", "--json"])
    body = json.loads(result.output)
    assert (len(body["items"]), body["total"], body["more"]) == (2, 5, True)
    assert "Showing 2 of 5" in run("list", "-n", "2").output


def test_list_all_pages_through_everything() -> None:
    assert len(json.loads(run("list", "--all", "--json").output)["items"]) == 5


def test_list_leaves_archived_sessions_out_unless_asked() -> None:
    assert not any(i["archived"] for i in listed())
    items = json.loads(run("list", "--archived", "--all", "--json").output)["items"]
    assert (len(items), sum(i["archived"] for i in items)) == (6, 1)


def test_list_filters_match_the_web_apps(monkeypatch: pytest.MonkeyPatch) -> None:
    assert len(json.loads(run("list", "--agent", "claude", "--json").output)["items"]) == 5
    assert json.loads(run("list", "--agent", "codex", "--json").output)["items"] == []
    assert len(json.loads(run("list", "--account", "user4@example.com", "--json").output)["items"]) == 2
    assert json.loads(run("list", "--account", "nobody", "--json").output)["total"] == 0
    assert len(json.loads(run("list", "--model", "opus", "--json").output)["items"]) >= 1
    one = listed()[0]
    project = one["cwd"].rsplit("/", 1)[-1]
    found = json.loads(run("list", "--project", project, "--json").output)["items"]
    assert one["key"] in [i["key"] for i in found]
    assert json.loads(run("list", "--since", "2099-01-01", "--json").output)["items"] == []
    assert len(json.loads(run("list", "--before", "2099-01-01", "--json").output)["items"]) == 5
    assert json.loads(run("list", "--before", "2000-01-01", "--json").output)["items"] == []


def test_list_sort_and_direction() -> None:
    by_size = json.loads(run("list", "--sort", "size", "--json").output)["items"]
    sizes = [i["size_bytes"] for i in by_size]
    assert sizes == sorted(sizes, reverse=True)
    oldest = json.loads(run("list", "--asc", "--json").output)["items"]
    assert [i["key"] for i in oldest] == [i["key"] for i in reversed(listed())]


def test_list_with_no_match_says_so_on_stderr_and_exits_zero() -> None:
    result = runner.invoke(app, ["list", "--agent", "nobody"])
    assert result.exit_code == 0
    assert "No sessions match." in result.output


def test_a_bad_day_is_a_usage_error() -> None:
    for option in ("--since", "--before"):
        result = run("list", option, "yesterday")
        assert result.exit_code == 2
        assert option in result.output


def test_days_can_be_relative() -> None:
    today = date(2026, 12, 16)
    assert cli_sessions.parse_day("7d", today=today) == date(2026, 12, 9)
    assert cli_sessions.parse_day("2w", today=today) == date(2026, 12, 2)
    assert cli_sessions.parse_day("3M", today=today) == date(2026, 9, 17)
    assert cli_sessions.parse_day("2026-03-01", today=today) == date(2026, 3, 1)
    with pytest.raises(typer.Exit):
        cli_sessions.parse_day("2026-13-01", today=today)


def test_project_names_are_short() -> None:
    assert cli_sessions.project_name("/home/u/code/app") == "…/code/app"
    assert cli_sessions.project_name("/app") == "/app"
    assert cli_sessions.project_name(None) == ""
    assert cli_sessions.project_name("C:\\Users\\u\\code\\app") == "…/code/app"


def test_search_gives_what_the_api_gives() -> None:
    cli = json.loads(run("search", "e", "--json").output)
    with build_services(load_settings()).index() as conn:
        api = run_search(conn, "e").model_dump(mode="json")
    assert cli == api
    assert cli["total"] == 6


def test_search_shows_the_snippet_with_the_session_and_says_when_there_is_more() -> None:
    result = run("search", "e", "--limit", "2")
    assert result.exit_code == 0
    assert "Showing 2 of 6 sessions" in result.output, "search finds the archived one too"
    first = json.loads(run("search", "e", "--json", "--limit", "2").output)["results"][0]
    assert first["session"]["key"][:6] in result.output
    assert first["session"]["agent_name"] in result.output


def test_search_with_no_result_and_with_an_ignored_filter() -> None:
    result = run("search", "zzzzqqqq")
    assert result.exit_code == 0
    assert "Nothing found." in result.output
    bad = run("search", "e after:notadate")
    assert bad.exit_code == 0
    assert "Ignored:" in bad.output


def test_show_prints_where_a_session_lives_how_to_resume_it_and_what_was_said() -> None:
    key = listed()[0]["key"]
    result = run("show", key[:7])
    assert result.exit_code == 0, result.output
    out = result.output
    assert f"Key          {key}" in out
    assert "Resume with  claude --resume " in out
    assert "(transcript)" in out
    assert "### User" in out


def test_show_can_leave_the_conversation_out() -> None:
    result = run("show", listed()[0]["key"][:6], "--no-messages")
    assert result.exit_code == 0
    assert "### User" not in result.output
    assert "Resume with" in result.output


def test_show_json_has_the_detail_and_the_active_path() -> None:
    item = listed()[0]
    body = json.loads(run("show", item["key"][:6], "--json").output)
    assert body["session"]["key"] == item["key"]
    assert body["session"]["resume_command"].startswith("claude --resume ")
    assert body["total_messages"] == len(body["messages"]) > 0
    assert set(body["messages"][0]) >= {"id", "role", "blocks", "other_branches"}
    assert "raw" not in body["messages"][0], "the agent's own record is never printed"
    assert json.loads(run("show", item["key"][:6], "--json", "--no-messages").output)["messages"] is None


def test_show_does_not_let_a_session_drive_the_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    from tether.domain.uir import UIRSession

    real = export_service.to_markdown

    def hostile(session: UIRSession) -> str:
        return str(real(session)) + "\n\x1b]0;pwned\x07\x1b[2Jtail"

    monkeypatch.setattr(export_service, "to_markdown", hostile)
    result = run("show", listed()[0]["key"][:6])
    assert "\x1b" not in result.output
    assert "\x07" not in result.output
    assert "\\x1b" in result.output


def test_a_bad_prefix_is_a_usage_error_and_an_unknown_one_an_error() -> None:
    for command in ("show", "export"):
        assert run(command, "abc").exit_code == 2
        assert run(command, "ffffff").exit_code == 1


def test_a_session_that_cannot_be_read_is_an_error_not_a_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    from tether.services.reader import SessionReader, SessionUnreadable

    def broken(self: SessionReader, meta: Any) -> Any:
        raise SessionUnreadable("the file is gone")

    monkeypatch.setattr(SessionReader, "read", broken)
    key = listed()[0]["key"][:6]
    result = run("export", key)
    assert result.exit_code == 1
    assert "the file is gone" in result.output
    assert run("show", key, "--json").exit_code == 1
    soft = run("show", key)
    assert soft.exit_code == 0, "the header still shows when the conversation cannot be read"
    assert "Cannot read the conversation" in soft.output


def test_export_markdown_goes_to_stdout_unchanged() -> None:
    result = run("export", listed()[0]["key"][:6])
    assert result.exit_code == 0
    assert result.output.startswith("# ")
    assert "### User" in result.output


def test_export_uir_is_json_that_reads_back() -> None:
    from tether.domain.uir import UIRSession

    result = run("export", listed()[0]["key"][:6], "--format", "uir")
    assert result.exit_code == 0
    session = UIRSession.model_validate_json(result.output)
    assert session.messages


def test_export_to_a_file_is_private_and_will_not_overwrite(tmp_path: Path) -> None:
    key = listed()[0]["key"][:6]
    target = tmp_path / "out.md"
    result = run("export", key, "-o", str(target))
    assert result.exit_code == 0
    assert target.read_text(encoding="utf-8").startswith("# ")
    assert stat.S_IMODE(target.stat().st_mode) == 0o600, "a transcript is private to its owner"
    again = run("export", key, "-o", str(target))
    assert again.exit_code == 4
    assert "--force" in again.output
    assert run("export", key, "-o", str(target), "--force").exit_code == 0


def test_export_into_a_folder_picks_a_safe_name(tmp_path: Path) -> None:
    key = listed()[0]["key"]
    result = run("export", key[:6], "-f", "uir", "-o", str(tmp_path))
    assert result.exit_code == 0
    [written] = list(tmp_path.iterdir())
    assert written.name.endswith(f"-{key[:6]}.uir.json")
    assert "/" not in written.name


def test_export_to_a_folder_that_does_not_exist_is_an_error(tmp_path: Path) -> None:
    result = run("export", listed()[0]["key"][:6], "-o", str(tmp_path / "missing" / "x.md"))
    assert result.exit_code == 1
    assert "Cannot write" in result.output


def test_no_scan_uses_the_index_as_it_is() -> None:
    assert run("index", "rebuild").exit_code == 0
    first = listed()
    assert json.loads(run("list", "--no-scan", "--json", "--all").output)["items"] == first


def test_the_home_folder_is_the_hosts_in_a_container(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", "/srv")
    monkeypatch.setenv("TETHER_HOME_MAP", "/home/me=/host-home")
    assert cli_sessions.short_home("/srv/work") == "/srv/work"
    assert cli_sessions.short_home("/home/me/work") == "~/work"
