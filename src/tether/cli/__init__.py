"""Command-line interface (Typer).

The CLI calls the service layer in-process, so it works with or without a
running server (SDD section 12).
"""

import ipaddress
import os
import threading
import webbrowser
from pathlib import Path
from typing import Annotated

import typer
import uvicorn

import tether
from tether import __version__
from tether.api import launch
from tether.cli import (
    admin,
    changes,
    dev,
    extension_writes,
    extensions,
    gc,
    handoff,
    inspect,
    session_writes,
    sessions,
    sharing,
)
from tether.cli import packages as packages_cli
from tether.cli.world import refuse_shared_folder
from tether.infra.settings import load_settings

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

app = typer.Typer(
    name="tether",
    help="Tether.ai: see, search and manage your coding agents' sessions, MCP servers and skills.",
    add_completion=False,
)
app.add_typer(admin.app, name="admin")
app.add_typer(dev.app, name="dev")
app.add_typer(inspect.index_app, name="index")
app.add_typer(extensions.skills_app, name="skills")
app.add_typer(extensions.mcp_app, name="mcp")
app.add_typer(extensions.accounts_app, name="accounts")
app.command("gc")(gc.gc)
app.command("history")(changes.history)
app.command("undo")(changes.undo)
app.command("delete")(session_writes.delete)
app.command("rename")(session_writes.rename)
app.command("fork")(session_writes.fork)
app.command("edit")(session_writes.edit)
app.command("share")(sharing.share)
app.command("open")(packages_cli.open_package)
app.command("import")(extension_writes.import_package)
app.command("transfer")(extension_writes.transfer)
app.command("handoff")(handoff.handoff)
app.command()(inspect.doctor)
app.command()(inspect.init)
app.command("list")(sessions.list_command)
app.command("search")(sessions.search_command)
app.command("show")(sessions.show_command)
app.command("export")(sessions.export_command)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"tether {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: Annotated[
        bool | None,
        typer.Option("--version", "-V", help="Show the version and exit.", callback=_print_version, is_eager=True),
    ] = None,
) -> None:
    """Tether.ai command line. With no command, it starts the server and opens the browser."""
    if ctx.invoked_subcommand is None:
        serve()


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@app.command()
def serve(
    host: Annotated[str | None, typer.Option(help="Address to listen on. Default: [server] host, 127.0.0.1.")] = None,
    port: Annotated[int | None, typer.Option(help="Port to listen on. Default: [server] port, 8765.")] = None,
    reload: Annotated[bool, typer.Option("--reload", help="Restart when the code changes (development).")] = False,
    no_browser: Annotated[bool, typer.Option("--no-browser", help="Don't open the browser.")] = False,
    read_only: Annotated[
        bool, typer.Option("--read-only", help="Refuse every change: plans and applies answer 403 READ_ONLY_MODE.")
    ] = False,
) -> None:
    """Start the Tether.ai server (and open it in the browser)."""
    settings = load_settings()
    refuse_shared_folder(settings)
    host = host or settings.server.host
    port = port or settings.server.port
    # The server process builds its own settings from the environment, so flags travel that way. The setup link
    # it prints needs the real address, not the default.
    os.environ["TETHER_SERVER__HOST"] = host
    os.environ["TETHER_SERVER__PORT"] = str(port)
    if read_only:
        os.environ["TETHER_READ_ONLY"] = "1"
    in_container = os.environ.get("TETHER_CONTAINER") == "1"
    if not _is_loopback(host) and not in_container:
        typer.secho(
            f"Warning: listening on {host} makes Tether.ai reachable from other machines. "
            "Every page still needs the admin sign-in; put a TLS reverse proxy in front of it (NFR-SEC-02). "
            "Create the admin account first: until it exists, anyone who can reach this address can create it.",
            fg=typer.colors.YELLOW,
            err=True,
        )
    url = f"http://{DEFAULT_HOST if host in ('0.0.0.0', '::') else host}:{port}/"  # noqa: S104 - display only
    typer.echo(f"Tether.ai {__version__} on {url}" + (" (read-only)" if read_only else ""))
    if not no_browser and settings.server.open_browser and not in_container:
        if reload:
            # Every reload restarts the server, so it cannot be the one to open the browser; open the home page once,
            # here. The setup link is printed on the console either way.
            threading.Timer(1.0, webbrowser.open, args=(url,)).start()
        else:
            launch.request_browser()  # the server opens the setup page, or the home page once an admin exists
    uvicorn.run(
        "tether.api:create_app",
        factory=True,
        host=host,
        port=port,
        reload=reload,
        proxy_headers=False,  # our own middleware trusts X-Forwarded-* only from [server] trusted_proxies
        reload_dirs=[str(Path(tether.__file__).parent)] if reload else None,
    )
