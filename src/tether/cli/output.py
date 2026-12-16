"""What every command shares: exit codes, `--json`, tables, and session keys that can be shortened (SDD 12.2).

Exit codes: 0 success, 1 error, 2 usage error, 3 blocked by a guard (live, read-only, untested version), 4 conflict
(a file changed, a name clash). Human output uses rich tables; `--json` prints the same facts as JSON on stdout, and
messages meant for the person (warnings, progress) go to stderr, so a pipe only ever gets data.
"""

import json
import re
import shutil
import sqlite3
from collections.abc import Iterable, Sequence
from typing import Annotated, Any, NoReturn

import typer
from pydantic import BaseModel
from rich.console import Console
from rich.table import Table

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_BLOCKED = 3
EXIT_CONFLICT = 4

MIN_PREFIX = 6
JsonOption = Annotated[bool, typer.Option("--json", help="Print machine-readable JSON instead of a table.")]
_HEX = re.compile(r"[0-9a-f]+")


def fail(message: str, code: int = EXIT_ERROR) -> NoReturn:
    """Print `message` on stderr and leave with `code`."""
    typer.secho(message, fg=typer.colors.RED, err=True)
    raise typer.Exit(code)


def warn(message: str) -> None:
    typer.secho(message, fg=typer.colors.YELLOW, err=True)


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
    table = Table(title=title, title_justify="left", header_style="bold")
    for name in columns:
        table.add_column(name, overflow="fold")
    for row in rows:
        table.add_row(*("" if cell is None else str(cell) for cell in row))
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
