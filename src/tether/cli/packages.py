"""`tether open` and `tether import`: read a `.tether` package someone sent, then add it to an agent (SDD 12.1).

Opening checks the archive and unpacks it into Tether.ai's own inbox; nothing of an agent changes. Importing is a write
plan like any other: a preview, a snapshot, an undo."""

from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer

from tether.cli.output import EXIT_ERROR, JsonOption, fail, print_json, warn
from tether.cli.world import world
from tether.services import clones, packages
from tether.services.packages import PackageError


def open_package(
    file: Annotated[Path, typer.Argument(help="A .tether file someone sent you.")],
    as_json: JsonOption = False,
) -> None:
    """Check a package and say who shared it, from where and which repository it came from. Changes no agent file."""
    with world(scan=True) as (services, conn):
        try:
            opened = packages.open_package(file, services.data.inbox, max_mb=services.settings.sharing.max_package_mb)
        except PackageError as error:
            fail(str(error), EXIT_ERROR)
        manifest = opened.manifest
        found: list[clones.CloneState] = []
        if manifest.repo is not None:
            active: dict[Path, datetime | None] = {
                Path(row["cwd"]): None
                for row in conn.execute("SELECT DISTINCT cwd FROM sessions WHERE cwd IS NOT NULL AND cwd != ''")
            }
            candidates = clones.candidates(active, services.settings.sharing.project_roots)
            found = [clones.commit_state(c.path, manifest.repo) for c in clones.find_clones(manifest.repo, candidates)]
    if as_json:
        print_json({"manifest": manifest.model_dump(mode="json"), "clones": [c.model_dump(mode="json") for c in found]})
        return
    typer.echo(f"Package {manifest.package_id}")
    typer.echo(f"  Shared by {manifest.shared_by} on {manifest.shared_at:%Y-%m-%d %H:%M}")
    typer.echo(f"  From {manifest.source.agent}: {manifest.title or '(untitled)'}")
    typer.echo(f"  {manifest.counts.get('messages', 0)} messages, {manifest.redactions} values hidden by the sharer")
    if manifest.note:
        typer.echo(f"  Note: {manifest.note}")
    if manifest.repo:
        typer.echo(f"  Repository {manifest.repo.remote_key} at {manifest.repo.commit[:10]}")
    for clone in found:
        typer.echo(f"  Your clone {clone.path}: {clone.state}" + (f"\n    {clone.command}" if clone.command else ""))
    warn(f"Add it to an agent with: tether import {manifest.package_id} --to <profile> --cwd <folder>")
