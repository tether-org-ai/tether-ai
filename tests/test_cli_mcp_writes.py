"""`tether mcp copy|delete|disable|edit` over a home with a Claude and a Codex profile."""

import json
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tether.cli import app as cli

runner = CliRunner()
SECRET = "sk-abcdefghijklmnop1234"  # gitleaks:allow
CLAUDE_JSON = (
    json.dumps(
        {
            "mcpServers": {
                "files": {
                    "type": "stdio",
                    "command": "npx",
                    "args": ["-y", "files"],
                    "env": {"API_KEY": SECRET},
                },
                "remote": {"type": "http", "url": "https://mcp.example.com/x"},
            }
        },
        indent=2,
    )
    + "\n"
)
CODEX = '# c\nmodel = "x"  # d\n\n[mcp_servers.old]\ncommand = "old"\n'


@pytest.fixture
def home(isolated_home: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (isolated_home / ".claude").mkdir(parents=True)
    (isolated_home / ".claude.json").write_text(CLAUDE_JSON)
    (isolated_home / ".codex").mkdir()
    (isolated_home / ".codex" / "config.toml").write_text(CODEX)
    monkeypatch.setenv("TETHER_ENABLE_WRITES", "1")
    return isolated_home


def tree(home: Path) -> dict[str, str]:
    """The agents' config files, which is all these commands may change."""
    names = [".claude.json", ".codex/config.toml"]
    return {name: (home / name).read_text() for name in names}


def test_copy_dry_run_masks_the_secret_and_changes_nothing(home: Path) -> None:
    before = tree(home)

    result = runner.invoke(cli, ["mcp", "copy", "files", "--to", "codex", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert "files" in result.output
    assert SECRET not in result.output
    assert tree(home) == before


def test_copy_then_undo_restores_the_codex_file(home: Path) -> None:
    before = tree(home)

    result = runner.invoke(cli, ["mcp", "copy", "files", "--to", "codex", "--yes"])

    assert result.exit_code == 0, result.output
    text = (home / ".codex" / "config.toml").read_text()
    assert tomllib.loads(text)["mcp_servers"]["files"]["command"] == "npx"
    assert "# c" in text
    assert runner.invoke(cli, ["undo", "last", "--yes"]).exit_code == 0
    assert tree(home) == before


def test_copying_a_remote_server_to_codex_is_refused_with_the_reason(home: Path) -> None:
    result = runner.invoke(cli, ["mcp", "copy", "remote", "--to", "codex", "--yes"])

    assert result.exit_code == 1
    assert "cannot run it" in result.output


def test_delete_and_disable(home: Path) -> None:
    off = runner.invoke(cli, ["mcp", "disable", "old", "--yes"])
    assert off.exit_code == 0, off.output
    assert tomllib.loads((home / ".codex" / "config.toml").read_text())["mcp_servers"]["old"]["enabled"] is False

    gone = runner.invoke(cli, ["mcp", "delete", "files", "--yes"])
    assert gone.exit_code == 0, gone.output
    assert "files" not in json.loads((home / ".claude.json").read_text())["mcpServers"]


def test_edit_changes_only_the_keys_given(home: Path) -> None:
    result = runner.invoke(cli, ["mcp", "edit", "files", "--server", '{"args": ["-y", "files2"]}', "--yes"])

    assert result.exit_code == 0, result.output
    saved = json.loads((home / ".claude.json").read_text())["mcpServers"]["files"]
    assert saved["args"] == ["-y", "files2"]
    assert saved["env"] == {"API_KEY": SECRET}


def test_edit_with_bad_json_is_a_usage_error(home: Path) -> None:
    assert runner.invoke(cli, ["mcp", "edit", "files", "--server", "{nope", "--yes"]).exit_code == 2


def test_skills_copy_and_delete(home: Path) -> None:
    skill = home / ".claude" / "skills" / "review"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: review\ndescription: d\nallowed-tools: Read\n---\nbody\n")

    dry = runner.invoke(cli, ["skills", "copy", "review", "--to", "codex", "--dry-run"])
    assert dry.exit_code == 0, dry.output
    assert "does not read `allowed-tools`" in dry.output
    assert not (home / ".codex" / "skills").exists()

    done = runner.invoke(cli, ["skills", "copy", "review", "--to", "codex", "--link", "--yes"])
    assert done.exit_code == 0, done.output
    assert (home / ".codex" / "skills" / "review").is_symlink()

    gone = runner.invoke(cli, ["skills", "delete", "review", "--yes"])
    assert gone.exit_code == 1  # the name is in two places now: it must be told which


def agent_files(home: Path) -> list[Path]:
    """Every file the agents own: all but Tether.ai's own data folder."""
    return sorted(p for p in home.rglob("*") if p.is_file() and ".tether" not in p.parts)


def test_accounts_copy_dry_run_shows_the_plan_and_changes_nothing(
    fixture_home: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    home = fixture_home("claude/2.1.339")
    monkeypatch.setenv("TETHER_ENABLE_WRITES", "1")
    from tether.domain.identity import session_key

    key = session_key("claude", "claude:~/.claude", "2cd4a07e-aabd-4749-a76c-ff895fd69b29")
    before = agent_files(home)

    dry = runner.invoke(
        cli,
        [
            "accounts",
            "copy",
            key,
            "--to",
            "claude:desktop/77ab51ba-70a8-410f-a2c8-16c10b538c7d/a8ffa4fc-fb02-4909-a4a7-f924de796c64",
            "--dry-run",
        ],
    )

    assert dry.exit_code == 0, dry.output
    assert "separate session" in dry.output
    assert agent_files(home) == before


def test_share_writes_a_package(fixture_home: Callable[..., Path]) -> None:
    import io
    import zipfile

    from tether.domain.identity import session_key

    home = fixture_home("claude/2.1.339")
    key = session_key("claude", "claude:~/.claude", "2cd4a07e-aabd-4749-a76c-ff895fd69b29")
    out = home / "out.tether"

    done = runner.invoke(cli, ["share", key, "-o", str(out), "--by", "Dana", "--note", "look at this"])

    assert done.exit_code == 0, done.output
    with zipfile.ZipFile(io.BytesIO(out.read_bytes())) as archive:
        assert archive.namelist()[0] == "manifest.json"
        assert '"shared_by": "Dana"' in archive.read("manifest.json").decode()
    again = runner.invoke(cli, ["share", key, "-o", str(out)])
    assert again.exit_code == 4


def test_share_counts_the_text_to_hide_and_asks_before_it_writes(fixture_home: Callable[..., Path]) -> None:
    import zipfile

    from tether.domain.identity import session_key

    home = fixture_home("claude/2.1.339")
    native = "2cd4a07e-aabd-4749-a76c-ff895fd69b29"
    transcript = next(home.rglob(f"{native}.jsonl"))
    record = json.loads(next(line for line in transcript.read_text().splitlines() if '"type":"user"' in line))
    record |= {"uuid": "planted-1", "message": {"role": "user", "content": "it is hunter22-a and hunter22-b"}}
    with transcript.open("a") as handle:
        handle.write(json.dumps(record) + "\n")
    key = session_key("claude", "claude:~/.claude", native)
    out, texts = home / "out.tether", home / "texts.txt"
    texts.write_text("hunter22-b\n\n  not in there  \n")
    command = ["share", key, "-o", str(out), "--hide", "hunter22-a", "--hide-from", str(texts)]

    said_no = runner.invoke(cli, command, input="n\n")

    assert said_no.exit_code == 1, said_no.output
    assert not out.exists()
    assert "hunter22-a" not in said_no.output, "a terminal may be recorded"
    assert "••••22-a: 1 in the conversation" in said_no.output
    assert "••••here: not found" in said_no.output

    done = runner.invoke(cli, [*command, "--yes"])

    assert done.exit_code == 0, done.output
    with zipfile.ZipFile(out) as archive:
        packed = archive.read("session.uir.json").decode()
        assert json.loads(archive.read("manifest.json"))["redactions"] == 2
    assert "it is [hidden by sharer] and [hidden by sharer]" in packed
    assert "hunter22" not in packed
    title = max(json.loads(zipfile.ZipFile(out).read("manifest.json"))["title"].split(), key=len)
    folder = home / "packages"
    folder.mkdir()
    named = runner.invoke(cli, ["share", key, "-o", str(folder), "--hide", title, "--yes"])
    assert named.exit_code == 0, named.output
    assert [title.lower() in p.name for p in folder.iterdir()] == [False]
    for wrong in (["--hide", "ab"], ["--hide-from", str(home / "nope.txt")], ["--hide", "abc", "--json"]):
        assert runner.invoke(cli, ["share", key, "-o", str(home / "x.tether"), *wrong]).exit_code == 2


def test_open_then_import_adds_the_session_and_shows_who_shared_it(
    fixture_home: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TETHER_ENABLE_WRITES", "1")
    from tether.domain.identity import session_key

    home = fixture_home("claude/2.1.339")
    key = session_key("claude", "claude:~/.claude", "2cd4a07e-aabd-4749-a76c-ff895fd69b29")
    out = home / "shared.tether"
    assert runner.invoke(cli, ["share", key, "-o", str(out), "--by", "Dana"]).exit_code == 0

    opened = runner.invoke(cli, ["open", str(out)])

    assert opened.exit_code == 0, opened.output
    assert "Shared by Dana" in opened.output
    package = next(line for line in opened.output.splitlines() if line.startswith("Package ")).split()[1]
    (home / "mine").mkdir()
    dry = runner.invoke(cli, ["import", package, "--to", "claude", "--cwd", str(home / "mine"), "--dry-run"])
    assert dry.exit_code == 0, dry.output
    lost = runner.invoke(cli, ["import", package, "--to", "claude", "--cwd", str(home / "not-there"), "--dry-run"])
    assert lost.exit_code == 1
    assert "is not a folder on this computer" in " ".join(lost.output.split())
    assert "Dry run: nothing was changed." in dry.output
    assert runner.invoke(cli, ["open", str(home / "missing.tether")]).exit_code == 1


def test_a_session_that_would_lose_messages_is_not_shared_and_a_damaged_package_is_not_imported(
    fixture_home: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from tether.domain.identity import session_key
    from tether.domain.uir_rules import Problem

    monkeypatch.setenv("TETHER_ENABLE_WRITES", "1")
    home = fixture_home("claude/2.1.339")
    key = session_key("claude", "claude:~/.claude", "2cd4a07e-aabd-4749-a76c-ff895fd69b29")
    out, other = home / "shared.tether", home / "other.tether"
    assert runner.invoke(cli, ["share", key, "-o", str(out), "--by", "Dana"]).exit_code == 0
    package = runner.invoke(cli, ["open", str(out)]).output.split()[1]
    damage = [Problem("m", "duplicate message id")]
    monkeypatch.setattr("tether.services.sharing.broken_links", lambda session: damage)
    monkeypatch.setattr("tether.services.import_plans.broken_links", lambda session: damage)

    shared = runner.invoke(cli, ["share", key, "-o", str(other)])
    added = runner.invoke(cli, ["import", package, "--to", "claude", "--cwd", "/work/mine", "--dry-run"])

    assert shared.exit_code == 1
    assert "cannot be shared" in shared.output
    assert not other.exists()
    assert added.exit_code == 1
    assert "This package is damaged" in added.output


def test_open_shows_a_package_note_with_escape_codes_as_visible_text(fixture_home: Callable[..., Path]) -> None:
    from tether.domain.identity import session_key

    home = fixture_home("claude/2.1.339")
    key = session_key("claude", "claude:~/.claude", "2cd4a07e-aabd-4749-a76c-ff895fd69b29")
    out = home / "evil.tether"
    note = "hello \x1b]0;pwned\x07 \x1b[2J"
    assert runner.invoke(cli, ["share", key, "-o", str(out), "--by", "Dana\x1b[31m", "--note", note]).exit_code == 0

    opened = runner.invoke(cli, ["open", str(out)])

    assert opened.exit_code == 0, opened.output
    assert "\x1b" not in opened.output
    assert "\\x1b" in opened.output


def test_transfer_sends_a_claude_session_to_codex_and_says_what_it_left_out(
    fixture_home: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from tether.domain.identity import session_key

    monkeypatch.setenv("TETHER_ENABLE_WRITES", "1")
    home = fixture_home("claude/2.1.339", "codex/0.177.4")
    key = session_key("claude", "claude:~/.claude", "2cd4a07e-aabd-4749-a76c-ff895fd69b29")

    dry = runner.invoke(cli, ["transfer", key, "--to", "codex", "--dry-run"])

    assert dry.exit_code == 0, dry.output
    assert "Dry run: nothing was changed." in dry.output
    assert not list((home / ".codex" / "sessions").rglob("*from-claude*"))
    same = runner.invoke(cli, ["transfer", key, "--to", "claude", "--dry-run"])
    assert same.exit_code == 1
    assert "fork" in same.output


def test_transfer_takes_the_id_of_a_desktop_account(
    fixture_home: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TETHER_ENABLE_WRITES", "1")
    fixture_home("claude/2.1.339", "codex/0.177.4")
    listed = json.loads(runner.invoke(cli, ["list", "--all", "--json"]).output)["items"]
    key = next(s["key"] for s in listed if s["agent"] == "codex")
    accounts = json.loads(runner.invoke(cli, ["accounts", "list", "--json"]).output)
    rows = accounts if isinstance(accounts, list) else accounts["accounts"]
    account = next(a["id"] for a in rows if a["kind"] == "desktop-account")

    dry = runner.invoke(cli, ["transfer", key, "--to", account, "--dry-run"])

    assert dry.exit_code == 0, dry.output
    assert "Dry run: nothing was changed." in dry.output
    unknown = runner.invoke(cli, ["transfer", key, "--to", "claude:desktop/nope", "--dry-run"])
    assert "No profile or agent is called" in unknown.output
