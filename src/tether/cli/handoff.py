"""`tether handoff`: a short brief instead of the whole conversation (FR-SES-12, SDD 9.3)."""

import sys
from pathlib import Path
from typing import Annotated

import typer

from tether.cli.changes import DryRun, Yes, ready_services, refused, require_writes, typed_path
from tether.cli.extension_writes import build_and_run, profile_for
from tether.cli.output import EXIT_USAGE, JsonOption, clean, fail, print_json, resolve_key
from tether.cli.sessions import NoScan
from tether.cli.world import refresh_index
from tether.engine.guards import PlanRefused
from tether.services import handoff_plans
from tether.services.writes import WriteContext


def _read_brief(source: str) -> str:
    if source == "-":
        return sys.stdin.read()
    try:
        return Path(source).expanduser().read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        fail(f"{source} cannot be read: {error}", EXIT_USAGE)


def handoff(
    key: Annotated[str, typer.Argument(help="A session key from `tether list`, or the start of one (6 or more).")],
    to: Annotated[
        str | None,
        typer.Option("--to", help="Start a new session in this agent, or profile id. The same agent is fine."),
    ] = None,
    file: Annotated[bool, typer.Option("--file", help="Write HANDOFF.md in the project folder instead.")] = False,
    show: Annotated[bool, typer.Option("--print", help="Print the brief and write nothing.")] = False,
    brief: Annotated[
        str | None, typer.Option("--brief", help="A file with your own text for the brief; - reads standard input.")
    ] = None,
    cwd: Annotated[str | None, typer.Option("--cwd", help="The project folder; the session's own by default.")] = None,
    title: Annotated[str | None, typer.Option("--title", help="A title for the new session.")] = None,
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
    no_scan: NoScan = False,
) -> None:
    """Hand a session over with a short brief: the goal, the last requests, the files, the commands and the last error.

    The brief is made by rules on this computer. Nothing is sent anywhere, and the session stays as it is."""
    if show and (to or file or brief):
        fail("--print only prints the brief. Leave out --to, --file and --brief.", EXIT_USAGE)
    if not (show or to or file):
        fail("Say where the brief goes: --to <agent>, --file, or --print.", EXIT_USAGE)
    services = ready_services()
    if not show:
        require_writes(services)
    if not no_scan:
        refresh_index(services)
    with services.index() as conn:
        full = resolve_key(conn, key)
    if show:
        try:
            text = handoff_plans.brief_of(services, WriteContext(services).session(full))
        except PlanRefused as error:
            refused(error, services)
        if as_json:
            print_json({"text": text, "characters": len(text)})
        else:
            typer.echo(clean(text, len(text) * 8, multiline=True) if sys.stdout.isatty() else text, nl=False)
        return
    params: dict[str, object] = {"session": full, "output": "file" if file else "session"}
    if to:
        params["target"] = profile_for(services, to, "config-dir")
    if brief is not None:
        params["text"] = _read_brief(brief)
    if cwd:
        params["cwd"] = typed_path(cwd)
    if title:
        params["title"] = title
    build_and_run(services, "handoff", params, yes, dry_run, as_json)
