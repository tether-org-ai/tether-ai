"""`tether transfer` and `tether handoff` with several sessions (FR-SES-16, SDD 8.9): one table for all, one question,
and what became of each. `tether undo <batch>` takes back all of them."""

from collections.abc import Mapping

import typer

from tether.api.batches import batch_out
from tether.cli.changes import refused, require_writes
from tether.cli.output import EXIT_ERROR, EXIT_USAGE, clean, fail, print_json, print_table, warn
from tether.engine.engine import shown_size
from tether.engine.guards import PlanRefused
from tether.services.batches import Batch, Item
from tether.services.container import Services


def only_for_one(count: int, options: Mapping[str, object]) -> None:
    """Refuse the options that say something about one session when several are named."""
    given = [name for name, value in options.items() if value]
    if count > 1 and given:
        fail(f"{', '.join(given)} is for one session. Leave it out, or name one session.", EXIT_USAGE)


def run_batch(
    services: Services, kind: str, keys: list[str], target: str, *, yes: bool, dry_run: bool, as_json: bool
) -> None:
    """Show what happens to each session, then do it unless `--dry-run` or the person says no."""
    require_writes(services)
    if as_json and not (yes or dry_run):
        fail("--json needs --yes or --dry-run, because a question cannot be answered in a pipe.", EXIT_USAGE)
    try:
        batch = services.batches.prepare(kind, {"sessions": keys, "target": target})
    except PlanRefused as error:
        refused(error, services)
    if not as_json:
        _show(batch, services)
    if dry_run:
        if as_json:
            print_json({"batch": batch_out(batch, services.settings), "applied": False})
        else:
            typer.echo("Dry run: nothing was changed.")
        return
    question = f"Go on with {_sessions(len(batch.ready))}?"
    if batch.ready and not yes and not typer.confirm(question, default=False):
        typer.echo("Cancelled. Nothing was changed.")
        raise typer.Exit(EXIT_ERROR)
    try:
        services.batches.apply_now(batch.id)
    except PlanRefused as error:
        refused(error, services)
    done = [item for item in batch.items if item.operation_id]
    if as_json:
        print_json({"batch": batch_out(batch, services.settings), "applied": True})
    else:
        _tell(batch, done, services)
    if len(done) < len(batch.items):
        raise typer.Exit(EXIT_ERROR)


def _sessions(count: int) -> str:
    return "one session" if count == 1 else f"{count} sessions"


def _show(batch: Batch, services: Services) -> None:
    verb = "Send" if batch.kind == "transfer" else "Hand over"
    print_table(
        None,
        ["Session", "What"],
        [(item.title, f"Left out: {_shown(item, services)}" if item.problem else verb) for item in batch.items],
    )
    if size := sum(item.snapshot_bytes for item in batch.ready):
        typer.echo(f"The copies for undo take {shown_size(size)}.")
    for item in batch.ready:
        for caution in item.cautions:
            warn(f"Check first, {clean(item.title)}: {clean(caution)}")
    same = dict.fromkeys(note for item in batch.ready for note in item.warnings)
    for note in same:
        warn(f"Note: {clean(note)}")


def _tell(batch: Batch, done: list[Item], services: Services) -> None:
    typer.echo(f"Done: {len(done)} of {len(batch.items)}." + (f" To undo all: tether undo {batch.id}" if done else ""))
    for item in batch.items:
        if item.problem:
            warn(f"Not done, {clean(item.title)}: {_shown(item, services)}")
        elif item.next_command:
            command = services.settings.shown_text(item.next_command)
            typer.echo(f"\nTo go on with {clean(item.title)}:\n\n  {clean(command, len(command) * 8)}")


def _shown(item: Item, services: Services) -> str:
    return clean(services.settings.shown_text(item.problem or ""), 1_000)
