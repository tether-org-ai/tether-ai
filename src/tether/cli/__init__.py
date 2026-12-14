"""Command-line interface (Typer).

The CLI calls the service layer in-process, so it works with or without a
running server (SDD section 12).
"""

import os
import platform
import sys
from pathlib import Path
from typing import Annotated

import typer

from tether import __version__

app = typer.Typer(
    name="tether",
    help="Tether.ai: see, search and manage your coding agents' sessions, MCP servers and skills.",
    no_args_is_help=True,
    add_completion=False,
)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"tether {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool | None,
        typer.Option("--version", "-V", help="Show the version and exit.", callback=_print_version, is_eager=True),
    ] = None,
) -> None:
    """Tether.ai command line."""


def data_dir() -> Path:
    """Tether.ai's own data folder: $TETHER_HOME or ~/.tether (SDD section 14)."""
    return Path(os.environ.get("TETHER_HOME", Path.home() / ".tether")).expanduser()


@app.command()
def doctor() -> None:
    """Show versions, paths and what Tether.ai can see on this machine."""
    rows = [
        ("Tether.ai", __version__),
        ("Python", f"{platform.python_version()} ({sys.executable})"),
        ("Platform", f"{platform.system()} {platform.release()} {platform.machine()}"),
        ("Data folder", str(data_dir())),
        ("Agents", "detection arrives with the adapters (implementation map, tier 4)"),
    ]
    width = max(len(name) for name, _ in rows)
    for name, value in rows:
        typer.echo(f"{name:<{width}}  {value}")
