"""`tether delete`, `rename`, `fork` and `edit`: the session commands that change files (SDD 12.1). Each builds a
plan and hands it to `run_plan`, so the preview, the question, `--dry-run` and `--json` work the same everywhere."""

from typing import Annotated

import typer

from tether.cli.changes import DryRun, Yes, ready_services, refused, require_writes, run_plan, typed_path
from tether.cli.output import JsonOption, resolve_key
from tether.cli.world import refresh_index
from tether.engine.guards import PlanRefused


def delete(
    key: Annotated[str, typer.Argument(help="A session key from `tether list`, or the start of one (6 or more).")],
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
) -> None:
    """Move a session to the trash. `tether undo` brings it back for 30 days."""
    services = ready_services()
    require_writes(services)
    refresh_index(services)
    with services.index() as conn:
        full = resolve_key(conn, key)
    try:
        plan = services.writes.build("delete", {"session": full})
    except PlanRefused as error:
        refused(error, services)
    run_plan(services, plan, yes=yes, dry_run=dry_run, as_json=as_json)


def rename(
    key: Annotated[str, typer.Argument(help="A session key from `tether list`, or the start of one (6 or more).")],
    title: Annotated[str, typer.Argument(help="The new name.")],
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
) -> None:
    """Give a session a new name. `tether undo` puts the old one back."""
    services = ready_services()
    require_writes(services)
    refresh_index(services)
    with services.index() as conn:
        full = resolve_key(conn, key)
    try:
        plan = services.writes.build("rename", {"session": full, "title": title})
    except PlanRefused as error:
        refused(error, services)
    run_plan(services, plan, yes=yes, dry_run=dry_run, as_json=as_json)


def fork(
    key: Annotated[str, typer.Argument(help="A session key from `tether list`, or the start of one (6 or more).")],
    remove: Annotated[
        list[str] | None, typer.Option("--remove", help="A message id to leave out (repeat it). Its tool calls go too.")
    ] = None,
    trim_output: Annotated[
        list[str] | None, typer.Option("--trim-output", help="A tool call id whose output is shortened (repeat it).")
    ] = None,
    title: Annotated[str | None, typer.Option("--title", help="The new session's name.")] = None,
    cwd: Annotated[
        str | None, typer.Option("--cwd", help="Another project folder for the copy; its paths are rewritten.")
    ] = None,
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
) -> None:
    """Save a copy of a session as a new one, optionally in another project folder, without some messages or with
    shorter tool outputs.

    The original is not changed. `tether undo` removes the copy.
    """
    services = ready_services()
    require_writes(services)
    refresh_index(services)
    with services.index() as conn:
        full = resolve_key(conn, key)
    params: dict[str, object] = {"session": full, "remove": remove or [], "trim_outputs": trim_output or []}
    if title is not None:
        params["title"] = title
    if cwd is not None:
        params["cwd"] = typed_path(cwd)
    try:
        plan = services.writes.build("fork", params)
    except PlanRefused as error:
        refused(error, services)
    run_plan(services, plan, yes=yes, dry_run=dry_run, as_json=as_json)


def edit(
    key: Annotated[str, typer.Argument(help="A session key from `tether list`, or the start of one (6 or more).")],
    message: Annotated[str, typer.Argument(help="The message id, as `tether show <key> --json` prints it.")],
    text: Annotated[str, typer.Argument(help="The new words.")],
    block: Annotated[int, typer.Option("--block", help="Which text block of the message, counted from 0.")] = 0,
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
) -> None:
    """Change the words of one message. `tether undo` puts the old words back."""
    services = ready_services()
    require_writes(services)
    refresh_index(services)
    with services.index() as conn:
        full = resolve_key(conn, key)
    try:
        plan = services.writes.build("edit", {"session": full, "message": message, "text": text, "block": block})
    except PlanRefused as error:
        refused(error, services)
    run_plan(services, plan, yes=yes, dry_run=dry_run, as_json=as_json)
