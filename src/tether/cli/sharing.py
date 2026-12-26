"""`tether share`: write a session to a `.tether` package (SDD 12.1, FR-SHR-01, FR-SHR-07).

`--hide TEXT` replaces a text everywhere in the package. How often each was found is shown first, and the file is only
written after a yes. The package is for the person to hand over. Nothing is sent anywhere and no agent file changes."""

import os
import sys
from pathlib import Path
from typing import Annotated

import typer
from pydantic import TypeAdapter, ValidationError

from tether.cli.output import EXIT_CONFLICT, EXIT_ERROR, EXIT_USAGE, JsonOption, fail, print_json, resolve_key, warn
from tether.cli.sessions import NoScan
from tether.cli.world import world
from tether.domain.extensions import mask_secret
from tether.domain.sharing import MAX_HIDDEN_TEXTS, HiddenText, TextCount
from tether.index import listing
from tether.services import export, sharing
from tether.services.packages import PackageError
from tether.services.reader import SessionUnreadable

_TEXTS = TypeAdapter(list[HiddenText])


def _texts(typed: list[str], source: str | None) -> list[str]:
    """The texts to hide: the ones given, and the lines of the file (`-` reads them from the standard input)."""
    lines: list[str] = []
    if source is not None:
        try:
            lines = (sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")).splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            fail(f"Cannot read {source}: {getattr(exc, 'strerror', None) or 'it is not text'}", EXIT_USAGE)
    try:
        texts = _TEXTS.validate_python([*typed, *(line for line in lines if line.strip())])
    except ValidationError:
        fail("A text to hide has 3 to 10,000 characters.", EXIT_USAGE)
    texts = list(dict.fromkeys(texts))
    if len(texts) > MAX_HIDDEN_TEXTS:
        fail(f"At most {MAX_HIDDEN_TEXTS} texts can be hidden at once.", EXIT_USAGE)
    return texts


def _said(count: TextCount) -> str:
    if not count.conversation and not count.records:
        found = "not found, so nothing is hidden for it. Capitals and spaces count"
    else:
        found = f"{count.conversation} in the conversation, {count.records} in the data behind it"
    return f"{found}. It stays in {count.left} ids, names, numbers or pictures" if count.left else found


def share(
    key: Annotated[str, typer.Argument(help="A session key from `tether list`, or the start of one (6 or more).")],
    output: Annotated[
        Path, typer.Option("--output", "-o", help="The file to write, or a folder to put it in.")
    ] = Path(),
    by: Annotated[str | None, typer.Option("--by", help="The name to share it under.")] = None,
    note: Annotated[str | None, typer.Option("--note", help="A message for whoever opens it.")] = None,
    hide: Annotated[
        list[str] | None, typer.Option("--hide", help="A text to hide wherever it is in the session (repeat it).")
    ] = None,
    hide_from: Annotated[
        str | None,
        typer.Option("--hide-from", help="A file with one text to hide on each line; - reads the standard input."),
    ] = None,
    yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Don't ask; hide what was found and write the file.")
    ] = False,
    force: Annotated[bool, typer.Option("--force", help="Replace the file if it already exists.")] = False,
    no_scan: NoScan = False,
    as_json: JsonOption = False,
) -> None:
    """Save a session as a `.tether` file to hand to someone. Nothing in it is hidden but the text you give."""
    texts = _texts(hide or [], hide_from)
    if texts and as_json and not yes:
        fail("--json with text to hide needs --yes, because a question cannot be answered in a pipe.", EXIT_USAGE)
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
        name = (
            (by or "").strip()
            or services.settings.sharing.display_name.strip()
            or sharing.git_user_name(cwd)
            or os.environ.get("USER", "someone")
        )
        repo = sharing.repo_info(cwd)
        for text, count in zip(texts, sharing.count_texts(session, texts, repo) if texts else [], strict=True):
            warn(f"{mask_secret(text)}: {_said(count)}")
        if texts and not yes and not typer.confirm("Proceed?", default=False, err=True):
            warn("Cancelled. No file was written.")
            raise typer.Exit(EXIT_ERROR)
        try:
            package = sharing.build_package(session, shared_by=name, note=note, hide=texts, repo=repo)
        except PackageError as error:
            fail(str(error), EXIT_ERROR)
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
