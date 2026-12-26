"""`tether share`: write a session to a `.tether` package (SDD 12.1, FR-SHR-01, FR-SHR-07).

The values that look like secrets are listed first and hidden by default; `--keep` leaves one in, by the id the list
shows. The package is for the person to hand over. Nothing is sent anywhere and no agent file changes."""

import os
from pathlib import Path
from typing import Annotated

import typer

from tether.cli.output import EXIT_CONFLICT, EXIT_ERROR, EXIT_USAGE, JsonOption, fail, print_json, resolve_key, warn
from tether.cli.sessions import NoScan
from tether.cli.world import world
from tether.index import listing
from tether.services import export, sharing
from tether.services.packages import PackageError
from tether.services.reader import SessionUnreadable


def share(
    key: Annotated[str, typer.Argument(help="A session key from `tether list`, or the start of one (6 or more).")],
    output: Annotated[
        Path, typer.Option("--output", "-o", help="The file to write, or a folder to put it in.")
    ] = Path(),
    by: Annotated[str | None, typer.Option("--by", help="The name to share it under.")] = None,
    note: Annotated[str | None, typer.Option("--note", help="A message for whoever opens it.")] = None,
    keep: Annotated[
        list[str] | None, typer.Option("--keep", help="Leave this value in (an id from the list; repeat it).")
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Replace the file if it already exists.")] = False,
    no_scan: NoScan = False,
    as_json: JsonOption = False,
) -> None:
    """Save a session as a `.tether` file to hand to someone. Values that look like secrets are hidden unless kept."""
    with world(scan=not no_scan) as (services, conn):
        full = resolve_key(conn, key)
        item = listing.get_listed(conn, full)
        if item is None:
            fail("That session is gone.")
        try:
            session = services.reader.read(item.meta)
        except SessionUnreadable as exc:
            fail(f"Cannot read this session: {exc}")
        cwd = Path(session.cwd) if session.cwd else None
        hits, values = sharing.find_secrets(session)
        unknown = [k for k in keep or [] if k not in values]
        if unknown:
            fail(f"No value of this session has the id {unknown[0]}. The ids are listed when it is shared.", EXIT_USAGE)
        hidden = [values[h.id] for h in hits if h.id not in (keep or [])]
        name = (
            (by or "").strip()
            or services.settings.sharing.display_name.strip()
            or sharing.git_user_name(cwd)
            or os.environ.get("USER", "someone")
        )
        repo = sharing.repo_info(cwd)
        try:
            package = sharing.build_package(session, shared_by=name, note=note, hide=hidden, repo=repo)
        except PackageError as error:
            fail(str(error), EXIT_ERROR)
    for hit in hits:
        state = "kept" if hit.id in (keep or []) else "hidden"
        warn(f"{state}: {hit.shown} ({hit.where}, {hit.occurrences} times)  id {hit.id}")
    target = output / export.file_name(session, full, "tether") if output.is_dir() else output
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if force else os.O_EXCL)
    try:
        fd = os.open(target, flags, 0o600)
    except FileExistsError:
        fail(f"{target} already exists. Use --force to replace it.", EXIT_CONFLICT)
    except OSError as exc:
        fail(f"Cannot write {target}: {exc.strerror or exc}", EXIT_ERROR)
    with os.fdopen(fd, "wb") as handle:
        handle.write(package.content)
    if as_json:
        print_json({"file": str(target), "manifest": package.manifest.model_dump(mode="json")})
    else:
        warn(f"Wrote {target}")
