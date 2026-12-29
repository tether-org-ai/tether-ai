"""The commands that change MCP servers, skills and accounts (SDD 12.1): `tether mcp copy|delete|enable|disable|edit`,
`tether skills copy|delete` and `tether accounts move|copy` (FR-MCP-04 to 08, FR-SKL-04 to 06, FR-ACC-04, FR-ACC-07).

Each builds a plan and hands it to `run_plan`, so the preview (secrets masked), the question, `--dry-run` and `--json`
work as they do for sessions."""

import json
from typing import Annotated

import typer

from tether.cli.batches import only_for_one, run_batch
from tether.cli.changes import DryRun, Yes, ready_services, refused, require_writes, run_plan, typed_path
from tether.cli.extensions import Table, accounts_app, entry_key, mcp_app, skills_app
from tether.cli.output import EXIT_USAGE, JsonOption, Keys, fail, resolve_key, resolve_keys
from tether.cli.sessions import NoScan
from tether.cli.world import refresh_index
from tether.engine.guards import PlanRefused
from tether.services.container import Services

Names = Annotated[list[str], typer.Argument(help="A server's name or key (`tether mcp list` shows them).")]


def _keys(services: Services, names: list[str], table: Table = "mcp_entries") -> list[str]:
    with services.index() as conn:
        return [entry_key(conn, table, name) for name in names]


def build_and_run(
    services: Services, kind: str, params: dict[str, object], yes: bool, dry_run: bool, as_json: bool
) -> None:
    try:
        plan = services.writes.build(kind, params)
    except PlanRefused as error:
        refused(error, services)
    run_plan(services, plan, yes=yes, dry_run=dry_run, as_json=as_json)


def profile_for(services: Services, text: str, kind: str | None = None) -> str:
    """A profile id, or the agent's name when it has just one profile (of `kind`, when that is given). An id is taken
    whatever its kind: the plan says so when it cannot use that profile."""
    with services.index() as conn:
        rows = conn.execute(
            "SELECT id FROM profiles WHERE id = ? OR (lower(agent) = lower(?) AND (? IS NULL OR kind = ?))",
            (text, text, kind, kind),
        ).fetchall()
    if not rows:
        fail(f"No profile or agent is called {text!r}. `tether accounts list` shows the profiles.", EXIT_USAGE)
    if len(rows) > 1:
        ids = ", ".join(r["id"] for r in rows)
        fail(f"{text!r} has several profiles. Give one of: {ids}", EXIT_USAGE)
    return str(rows[0]["id"])


@mcp_app.command("copy")
def copy(
    names: Names,
    to: Annotated[list[str], typer.Option("--to", help="An agent or profile to copy to (repeat for several).")],
    scope: Annotated[str, typer.Option("--scope", help="user, project or local.")] = "user",
    project: Annotated[str | None, typer.Option("--project", help="The project folder, for project or local.")] = None,
    overwrite: Annotated[bool, typer.Option("--overwrite", help="Replace a server that has the same name.")] = False,
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
    no_scan: NoScan = False,
) -> None:
    """Copy servers to other agents. One a target cannot run (a remote one to Codex) is left out and named."""
    services = ready_services()
    require_writes(services)
    if not no_scan:
        refresh_index(services)
    targets = [{"profile_id": profile_for(services, t), "scope": scope, "project": project} for t in to]
    params = {"keys": _keys(services, names), "targets": targets, "overwrite": overwrite}
    build_and_run(services, "mcp_copy", params, yes, dry_run, as_json)


@mcp_app.command("delete")
def delete(
    names: Names, yes: Yes = False, dry_run: DryRun = False, as_json: JsonOption = False, no_scan: NoScan = False
) -> None:
    """Remove servers from the config files that hold them. `tether undo` puts them back."""
    services = ready_services()
    require_writes(services)
    if not no_scan:
        refresh_index(services)
    build_and_run(services, "mcp_delete", {"keys": _keys(services, names)}, yes, dry_run, as_json)


def _switch(names: list[str], enabled: bool, yes: bool, dry_run: bool, as_json: bool) -> None:
    services = ready_services()
    require_writes(services)
    refresh_index(services)
    build_and_run(services, "mcp_enable", {"keys": _keys(services, names), "enabled": enabled}, yes, dry_run, as_json)


@mcp_app.command("enable")
def enable(names: Names, yes: Yes = False, dry_run: DryRun = False, as_json: JsonOption = False) -> None:
    """Switch servers on."""
    _switch(names, True, yes, dry_run, as_json)


@mcp_app.command("disable")
def disable(names: Names, yes: Yes = False, dry_run: DryRun = False, as_json: JsonOption = False) -> None:
    """Switch servers off without deleting them (where the agent has a switch)."""
    _switch(names, False, yes, dry_run, as_json)


@mcp_app.command("edit")
def edit(
    name: Annotated[str, typer.Argument(help="A server's name or key.")],
    server: Annotated[
        str,
        typer.Option(
            "--server", help='The changes as JSON, e.g. {"args": ["-y", "x"]}. A secret that shows its mask stays.'
        ),
    ],
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
) -> None:
    """Change a server. Only the keys you give change."""
    try:
        changes = json.loads(server)
    except ValueError:
        fail("--server is not valid JSON.", EXIT_USAGE)
    if not isinstance(changes, dict):
        fail("--server is a JSON object.", EXIT_USAGE)
    services = ready_services()
    require_writes(services)
    refresh_index(services)
    (key,) = _keys(services, [name])
    build_and_run(services, "mcp_edit", {"key": key, "server": changes}, yes, dry_run, as_json)


SkillNames = Annotated[list[str], typer.Argument(help="A skill's name or key (`tether skills list` shows them).")]


@skills_app.command("copy")
def skills_copy(
    names: SkillNames,
    to: Annotated[list[str], typer.Option("--to", help="An agent or profile to copy to (repeat for several).")],
    scope: Annotated[str, typer.Option("--scope", help="global or project.")] = "global",
    project: Annotated[str | None, typer.Option("--project", help="The project folder, for project scope.")] = None,
    link: Annotated[bool, typer.Option("--link", help="Make a symlink to the original instead of a copy.")] = False,
    overwrite: Annotated[bool, typer.Option("--overwrite", help="Replace a skill of the same folder name.")] = False,
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
    no_scan: NoScan = False,
) -> None:
    """Copy skills to other agents, as a real copy or a link. Front-matter the target ignores is named."""
    services = ready_services()
    require_writes(services)
    if not no_scan:
        refresh_index(services)
    targets = [{"profile_id": profile_for(services, t), "scope": scope, "project": project} for t in to]
    params = {
        "keys": _keys(services, names, "skills"),
        "targets": targets,
        "mode": "symlink" if link else "copy",
        "overwrite": overwrite,
    }
    build_and_run(services, "skill_copy", params, yes, dry_run, as_json)


@skills_app.command("delete")
def skills_delete(
    names: SkillNames, yes: Yes = False, dry_run: DryRun = False, as_json: JsonOption = False, no_scan: NoScan = False
) -> None:
    """Delete skills. A skill that is a link is only unlinked. `tether undo` puts them back."""
    services = ready_services()
    require_writes(services)
    if not no_scan:
        refresh_index(services)
    build_and_run(services, "skill_delete", {"keys": _keys(services, names, "skills")}, yes, dry_run, as_json)


def _account_plan(kind: str, key: str, to: str, source: str | None, yes: bool, dry_run: bool, as_json: bool) -> None:
    services = ready_services()
    require_writes(services)
    refresh_index(services)
    with services.index() as conn:
        full = resolve_key(conn, key)
    params: dict[str, object] = {"session": full, "target": to}
    if source is not None:
        params["from"] = source
    build_and_run(services, kind, params, yes, dry_run, as_json)


Key = Annotated[str, typer.Argument(help="A session key from `tether list`, or the start of one (6 or more).")]
To = Annotated[
    str, typer.Option("--to", help="The Claude Desktop account to put it in: a profile id from `tether accounts list`.")
]
From = Annotated[str | None, typer.Option("--from", help="The account to take it from, when more than one lists it.")]


@accounts_app.command("move")
def accounts_move(
    key: Key, to: To, source: From = None, yes: Yes = False, dry_run: DryRun = False, as_json: JsonOption = False
) -> None:
    """Move a Claude Desktop session to another account. Nothing in the conversation changes; undo moves it back."""
    _account_plan("account_move", key, to, source, yes, dry_run, as_json)


@accounts_app.command("copy")
def accounts_copy(
    key: Key, to: To, source: From = None, yes: Yes = False, dry_run: DryRun = False, as_json: JsonOption = False
) -> None:
    """Copy a Claude Desktop session to another account as its own session. The first one stays as it is."""
    _account_plan("account_copy", key, to, source, yes, dry_run, as_json)


def import_package(
    package: Annotated[str, typer.Argument(help="A package id, as `tether open` printed it.")],
    to: Annotated[str, typer.Option("--to", help="The agent or profile to add the session to.")],
    cwd: Annotated[
        str | None, typer.Option("--cwd", help="Your folder for the session; it has to exist. The sharer's by default.")
    ] = None,
    title: Annotated[str | None, typer.Option("--title", help="A title for the session.")] = None,
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
    no_scan: NoScan = False,
) -> None:
    """Add a package's session to an agent as a new session, with the sharer's folder swapped for yours."""
    services = ready_services()
    require_writes(services)
    if not no_scan:
        refresh_index(services)
    params: dict[str, object] = {"package": package, "target": profile_for(services, to, "config-dir")}
    if cwd:
        params["cwd"] = typed_path(cwd)
    if title:
        params["title"] = title
    build_and_run(services, "import", params, yes, dry_run, as_json)


def transfer(
    keys: Keys,
    to: Annotated[str, typer.Option("--to", help="The other agent, or a profile id from `tether accounts list`.")],
    cwd: Annotated[
        str | None, typer.Option("--cwd", help="The project folder there; the session's own by default.")
    ] = None,
    title: Annotated[str | None, typer.Option("--title", help="A title for the new session.")] = None,
    yes: Yes = False,
    dry_run: DryRun = False,
    as_json: JsonOption = False,
    no_scan: NoScan = False,
) -> None:
    """Send sessions to another agent as new sessions there. The originals stay as they are; what could not be carried
    over (thinking, images, how tool calls were carried) is listed in the preview."""
    only_for_one(len(set(keys)), {"--cwd": cwd, "--title": title})
    services = ready_services()
    require_writes(services)
    if not no_scan:
        refresh_index(services)
    with services.index() as conn:
        full = resolve_keys(conn, keys)
    target = profile_for(services, to, "config-dir")
    if len(full) > 1:
        return run_batch(services, "transfer", full, target, yes=yes, dry_run=dry_run, as_json=as_json)
    params: dict[str, object] = {"session": full[0], "target": target}
    if cwd:
        params["cwd"] = typed_path(cwd)
    if title:
        params["title"] = title
    build_and_run(services, "transfer", params, yes, dry_run, as_json)
