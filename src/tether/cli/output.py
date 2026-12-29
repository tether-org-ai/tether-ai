"""What every command shares: exit codes, `--json`, tables, and session keys that can be shortened (SDD 12.2).

Exit codes: 0 success, 1 error, 2 usage error, 3 blocked by a guard (live, read-only, untested version), 4 conflict
(a file changed, a name clash). Human output uses rich tables; `--json` prints the same facts as JSON on stdout, and
messages meant for the person (warnings, progress) go to stderr, so a pipe only ever gets data.
"""

import json
import re
import shutil
import sqlite3
import unicodedata
from collections.abc import Iterable, Sequence
from typing import Annotated, Any, NoReturn

import typer
from pydantic import BaseModel
from rich.console import Console
from rich.table import Table
from rich.text import Text

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_BLOCKED = 3
EXIT_CONFLICT = 4

MIN_PREFIX = 6
JsonOption = Annotated[bool, typer.Option("--json", help="Print machine-readable JSON instead of a table.")]
_HEX = re.compile(r"[0-9a-f]+")


MAX_MESSAGE_CHARS = 1000


def clean(value: object, limit: int = MAX_MESSAGE_CHARS, *, multiline: bool = False) -> str:
    """Text that came from an agent's files, safe to put on a terminal.

    Titles, paths and error messages are written by other programs and sometimes by other people (a shared session, a
    cloned repository). A raw escape sequence in one can move the cursor, rewrite earlier output or set the window
    title. Control characters are shown as visible escapes (`\\x1b`), line breaks and tabs become one space (with
    `multiline`, line breaks are kept and a tab is four spaces), and the text is cut at `limit` characters."""
    out: list[str] = []
    for char in str(value):
        if char == "\n" and multiline:
            out.append(char)
        elif char == "\t" and multiline:
            out.append("    ")
        elif char in "\n\r\t":
            out.append(" ")
        elif unicodedata.category(char)[0] == "C":
            out.append(f"\\x{ord(char):02x}" if ord(char) < 0x100 else f"\\u{ord(char):04x}")
        else:
            out.append(char)
    text = "".join(out)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def fail(message: str, code: int = EXIT_ERROR) -> NoReturn:
    """Print `message` on stderr and leave with `code`."""
    typer.secho(clean(message), fg=typer.colors.RED, err=True)
    raise typer.Exit(code)


def warn(message: str) -> None:
    typer.secho(clean(message), fg=typer.colors.YELLOW, err=True)


def to_jsonable(value: Any) -> Any:
    """Models, lists and dicts of models as plain JSON-ready data."""
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {k: to_jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [to_jsonable(v) for v in value]
    return value


def print_json(value: Any) -> None:
    typer.echo(json.dumps(to_jsonable(value), indent=2, ensure_ascii=False, default=str))


def console() -> Console:
    """A console as wide as the terminal (or 120 columns in a pipe), writing to stdout."""
    return Console(width=shutil.get_terminal_size((120, 24)).columns, highlight=False, soft_wrap=False)


def print_table(title: str | None, columns: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
    table = Table(title=Text(clean(title)) if title else None, title_justify="left", header_style="bold")
    for name in columns:
        table.add_column(Text(name), overflow="fold")
    for row in rows:
        # `Text` is literal: a cell such as "[red]x[/]" or "[link=...]" is data, never markup.
        table.add_row(*(Text("" if cell is None else clean(cell, 4000)) for cell in row))
    console().print(table)


def unique_prefixes(keys: Sequence[str], minimum: int = MIN_PREFIX) -> dict[str, str]:
    """The shortest prefix (at least `minimum` characters) that tells each key apart from the others shown with it."""
    out: dict[str, str] = {}
    for key in keys:
        length = minimum
        while length < len(key) and any(other != key and other.startswith(key[:length]) for other in keys):
            length += 1
        out[key] = key[:length]
    return out


Keys = Annotated[
    list[str], typer.Argument(help="Session keys from `tether list`, or the start of each (6 or more characters).")
]


def resolve_keys(conn: sqlite3.Connection, texts: list[str]) -> list[str]:
    """`resolve_key` for several, each session once."""
    return list(dict.fromkeys(resolve_key(conn, text) for text in texts))


def resolve_key(conn: sqlite3.Connection, text: str) -> str:
    """A full session key from a prefix of `MIN_PREFIX` or more characters. Exits 2 when the prefix is too short or
    not hexadecimal, and 1 when it matches no session or more than one."""
    prefix = text.strip().lower()
    if len(prefix) < MIN_PREFIX or not _HEX.fullmatch(prefix):
        fail(f"A session key is {MIN_PREFIX} or more hexadecimal characters; got {text!r}.", EXIT_USAGE)
    rows = conn.execute(
        "SELECT key FROM sessions WHERE hidden = 0 AND substr(key, 1, ?) = ? ORDER BY key LIMIT 6",
        (len(prefix), prefix),
    ).fetchall()
    if not rows:
        fail(f"No session starts with {prefix!r}.")
    if len(rows) > 1:
        shown = ", ".join(r["key"] for r in rows[:5]) + (", ..." if len(rows) > 5 else "")
        fail(f"{prefix!r} matches more than one session ({shown}). Give more characters.")
    return str(rows[0]["key"])
