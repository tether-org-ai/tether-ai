"""`tether skills`, `tether mcp` and `tether accounts` (SDD 12.1, release 1: read, and name a profile).

MCP servers are shown as the index holds them: every secret is masked. There is deliberately no `reveal` here: a
secret printed in a terminal ends up in scrollback and shell logs, and the web app asks first and logs the request.
"""

import sqlite3
from typing import Annotated, Literal

import typer

from tether.api.accounts import AccountOut, accounts_of, relabel
from tether.api.extensions import McpDetail, SkillDetail, mcp_detail, skill_detail
from tether.cli.output import (
    EXIT_ERROR,
    EXIT_USAGE,
    MIN_PREFIX,
    JsonOption,
    clean,
    fail,
    print_json,
    print_table,
    unique_prefixes,
    warn,
)
from tether.cli.sessions import NoScan, short_home
from tether.cli.world import world
from tether.domain.identity import AGENT_NAMES
from tether.infra import config_file

skills_app = typer.Typer(help="Skills found in the agents' folders.", no_args_is_help=True)
mcp_app = typer.Typer(help="MCP servers found in the agents' config files. Secrets are masked.", no_args_is_help=True)
accounts_app = typer.Typer(help="The profiles of every agent and who they belong to.", no_args_is_help=True)

Table = Literal["skills", "mcp_entries"]
MAX_LABEL = 80
_FIELD = {"skills": "skill", "mcp_entries": "MCP server"}
_PLACE = {"skills": "path", "mcp_entries": "source"}
"""The column that says where an entry lives. Two accounts that share one file index it twice (once per profile); the
lists and name lookups show it once, as the web app's matrix does."""


def entry_key(conn: sqlite3.Connection, table: Table, text: str) -> str:
    """The full key for what the person typed: a key or the first `MIN_PREFIX` or more characters of one, or an exact
    name. A name that exists in several places is not guessed at: the choices are listed and the exit code is 1."""
    wanted = text.strip()
    if not wanted:
        fail("Give a name or a key.", EXIT_USAGE)
    noun = _FIELD[table]
    by_key: list[sqlite3.Row] = []
    if len(wanted) >= MIN_PREFIX:
        by_key = conn.execute(
            f"SELECT key FROM {table} WHERE key LIKE ? ESCAPE '\\' ORDER BY key LIMIT 2",  # noqa: S608 - a Literal
            (_like(wanted.lower()) + "%",),
        ).fetchall()
    if len(by_key) == 1:
        return str(by_key[0]["key"])
    place = _PLACE[table]
    rows = conn.execute(
        f"SELECT min(key) AS key, agent, scope, project FROM {table} WHERE name = ? "  # noqa: S608 - fixed names
        f"GROUP BY agent, scope, project, {place} ORDER BY agent, scope, project, key LIMIT 12",
        (wanted,),
    ).fetchall()
    if not rows:
        command = "skills" if table == "skills" else "mcp"
        fail(f"No {noun} is named or keyed {clean(wanted, 80)!r}. `tether {command} list` shows them.")
    if len(rows) == 1:
        return str(rows[0]["key"])
    shown = unique_prefixes([r["key"] for r in rows])
    places = "\n".join(
        f"  {shown[r['key']]}  {AGENT_NAMES.get(r['agent'], r['agent'])}  {r['scope']}"
        + (f"  {short_home(r['project'])}" if r["project"] else "")
        for r in rows
    )
    fail(f"{clean(wanted, 80)!r} exists in {len(rows)} places. Give a key:\n{clean(places, 2000, multiline=True)}")


def _like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _in(values: list[str] | None, column: str) -> tuple[str, list[str]]:
    """`AND lower(column) IN (...)` for the agents named, or nothing."""
    if not values:
        return "", []
    marks = ",".join("?" for _ in values)
    return f" AND lower({column}) IN ({marks})", [v.lower() for v in values]


@skills_app.command("list")
def skills_list(
    agent: Annotated[list[str] | None, typer.Option("--agent", help="Only this agent; repeat for several.")] = None,
    project: Annotated[
        str | None, typer.Option("--project", help="Only skills of projects whose folder contains this.")
    ] = None,
    no_scan: NoScan = False,
    as_json: JsonOption = False,
) -> None:
    """Every skill the agents can see, one row per folder it is in."""
    clause, params = _in(agent, "agent")
    if project:
        clause += " AND project LIKE ? ESCAPE '\\'"
        params.append(f"%{_like(project)}%")
    with world(scan=not no_scan) as (_, conn):
        rows = conn.execute(
            "SELECT min(key) AS key, agent, scope, project, name, description, path FROM skills "  # noqa: S608
            f"WHERE 1 = 1{clause} GROUP BY name, agent, scope, project, path "
            "ORDER BY lower(name), agent, scope, project, key",
            params,
        ).fetchall()
    if as_json:
        print_json([{**dict(r), "agent_name": AGENT_NAMES.get(r["agent"], r["agent"])} for r in rows])
        return
    prefixes = unique_prefixes([r["key"] for r in rows])
    print_table(
        None,
        ["Key", "Name", "Agent", "Scope", "Project", "Description"],
        [
            (
                prefixes[r["key"]],
                r["name"],
                AGENT_NAMES.get(r["agent"], r["agent"]),
                r["scope"],
                short_home(r["project"]),
                (r["description"] or "")[:100],
            )
            for r in rows
        ],
    )
    if not rows:
        warn("No skills found.")


@skills_app.command("show")
def skills_show(
    name: Annotated[str, typer.Argument(help="A skill's name, or its key (first 6 or more characters).")],
    no_scan: NoScan = False,
    as_json: JsonOption = False,
) -> None:
    """Show one skill: where it is, its files and its SKILL.md."""
    with world(scan=not no_scan) as (services, conn):
        key = entry_key(conn, "skills", name)
        detail = skill_detail(conn, key, services.settings.shown)
    if detail is None:
        fail("That skill is gone.")
    if as_json:
        print_json(detail)
        return
    print_skill(detail)


def print_skill(d: SkillDetail) -> None:
    rows = [
        ("Key", d.key),
        ("Name", d.name),
        ("Description", d.description or ""),
        ("Agent", d.agent_name),
        ("Scope", d.scope + (f" ({short_home(d.project)})" if d.project else "")),
        ("Folder", d.path + ("" if d.exists else "  (missing)")),
        ("Content hash", d.content_hash[:16]),
    ]
    width = max(len(n) for n, _ in rows)
    for label, value in rows:
        if value:
            typer.echo(f"{label:<{width}}  {clean(value)}")
    if d.tree:
        typer.echo("")
        typer.echo("Files")
        for entry in d.tree:
            size = f"  {entry.size:,} bytes" if entry.size is not None else ""
            suffix = {"dir": "/", "link": "@", "file": ""}[entry.kind]
            typer.echo(f"  {clean(entry.path)}{suffix}{size}")
        if d.tree_truncated:
            typer.echo("  …")
    if d.skill_md:
        typer.echo("")
        typer.echo(clean(d.skill_md, 100_000, multiline=True).rstrip("\n"))


@mcp_app.command("list")
def mcp_list(
    agent: Annotated[list[str] | None, typer.Option("--agent", help="Only this agent; repeat for several.")] = None,
    project: Annotated[
        str | None, typer.Option("--project", help="Only servers of projects whose folder contains this.")
    ] = None,
    no_scan: NoScan = False,
    as_json: JsonOption = False,
) -> None:
    """Every MCP server the agents are set up with, one row per config file it is in."""
    clause, params = _in(agent, "agent")
    if project:
        clause += " AND project LIKE ? ESCAPE '\\'"
        params.append(f"%{_like(project)}%")
    with world(scan=not no_scan) as (services, conn):
        keys = [
            r["key"]
            for r in conn.execute(
                f"SELECT min(key) AS key FROM mcp_entries WHERE 1 = 1{clause} "  # noqa: S608
                "GROUP BY name, agent, scope, project, source "
                "ORDER BY lower(name), agent, scope, project, source, key",
                params,
            )
        ]
        details = [d for k in keys if (d := mcp_detail(conn, k, services.settings.shown)) is not None]
    if as_json:
        print_json(details)
        return
    prefixes = unique_prefixes([d.key for d in details])
    print_table(
        None,
        ["Key", "Name", "Agent", "Transport", "On", "Command or address", "Scope", "Config file"],
        [
            (
                prefixes[d.key],
                d.name,
                d.agent_name,
                d.transport,
                "yes" if d.enabled else "no",
                " ".join([d.command, *d.args]) if d.command else d.url,
                d.scope + (f" ({short_home(d.project)})" if d.project else ""),
                short_home(d.source),
            )
            for d in details
        ],
    )
    if not details:
        warn("No MCP servers found.")


@mcp_app.command("show")
def mcp_show(
    name: Annotated[str, typer.Argument(help="A server's name, or its key (first 6 or more characters).")],
    no_scan: NoScan = False,
    as_json: JsonOption = False,
) -> None:
    """Show one MCP server. Every secret is masked: only the last 4 characters of a long value are shown."""
    with world(scan=not no_scan) as (services, conn):
        key = entry_key(conn, "mcp_entries", name)
        detail = mcp_detail(conn, key, services.settings.shown)
    if detail is None:
        fail("That MCP server is gone.")
    if as_json:
        print_json(detail)
        return
    print_mcp(detail)


def print_mcp(d: McpDetail) -> None:
    rows: list[tuple[str, str]] = [
        ("Key", d.key),
        ("Name", d.name),
        ("Agent", d.agent_name),
        ("Scope", d.scope + (f" ({short_home(d.project)})" if d.project else "")),
        ("Config file", d.source),
        ("Transport", d.transport),
        ("Enabled", "yes" if d.enabled else "no"),
        ("Command", d.command or ""),
        ("Arguments", " ".join(d.args)),
        ("URL", d.url or ""),
    ]
    rows += [("Env" if i == 0 else "", f"{k}={v}") for i, (k, v) in enumerate(sorted(d.env.items()))]
    rows += [("Headers" if i == 0 else "", f"{k}: {v}") for i, (k, v) in enumerate(sorted(d.headers.items()))]
    if d.extra_keys:
        rows.append(("Other settings", ", ".join(d.extra_keys)))
    width = max(len(n) for n, _ in rows)
    for label, value in rows:
        if value:
            typer.echo(f"{label:<{width}}  {clean(value)}")


@accounts_app.command("list")
def accounts_list(no_scan: NoScan = False, as_json: JsonOption = False) -> None:
    """The profiles Tether.ai found, with the account each one is signed in to."""
    with world(scan=not no_scan) as (services, conn):
        settings = services.settings
        accounts = accounts_of(conn, shown=settings.shown, writes_on=settings.enable_writes and not settings.read_only)
    if as_json:
        print_json({"accounts": accounts})
        return
    print_table(
        None,
        ["Id", "Agent", "Kind", "Label", "Account", "Sessions", "Version", "Folder"],
        [
            (
                a.id,
                a.agent_name,
                a.kind,
                a.label,
                " · ".join(x for x in (a.display_name, a.email) if x),
                a.sessions,
                a.agent_version,
                short_home(a.root),
            )
            for a in accounts
        ],
    )
    if not accounts:
        warn("No profiles found. Run `tether doctor` to see where Tether.ai looked.")


@accounts_app.command("label")
def accounts_label(
    profile: Annotated[str, typer.Argument(help="A profile id from `tether accounts list`, such as claude:~/.claude.")],
    label: Annotated[
        str | None, typer.Argument(help="The name to give it. Leave out with --clear to remove it.")
    ] = None,
    clear: Annotated[bool, typer.Option("--clear", help="Remove the name.")] = False,
    no_scan: NoScan = False,
    as_json: JsonOption = False,
) -> None:
    """Give a profile a name (kept in config.toml), or remove it."""
    if clear == (label is not None):
        fail("Give a label, or --clear to remove it, not both and not neither.", EXIT_USAGE)
    text = (label or "").strip()
    if len(text) > MAX_LABEL:
        fail(f"A label is at most {MAX_LABEL} characters; this one has {len(text)}.", EXIT_USAGE)
    if not clear and not text:
        fail("A label cannot be empty. Use --clear to remove it.", EXIT_USAGE)
    with world(scan=not no_scan) as (services, conn):
        try:
            changed = relabel(conn, services.settings, profile, None if clear else text)
        except config_file.ConfigFileError as exc:
            fail(str(exc), EXIT_ERROR)
    if changed is None:
        fail(f"No profile has the id {clean(profile, 120)!r}. `tether accounts list` shows them.")
    if as_json:
        print_json(changed)
    else:
        typer.echo(f"{clean(changed.id)}: " + ("label removed" if clear else f"labelled {clean(text)!r}"))


__all__ = ["AccountOut", "accounts_app", "mcp_app", "skills_app"]
