"""`tether list`, `search`, `show` and `export` (SDD 12.1). They give the same facts as the API, from the same code."""

import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

import typer
from rich.text import Text

from tether.api.search import SearchResponse, run_search
from tether.api.sessions import (
    MessageOut,
    SessionDetail,
    SessionSummary,
    detail_of,
    message_out,
    sibling_counts,
    summary_of,
)
from tether.cli.output import (
    EXIT_CONFLICT,
    EXIT_ERROR,
    EXIT_USAGE,
    JsonOption,
    Keys,
    clean,
    console,
    fail,
    print_json,
    print_table,
    resolve_key,
    resolve_keys,
    unique_prefixes,
    warn,
)
from tether.cli.world import world
from tether.domain.session import SessionMeta
from tether.domain.uir_rules import active_path
from tether.index import listing
from tether.index.listing import PAGE_SIZE, BadCursor, SortKey
from tether.index.query import Query
from tether.infra.settings import HomeMap
from tether.services import export
from tether.services.container import Services
from tether.services.reader import SessionUnreadable

NoScan = Annotated[bool, typer.Option("--no-scan", help="Use the index as it is; don't look for new sessions first.")]
DEFAULT_LIMIT = 50
_RELATIVE = re.compile(r"(\d{1,4})([dwm])", re.IGNORECASE)
_SINCE_HELP = "A day (2026-03-01) or how long ago (7d, 2w, 3m)."


def parse_day(text: str, *, today: date | None = None, option: str = "--since") -> date:
    """`2026-03-01`, or `7d`, `2w`, `3m` (days, weeks, months of 30 days) counted back from today."""
    today = today or date.today()
    relative = _RELATIVE.fullmatch(text.strip())
    if relative:
        amount, unit = int(relative.group(1)), relative.group(2).lower()
        return today - timedelta(days={"d": 1, "w": 7, "m": 30}[unit] * amount)
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        fail(f"{option} takes a day like 2026-03-01 or a span like 7d, 2w or 3m; got {text!r}.", EXIT_USAGE)


def shown_when(summary: SessionSummary) -> str:
    return summary.updated_at.astimezone().strftime("%Y-%m-%d %H:%M")


def short_home(path: str | None) -> str:
    if not path:
        return ""
    mapped = os.environ.get("TETHER_HOME_MAP")
    home = str(HomeMap.parse(mapped).host if mapped else Path.home())  # in a container, paths are the host's
    return "~" + path[len(home) :] if path == home or path.startswith(home + os.sep) else path


def project_name(path: str | None) -> str:
    """The last two folders of a project path, enough to recognise it in a table (`show` has the whole path)."""
    if not path:
        return ""
    parts = [p for p in re.split(r"[\\/]+", path) if p]
    return path if len(parts) <= 2 else "…/" + "/".join(parts[-2:])


def session_label(summary: SessionSummary) -> str:
    return summary.title or "(untitled)"


def list_command(
    agent: Annotated[list[str] | None, typer.Option("--agent", help="Only this agent; repeat for several.")] = None,
    account: Annotated[
        list[str] | None, typer.Option("--account", help="Account e-mail, name (Account1...) or id contains this.")
    ] = None,
    project: Annotated[list[str] | None, typer.Option("--project", help="Project folder contains this.")] = None,
    model: Annotated[
        list[str] | None, typer.Option("--model", help="A model used in the session contains this.")
    ] = None,
    since: Annotated[str | None, typer.Option("--since", help=f"Active on or after. {_SINCE_HELP}")] = None,
    before: Annotated[str | None, typer.Option("--before", help=f"Active on or before. {_SINCE_HELP}")] = None,
    archived: Annotated[bool, typer.Option("--archived", help="Also sessions archived in their agent.")] = False,
    sort: Annotated[SortKey, typer.Option("--sort", help="Order by.")] = "updated",
    ascending: Annotated[bool, typer.Option("--asc", help="Oldest, smallest or A first.")] = False,
    limit: Annotated[int, typer.Option("--limit", "-n", min=1, help="How many to show.")] = DEFAULT_LIMIT,
    all_: Annotated[bool, typer.Option("--all", help="Show every match, not just --limit.")] = False,
    no_scan: NoScan = False,
    as_json: JsonOption = False,
) -> None:
    """List sessions, newest first, with the same filters as the web app."""
    query = Query(
        agents=tuple(a.lower() for a in agent or ()),
        accounts=tuple(account or ()),
        projects=tuple(project or ()),
        after=parse_day(since, option="--since") if since else None,
    )
    until = parse_day(before, option="--before") if before else None
    with world(scan=not no_scan) as (_, conn):
        items: list[SessionSummary] = []
        cursor: str | None = None
        total = 0
        try:
            while True:
                want = PAGE_SIZE if all_ else min(PAGE_SIZE, limit - len(items))
                page = listing.list_sessions(
                    conn,
                    query,
                    models=tuple(model or ()),
                    before=until,
                    archived=archived,
                    sort=sort,
                    descending=not ascending,
                    cursor=cursor,
                    limit=want,
                )
                total = page.total
                items += [summary_of(i) for i in page.items]
                cursor = page.next_cursor
                if cursor is None or (not all_ and len(items) >= limit):
                    break
        except BadCursor as exc:  # cannot happen with a cursor this loop just got, but a stale index could change
            fail(str(exc))
    if as_json:
        print_json({"total": total, "items": items, "more": total > len(items)})
        return
    prefixes = unique_prefixes([i.key for i in items])
    print_table(
        None,
        ["Key", "Agent", "Title", "Project", "Updated", "Msgs", "Account"],
        [
            (
                prefixes[i.key],
                i.agent_name,
                session_label(i),
                project_name(i.cwd),
                shown_when(i),
                i.message_count,
                i.account_name or i.account_email,
            )
            for i in items
        ],
    )
    if not items:
        warn("No sessions match." if total == 0 else "Nothing on this page.")
    elif total > len(items):
        warn(f"Showing {len(items)} of {total}. Use --limit or --all to see more.")


def search_command(
    query: Annotated[
        str, typer.Argument(help='Words, "exact phrases" and the filters agent: account: project: after:')
    ],
    limit: Annotated[int, typer.Option("--limit", "-n", min=1, max=100, help="How many sessions to show.")] = 20,
    no_scan: NoScan = False,
    as_json: JsonOption = False,
) -> None:
    """Search the text of every session. Same syntax and same results as the search box in the web app."""
    with world(scan=not no_scan) as (_, conn):
        found = run_search(conn, query, limit=limit)
    if as_json:
        print_json(found)
        return
    show_search(found, shown=limit)


def show_search(found: SearchResponse, *, shown: int) -> None:
    for problem in found.problems:
        warn(f"Ignored: {problem}")
    prefixes = unique_prefixes([r.session.key for r in found.results])
    out = console()
    for result in found.results:
        s = result.session
        head = Text()
        head.append(prefixes[s.key], style="bold cyan")
        head.append(f"  {clean(s.agent_name)}  ", style="dim")
        head.append(clean(session_label(s)), style="bold")
        head.append(f"  {clean(short_home(s.cwd))}  {shown_when(s)}", style="dim")
        out.print(head)
        for hit in result.hits:
            line = Text("    ")
            for segment in hit.snippet:
                line.append(clean(segment.text), style="bold yellow" if segment.match else None)
            out.print(line)
        out.print()
    if not found.results:
        warn("Nothing found.")
    elif found.total > len(found.results):
        warn(f"Showing {len(found.results)} of {found.total} sessions. Narrow the query or raise --limit (up to 100).")


def show_command(
    key: Annotated[str, typer.Argument(help="A session key, or its first 6 or more characters.")],
    messages: Annotated[bool, typer.Option("--messages/--no-messages", help="Print the conversation too.")] = True,
    no_scan: NoScan = False,
    as_json: JsonOption = False,
) -> None:
    """Show one session: where it lives, how to resume it, and its conversation along the active path."""
    with world(scan=not no_scan) as (services, conn):
        full = resolve_key(conn, key)
        item = listing.get_listed(conn, full)
        if item is None:  # removed between the two lookups
            fail("That session is gone.")
        detail = detail_of(item, services)
        session = None
        if messages:
            try:
                session = services.reader.read(item.meta)
            except SessionUnreadable as exc:
                if as_json:
                    fail(f"Cannot read this session: {exc}")
                warn(f"Cannot read the conversation: {exc}")
    if as_json:
        path = active_path(session) if session else []
        siblings = sibling_counts(session) if session else {}
        out: list[MessageOut] = [message_out(m, siblings) for m in path]
        print_json({"session": detail, "messages": out if messages else None, "total_messages": len(path)})
        return
    print_detail(detail)
    if session is not None:
        typer.echo("")
        typer.echo(clean(export.to_markdown(export.titled(session, detail.title)), 50_000_000, multiline=True))


def print_detail(detail: SessionDetail) -> None:
    rows = [
        ("Key", detail.key),
        ("Title", session_label(detail)),
        ("Agent", detail.agent_name),
        ("Account", " · ".join(x for x in (detail.account_name, detail.account_email) if x) or detail.profile_id),
        ("Project", short_home(detail.cwd)),
        ("Started", detail.created_at.astimezone().strftime("%Y-%m-%d %H:%M")),
        ("Last active", shown_when(detail)),
        (
            "Messages",
            f"{detail.message_count}" + (f", about {detail.est_tokens:,} tokens" if detail.est_tokens else ""),
        ),
        ("Models", ", ".join(detail.models)),
        ("Resume with", detail.resume_command or "(this agent cannot say)"),
        ("In use", "yes: changed in the last 20 seconds" if detail.live else ""),
        ("Archived", "yes" if detail.archived else ""),
    ]
    rows += [("File" if i == 0 else "", f"{s.path}  ({s.role})") for i, s in enumerate(detail.sources)]
    width = max(len(name) for name, _ in rows)
    for name, value in rows:
        if value != "":
            typer.echo(f"{name:<{width}}  {clean(value)}")


def export_command(
    keys: Keys,
    format_: Annotated[
        Literal["md", "uir"], typer.Option("--format", "-f", help="md: readable Markdown. uir: JSON.")
    ] = "md",
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write to this file instead of the terminal. Use - for stdout."),
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Replace the file if it already exists.")] = False,
    no_scan: NoScan = False,
) -> None:
    """Export a session as Markdown (the active path) or as UIR JSON (everything, forks included). Several sessions
    make a zip with a file for each."""
    with world(scan=not no_scan) as (services, conn):
        full = resolve_keys(conn, keys)
        metas = [item.meta for item in (listing.get_listed(conn, key) for key in full) if item is not None]
        if len(metas) < len(full):
            fail("That session is gone.")
        if len(metas) > 1:
            return _export_zip(services, metas, format_, output, force=force)
        try:
            session = services.reader.read(metas[0])
        except SessionUnreadable as exc:
            fail(f"Cannot read this session: {exc}")
    body = export.written(session, metas[0].title, format_)
    if output is None or str(output) == "-":
        # A terminal must not be driven by what a session contains; a pipe gets the bytes as they are.
        typer.echo(clean(body, 50_000_000, multiline=True) if sys.stdout.isatty() else body, nl=False)
        return
    named = export.titled(session, metas[0].title)
    name = export.file_name(named, full[0], export.EXTENSIONS[format_])
    target = output / name if output.is_dir() else output
    write_private(target, body.encode(), force=force)
    warn(f"Wrote {target}")


def _export_zip(
    services: Services, metas: list[SessionMeta], kind: export.Format, output: Path | None, *, force: bool
) -> None:
    if output is None or (str(output) == "-" and sys.stdout.isatty()):
        fail("Several sessions are exported as a zip. Say where to write it: -o sessions.zip", EXIT_USAGE)
    with export.to_zip(metas, services.reader.read, kind) as archive:
        body = archive.read()
    if str(output) == "-":
        sys.stdout.buffer.write(body)
        return
    target = output / export.zip_name(datetime.now().astimezone()) if output.is_dir() else output
    write_private(target, body, force=force)
    warn(f"Wrote {target}, with {len(metas)} sessions")


def write_private(path: Path, body: bytes, *, force: bool) -> None:
    """Write `body` to `path` readable by the owner only. Exits 4 when the file exists and `force` is not set."""
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if force else os.O_EXCL)
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError:
        fail(f"{path} already exists. Use --force to replace it.", EXIT_CONFLICT)
    except OSError as exc:
        fail(f"Cannot write {path}: {exc.strerror or exc}", EXIT_ERROR)
    with os.fdopen(fd, "wb") as handle:
        handle.write(body)
