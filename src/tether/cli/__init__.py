"""Command-line interface (Typer).

The CLI calls the service layer in-process, so it works with or without a
running server (SDD section 12).
"""

import ipaddress
import os
import platform
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Annotated

import typer
import uvicorn

import tether
from tether import __version__
from tether.api import launch
from tether.cli import admin, dev
from tether.infra.datadir import DataDir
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
            "Every page still needs the admin sign-in; put a TLS reverse proxy in front of it (NFR-SEC-02).",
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
            launch.request_browser()  # the server opens the setup link, or the home page once an admin exists
    uvicorn.run(
        "tether.api:create_app",
        factory=True,
        host=host,
        port=port,
        reload=reload,
        proxy_headers=False,  # our own middleware trusts X-Forwarded-* only from [server] trusted_proxies
        reload_dirs=[str(Path(tether.__file__).parent)] if reload else None,
    )


@app.command()
def doctor() -> None:
    """Show versions, settings, the data folder and what Tether.ai can see on this machine."""
    settings = load_settings()
    data = DataDir(settings.home)
    overrides = sorted(name for name in os.environ if name.startswith("TETHER_"))
    rows = [
        ("Tether.ai", __version__),
        ("Python", f"{platform.python_version()} ({sys.executable})"),
        ("Platform", f"{platform.system()} {platform.release()} {platform.machine()}"),
        ("Data folder", f"{data.root}" + ("" if data.root.exists() else " (created on first start)")),
        ("Config file", f"{data.config_file}" + ("" if data.config_file.is_file() else " (not present: defaults)")),
        ("Environment", ", ".join(overrides) if overrides else "no TETHER_* variables set"),
        ("Server", f"http://{settings.server.host}:{settings.server.port}/"),
        ("Agents home", str(settings.agents_home) + (" (TETHER_DEV_HOME)" if settings.dev_home else "")),
        ("Agents", "detection arrives with the adapters (implementation map, tier 4)"),
    ]
    width = max(len(name) for name, _ in rows)
    for name, value in rows:
        typer.echo(f"{name:<{width}}  {value}")
    for problem in data.problems():
        typer.secho(f"Warning: {problem}", fg=typer.colors.YELLOW)
