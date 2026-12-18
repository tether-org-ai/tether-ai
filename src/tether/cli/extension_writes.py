"""`tether mcp copy|delete|enable|disable|edit`: the MCP commands that change files (SDD 12.1, FR-MCP-04 to 08).

Each builds a plan and hands it to `run_plan`, so the preview (secrets masked), the question, `--dry-run` and `--json`
work as they do for sessions."""

import json
from typing import Annotated

import typer

from tether.cli.changes import DryRun, Yes, ready_services, refused, require_writes, run_plan
from tether.cli.extensions import entry_key, mcp_app
from tether.cli.output import EXIT_USAGE, JsonOption, fail
from tether.cli.sessions import NoScan
from tether.cli.world import refresh_index
from tether.engine.guards import PlanRefused
from tether.services.container import Services

Names = Annotated[list[str], typer.Argument(help="A server's name or key (`tether mcp list` shows them).")]


def _keys(services: Services, names: list[str]) -> list[str]:
    with services.index() as conn:
        return [entry_key(conn, "mcp_entries", name) for name in names]


def _build(services: Services, kind: str, params: dict[str, object], yes: bool, dry_run: bool, as_json: bool) -> None:
    try:
        plan = services.writes.build(kind, params)
    except PlanRefused as error:
        refused(error, services)
    run_plan(services, plan, yes=yes, dry_run=dry_run, as_json=as_json)


def _profile(services: Services, text: str) -> str:
    """A profile id, or the agent's name when it has just one profile."""
    with services.index() as conn:
        rows = conn.execute("SELECT id FROM profiles WHERE id = ? OR lower(agent) = lower(?)", (text, text)).fetchall()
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
    targets = [{"profile_id": _profile(services, t), "scope": scope, "project": project} for t in to]
    params = {"keys": _keys(services, names), "targets": targets, "overwrite": overwrite}
    _build(services, "mcp_copy", params, yes, dry_run, as_json)


@mcp_app.command("delete")
def delete(
    names: Names, yes: Yes = False, dry_run: DryRun = False, as_json: JsonOption = False, no_scan: NoScan = False
) -> None:
    """Remove servers from the config files that hold them. `tether undo` puts them back."""
    services = ready_services()
    require_writes(services)
    if not no_scan:
        refresh_index(services)
    _build(services, "mcp_delete", {"keys": _keys(services, names)}, yes, dry_run, as_json)


def _switch(names: list[str], enabled: bool, yes: bool, dry_run: bool, as_json: bool) -> None:
    services = ready_services()
    require_writes(services)
    refresh_index(services)
    _build(services, "mcp_enable", {"keys": _keys(services, names), "enabled": enabled}, yes, dry_run, as_json)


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
    _build(services, "mcp_edit", {"key": key, "server": changes}, yes, dry_run, as_json)
