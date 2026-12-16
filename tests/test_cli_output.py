import json
import sqlite3
from collections.abc import Iterator

import pytest
import typer
from pydantic import BaseModel

from tether.cli import output
from tether.cli.output import (
    EXIT_BLOCKED,
    EXIT_CONFLICT,
    EXIT_ERROR,
    EXIT_OK,
    EXIT_USAGE,
    fail,
    print_json,
    print_table,
    resolve_key,
    to_jsonable,
    unique_prefixes,
)


def test_the_exit_codes_are_the_documented_ones() -> None:
    assert (EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_BLOCKED, EXIT_CONFLICT) == (0, 1, 2, 3, 4)


def test_fail_writes_to_stderr_and_exits_with_the_code(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(typer.Exit) as stop:
        fail("nope", EXIT_BLOCKED)
    assert stop.value.exit_code == 3
    captured = capsys.readouterr()
    assert "nope" in captured.err
    assert captured.out == ""


class Row(BaseModel):
    name: str
    size: int


def test_json_output_turns_models_into_plain_data(capsys: pytest.CaptureFixture[str]) -> None:
    print_json({"rows": [Row(name="é", size=2)], "n": 1})
    assert json.loads(capsys.readouterr().out) == {"rows": [{"name": "é", "size": 2}], "n": 1}
    assert to_jsonable((Row(name="a", size=1),)) == [{"name": "a", "size": 1}]


def test_a_table_shows_every_cell_and_blanks_for_none(capsys: pytest.CaptureFixture[str]) -> None:
    print_table("Sessions", ["Key", "Title"], [("abcdef", "Hello"), ("123456", None)])
    out = capsys.readouterr().out
    assert "Sessions" in out
    assert "abcdef" in out
    assert "Hello" in out
    assert "None" not in out


def test_a_long_cell_is_folded_not_cut(capsys: pytest.CaptureFixture[str]) -> None:
    long = "word " * 80
    print_table(None, ["Text"], [(long,)])
    flat = " ".join(capsys.readouterr().out.replace("│", " ").split())
    assert flat.count("word") == 80


def test_prefixes_are_at_least_six_characters_and_grow_only_when_needed() -> None:
    keys = ["abcdef0123456789", "abcdef9999999999", "123456abcdef0000"]
    shown = unique_prefixes(keys)
    assert shown["123456abcdef0000"] == "123456"
    assert shown["abcdef0123456789"] == "abcdef0"
    assert shown["abcdef9999999999"] == "abcdef9"
    assert unique_prefixes([]) == {}
    assert unique_prefixes(["ab"]) == {"ab": "ab"}


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE sessions (key TEXT PRIMARY KEY, hidden INTEGER NOT NULL DEFAULT 0)")
    db.executemany(
        "INSERT INTO sessions (key, hidden) VALUES (?, ?)",
        [("abcdef0123456789", 0), ("abcdef9999999999", 0), ("123456abcdef0000", 0), ("fedcba0000000000", 1)],
    )
    yield db
    db.close()


def test_a_unique_prefix_gives_the_full_key(conn: sqlite3.Connection) -> None:
    assert resolve_key(conn, "123456") == "123456abcdef0000"
    assert resolve_key(conn, "ABCDEF0") == "abcdef0123456789", "case does not matter"
    assert resolve_key(conn, "  abcdef9  ") == "abcdef9999999999"
    assert resolve_key(conn, "abcdef0123456789") == "abcdef0123456789"


def test_a_prefix_that_is_too_short_or_not_hexadecimal_is_a_usage_error(conn: sqlite3.Connection) -> None:
    for bad in ("abcde", "", "12345g", "abc%ef", "abcdef!"):
        with pytest.raises(typer.Exit) as stop:
            resolve_key(conn, bad)
        assert stop.value.exit_code == EXIT_USAGE, bad


def test_an_unknown_or_ambiguous_prefix_is_an_error_that_says_which(
    conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(typer.Exit) as stop:
        resolve_key(conn, "aaaaaa")
    assert stop.value.exit_code == EXIT_ERROR
    with pytest.raises(typer.Exit) as stop:
        resolve_key(conn, "abcdef")
    assert stop.value.exit_code == EXIT_ERROR
    err = capsys.readouterr().err
    assert "more than one" in err
    assert "abcdef0123456789" in err
    assert "abcdef9999999999" in err


def test_a_hidden_session_cannot_be_reached_by_its_key(conn: sqlite3.Connection) -> None:
    with pytest.raises(typer.Exit):
        resolve_key(conn, "fedcba")


def test_the_module_exposes_the_json_option() -> None:
    assert output.JsonOption is not None


def test_text_from_an_agents_files_cannot_drive_the_terminal() -> None:
    hostile = "title\x1b]0;pwned\x07\x1b[2J line\nbreak\ttab ‮"
    shown = output.clean(hostile)
    assert "\x1b" not in shown
    assert "\x07" not in shown
    assert "‮" not in shown, "bidirectional overrides are shown as escapes too"
    assert "\\x1b" in shown
    assert "\n" not in shown
    assert output.clean("naïve café 日本") == "naïve café 日本", "ordinary text is untouched"
    assert len(output.clean("x" * 5000)) == output.MAX_MESSAGE_CHARS
    assert output.clean("x" * 5000).endswith("…")


def test_table_cells_are_literal_text_never_markup_or_escapes(capsys: pytest.CaptureFixture[str]) -> None:
    print_table(
        "[bold red]Title[/]",
        ["[link=https://evil.example]Name[/link]"],
        [("[red]x[/red] \x1b[2J [link=https://evil.example]y[/]",)],
    )
    out = capsys.readouterr().out
    assert "\x1b" not in out
    assert "[red]x[/red]" in out
    assert "[link=https://evil.example]y[/]" in out
    assert "[bold red]Title[/]" in out


def test_messages_on_stderr_are_cleaned(capsys: pytest.CaptureFixture[str]) -> None:
    output.warn("bad \x1b[31mred\x1b[0m")
    with pytest.raises(typer.Exit):
        fail("worse \x1b]0;x\x07")
    err = capsys.readouterr().err
    assert "\x1b[31m" not in err
    assert "\x07" not in err
    assert "bad" in err
