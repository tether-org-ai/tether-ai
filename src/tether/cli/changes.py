"""`tether history` and `tether undo`, and the one way every writing command shows a plan and asks (SDD 12.2).

A command that changes agent files builds a plan and passes it to `run_plan`. That prints the plan, stops at
`--dry-run`, asks unless `--yes`, writes through the engine and tells how to undo. Exit codes: 3 when a guard stopped
it (the agent is running, read-only mode, writes switched off), 4 when a file changed since the plan was made.
"""

from pathlib import Path
from typing import Annotated

import typer

from tether import __version__
from tether.api.plans import operation_out, plan_out
from tether.cli.output import (
    EXIT_BLOCKED,
    EXIT_CONFLICT,
    EXIT_ERROR,
    EXIT_USAGE,
    JsonOption,
    clean,
    fail,
    print_json,
    print_table,
    warn,
)
from tether.cli.world import open_services
from tether.domain.operations import Operation, WritePlan
from tether.engine.engine import WriteFailed, shown_size
from tether.engine.guards import PlanRefused
from tether.infra import history_db
from tether.services.container import Services

CONFLICT_CODES = {"HASH_CONFLICT"}
FAILED_CODES = {"NOT_FOUND", "UNSUPPORTED", "PACKAGE_INVALID", "FOLDER_NOT_FOUND", "INTERNAL_ERROR", "VERIFY_FAILED"}

Yes = Annotated[bool, typer.Option("--yes", "-y", help="Don't ask; apply it.")]
DryRun = Annotated[bool, typer.Option("--dry-run", help="Show what would change and stop.")]


def typed_path(text: str) -> str:
    """A folder as a person types it in a shell: `.` and `../api` count from where they are."""
    return text if text.startswith(("~", "/")) else str(Path.cwd() / text)


def ready_services() -> Services:
    """The services, with history.db at the current schema."""
    services = open_services()
    history_db.migrate(services.data.history_db, __version__)
    return services


def exit_code_for(code: str) -> int:
    if code in CONFLICT_CODES:
        return EXIT_CONFLICT
    return EXIT_ERROR if code in FAILED_CODES else EXIT_BLOCKED


def refused(error: PlanRefused, services: Services) -> None:
    lines = [str(error), *(f"  {services.settings.shown(path)}" for path in error.paths)]
    fail("\n".join(lines), exit_code_for(error.code))


def require_writes(services: Services) -> None:
    """Stop a command that changes files while writes are off or the server is read-only."""
    if services.settings.read_only:
        fail("Tether.ai is in read-only mode (TETHER_READ_ONLY), so it makes no changes.", EXIT_BLOCKED)
    if not services.settings.enable_writes:
        fail("Changing agent files is switched off here. Remove TETHER_ENABLE_WRITES=0 to allow it.", EXIT_BLOCKED)


def show_plan(plan: WritePlan, services: Services) -> None:
    typer.echo(clean(plan.title))
    out = plan_out(plan, services.settings)
    print_table(None, ["Change", "File", "What"], [(i.change, i.path, i.summary) for i in out.preview])
    if out.snapshot_bytes:
        typer.echo(f"The copy for undo takes {shown_size(out.snapshot_bytes)}.")
    for caution in out.cautions:
        warn(f"Check first: {caution}")
    for note in out.warnings:
        warn(f"Note: {note}")


def run_plan(
    services: Services,
    plan: WritePlan,
    *,
    yes: bool,
    dry_run: bool,
    as_json: bool,
    extra: dict[str, object] | None = None,
) -> Operation | None:
    """Show `plan`, then apply it unless `--dry-run` or the person says no. Returns the operation, or None. `extra` is
    added to the JSON document."""
    require_writes(services)
    if as_json and not (yes or dry_run):
        fail("--json needs --yes or --dry-run, because a question cannot be answered in a pipe.", EXIT_USAGE)
    try:
        services.writes.check(plan)
    except PlanRefused as error:
        refused(error, services)
    if as_json:
        if dry_run:
            print_json({**(extra or {}), "plan": plan_out(plan, services.settings), "applied": False})
            return None
    else:
        show_plan(plan, services)
    if dry_run:
        typer.echo("Dry run: nothing was changed.")
        return None
    if not yes and not typer.confirm("Apply this change?", default=False):
        typer.echo("Cancelled. Nothing was changed.")
        raise typer.Exit(EXIT_ERROR)
    try:
        operation = services.writes.apply_now(plan)
    except PlanRefused as error:
        refused(error, services)
    except WriteFailed as error:
        fail(f"{error} Everything was put back as it was.", EXIT_ERROR)
    go_on = services.settings.shown_text(plan.next_command) if plan.next_command else None
    if as_json:
        done = {"operation": operation_out(operation, True, services.settings), "applied": True}
        print_json({**(extra or {}), **done, **({} if go_on is None else {"next_command": go_on})})
    else:
        typer.echo(f"Done. To undo it: tether undo {operation.id}")
        if go_on is not None:
            typer.echo(f"To go on from here:\n\n  {clean(go_on, len(go_on) * 8)}\n")
    return operation


def history(
    limit: Annotated[int, typer.Option(help="How many changes to show.")] = 20, as_json: JsonOption = False
) -> None:
    """The changes Tether.ai made to your agents' files, newest first."""
    services = ready_services()
    changes = services.writes.history(max(1, min(limit, 200)), 0)
    if as_json:
        print_json({"operations": [operation_out(op, undoable, services.settings) for op, undoable in changes]})
        return
    if not changes:
        typer.echo("No changes yet.")
        return
    print_table(
        None,
        ["Id", "When", "Status", "Change"],
        [(op.id, op.started_at.astimezone().strftime("%Y-%m-%d %H:%M"), op.status, op.plan.title) for op, _ in changes],
    )


def _undo_batch(services: Services, batch: str, *, force: bool, yes: bool, dry_run: bool, as_json: bool) -> None:
    """Undo what one command did to several sessions. What cannot be undone is named, and the rest goes on."""
    changes = services.batches.changes(batch)
    if as_json and dry_run:
        print_json({"undo": [{"id": op_id, "title": title} for op_id, title in changes], "applied": False})
        return
    if not as_json:
        typer.echo(f"Undo {len(changes)} changes that were made together:")
        print_table(None, ["Id", "Change"], changes)
    if dry_run:
        typer.echo("Dry run: nothing was changed.")
        return
    if not yes and not typer.confirm("Undo these changes?", default=False):
        typer.echo("Cancelled. Nothing was changed.")
        raise typer.Exit(EXIT_ERROR)
    undone = services.batches.undo_now(batch, force=force)
    if as_json:
        print_json({"undone": undone.done, "failed": [{"title": t, "problem": why} for t, why in undone.failed]})
    else:
        typer.echo(f"Undone: {undone.done} of {len(changes)}.")
        for title, why in undone.failed:
            warn(f"Still there: {clean(title)}. {clean(why)}")
    if undone.failed:
        raise typer.Exit(EXIT_ERROR)


def undo(
    change: Annotated[
        str,
        typer.Argument(
            help="An id from `tether history`, the start of one, or `last`. The id of a batch undoes all of it."
        ),
    ],
    force: Annotated[
        bool, typer.Option("--force", help="Undo although files changed since; they are put back.")
    ] = False,
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
) -> None:
    """Put back what a change altered."""
    services = ready_services()
    require_writes(services)
    if as_json and not (yes or dry_run):
        fail("--json needs --yes or --dry-run, because a question cannot be answered in a pipe.", EXIT_USAGE)
    try:
        found, op_id = services.writes.find_change(change)
        if found is None:
            return _undo_batch(services, op_id, force=force, yes=yes, dry_run=dry_run, as_json=as_json)
        original = services.writes.check_undo(op_id, force=force)
    except PlanRefused as error:
        refused(error, services)
    paths = [services.settings.shown(item.path) for item in original.plan.preview]
    if as_json and dry_run:
        print_json({"undo": operation_out(original, True, services.settings), "applied": False})
        return
    if not as_json:
        typer.echo(f"Undo: {clean(original.plan.title)}")
        print_table(None, ["Put back"], [(path,) for path in paths])
    if dry_run:
        typer.echo("Dry run: nothing was changed.")
        return
    if not yes and not typer.confirm("Undo this change?", default=False):
        typer.echo("Cancelled. Nothing was changed.")
        raise typer.Exit(EXIT_ERROR)
    try:
        done = services.writes.undo_now(op_id, force=force)
    except PlanRefused as error:
        refused(error, services)
    except WriteFailed as error:
        fail(f"{error} Everything was put back as it was.", EXIT_ERROR)
    if as_json:
        print_json({"operation": operation_out(done, True, services.settings), "applied": True})
    else:
        typer.echo("Done. It is back as it was.")
