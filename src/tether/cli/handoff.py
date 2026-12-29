"""`tether handoff`: a short brief instead of the whole conversation (FR-SES-12, SDD 9.3).

`--model` lets a model write the brief. What would be sent, and where, is shown first, and each time a question is asked
that `--yes` does not answer: that one is about the files, and this is about text that leaves the computer."""

import sys
from pathlib import Path
from typing import Annotated

import typer

from tether.cli.batches import only_for_one, run_batch
from tether.cli.changes import DryRun, Yes, ready_services, refused, require_writes, typed_path
from tether.cli.extension_writes import build_and_run, profile_for
from tether.cli.output import EXIT_ERROR, EXIT_USAGE, JsonOption, Keys, clean, fail, print_json, resolve_keys, warn
from tether.cli.sessions import NoScan
from tether.cli.sharing import texts_to_hide
from tether.cli.world import refresh_index
from tether.domain.extensions import mask_secret
from tether.domain.session import SessionMeta
from tether.domain.sharing import TextCount
from tether.engine.guards import PlanRefused
from tether.services import handoff_plans, summaries
from tether.services.container import Services
from tether.services.writes import WriteContext


def _read_brief(source: str) -> str:
    if source == "-":
        return sys.stdin.read()
    try:
        return Path(source).expanduser().read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        fail(f"{source} cannot be read: {error}", EXIT_USAGE)


def _count(count: TextCount) -> str:
    found = f"found {count.conversation} times" if count.conversation else "not found. Capitals and spaces count"
    return f"{found}. It stays in {count.left} pictures or signatures" if count.left else found


def _by_model(services: Services, meta: SessionMeta, hide: list[str]) -> str:
    """The brief of the model that is set up, after the person said yes to what is sent."""
    request = summaries.prepare(services, meta, hide)
    provider = request.provider
    warn(f"This sends the session to {provider.url} (model {provider.model}).")
    left_out = f", without {request.left_out} messages in the middle that do not fit" if request.left_out else ""
    warn(f"It is {request.characters:,} characters of text{left_out}. Thinking and pictures are not sent.")
    if not provider.is_encrypted and not provider.is_local:
        warn("The address starts with http, so others on the network can read it on the way.")
    for text, count in zip(hide, request.found, strict=True):
        warn(f"Hidden, {mask_secret(text)}: {_count(count)}")
    if not hide:
        warn("Nothing in it is hidden. Use --hide TEXT for what must not be sent.")
    if not typer.confirm("Send it?", default=False, err=True):
        warn("Nothing was sent.")
        raise typer.Exit(EXIT_ERROR)
    written = summaries.summarise(services, meta, hide, request.confirm)
    if written.problem is not None:
        warn(f"{written.problem} This is the brief made by rules on this computer.")
    return written.text


def handoff(
    keys: Keys,
    to: Annotated[
        str | None,
        typer.Option("--to", help="Start a new session in this agent, or profile id. The same agent is fine."),
    ] = None,
    file: Annotated[bool, typer.Option("--file", help="Write HANDOFF.md in the project folder instead.")] = False,
    show: Annotated[bool, typer.Option("--print", help="Print the brief and write nothing.")] = False,
    brief: Annotated[
        str | None, typer.Option("--brief", help="A file with your own text for the brief; - reads standard input.")
    ] = None,
    model: Annotated[
        bool, typer.Option("--model", help="Let the model set in config.toml write the brief. Asks before it sends.")
    ] = False,
    hide: Annotated[
        list[str] | None, typer.Option("--hide", help="With --model: a text that must not be sent (repeat it).")
    ] = None,
    hide_from: Annotated[
        str | None,
        typer.Option("--hide-from", help="A file with one text to hide on each line; - reads the standard input."),
    ] = None,
    cwd: Annotated[str | None, typer.Option("--cwd", help="The project folder; the session's own by default.")] = None,
    title: Annotated[str | None, typer.Option("--title", help="A title for the new session.")] = None,
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
    no_scan: NoScan = False,
) -> None:
    """Hand sessions over with a short brief: the goal, the last requests, the files, the commands and the last error.

    The brief is made by rules on this computer, and nothing is sent anywhere unless you use --model and say yes. The
    session stays as it is."""
    if show and (to or file or brief):
        fail("--print only prints the brief. Leave out --to, --file and --brief.", EXIT_USAGE)
    if not (show or to or file):
        fail("Say where the brief goes: --to <agent>, --file, or --print.", EXIT_USAGE)
    if model and brief is not None:
        fail("--brief is your own text, so --model has nothing to write. Leave one out.", EXIT_USAGE)
    if (hide or hide_from) and not model:
        fail("--hide is for what --model sends. Without it nothing is sent.", EXIT_USAGE)
    one = {"--file": file, "--print": show, "--brief": brief, "--model": model, "--cwd": cwd, "--title": title}
    only_for_one(len(set(keys)), one)
    texts = texts_to_hide(hide or [], hide_from)
    services = ready_services()
    if model and services.settings.read_only:
        fail("Tether.ai is read-only here, so it sends nothing.", EXIT_ERROR)
    if not show:
        require_writes(services)
    if not no_scan:
        refresh_index(services)
    with services.index() as conn:
        every = resolve_keys(conn, keys)
    if len(every) > 1:
        target = profile_for(services, to or "", "config-dir")
        return run_batch(services, "handoff", every, target, yes=yes, dry_run=dry_run, as_json=as_json)
    full = every[0]
    text = None
    if show or model:
        try:
            meta = WriteContext(services).session(full)
            text = _by_model(services, meta, texts) if model else handoff_plans.brief_of(services, meta)
        except PlanRefused as error:
            refused(error, services)
    if show and text is not None:
        if as_json:
            print_json({"text": text, "characters": len(text)})
        else:
            typer.echo(clean(text, len(text) * 8, multiline=True) if sys.stdout.isatty() else text, nl=False)
        return
    params: dict[str, object] = {"session": full, "output": "file" if file else "session"}
    if to:
        params["target"] = profile_for(services, to, "config-dir")
    if text is not None:
        params["text"] = text
    if brief is not None:
        params["text"] = _read_brief(brief)
    if cwd:
        params["cwd"] = typed_path(cwd)
    if title:
        params["title"] = title
    build_and_run(services, "handoff", params, yes, dry_run, as_json)
