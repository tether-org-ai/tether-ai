"""`tether admin`: look at or reset the single admin account, on this machine, with no server running (SDD 11.2.4, 12).

These commands call the service layer in process with the user's file permissions on the data folder. Being able to run
them already proves control of that folder, which is why a forgotten password can be reset here and nowhere else.
"""

from typing import Annotated

import typer

from tether import __version__
from tether.cli.world import refuse_shared_folder
from tether.infra import history_db
from tether.infra.datadir import DataDir
from tether.infra.logs import configure_logging
from tether.infra.settings import load_settings
from tether.services.auth.errors import NoAdmin
from tether.services.auth.passwords import PasswordPolicyError, generate_password
from tether.services.auth.service import AuthService
from tether.services.container import build_services

app = typer.Typer(
    help="Look at or reset the single admin account. Works without a running server.", no_args_is_help=True
)

NO_ADMIN = "There is no admin yet. Start Tether.ai (run `tether`) and open the setup link it prints."


def _auth() -> AuthService:
    """The auth service for this machine's data folder, or a clear exit when there is no admin to talk about."""
    settings = load_settings()
    data = DataDir(settings.home)
    if not data.history_db.is_file():
        typer.secho(NO_ADMIN, fg=typer.colors.YELLOW, err=True)
        raise typer.Exit(1)
    refuse_shared_folder(settings)
    services = build_services(settings)
    configure_logging(settings.log_level, services.data.logs)
    history_db.migrate(services.data.history_db, __version__)
    return AuthService(services)


@app.command()
def show() -> None:
    """Show the admin's username and when the password last changed."""
    auth = _auth()
    try:
        account = auth.account()
    except NoAdmin:
        typer.secho(NO_ADMIN, fg=typer.colors.YELLOW, err=True)
        raise typer.Exit(1) from None
    typer.echo(f"Username          {account.username}")
    typer.echo(f"Account created   {account.created_at}")
    typer.echo(f"Password changed  {account.password_changed_at}")
    typer.echo(f"Signed in now     {len(auth.list_sessions())} session(s)")


@app.command("reset-password")
def reset_password(
    generate: Annotated[
        bool, typer.Option("--generate", help="Make a random password and print it, instead of asking for one.")
    ] = False,
) -> None:
    """Set a new admin password and sign every browser out. Asks for the password (hidden) unless --generate."""
    auth = _auth()
    try:
        username = auth.account().username
    except NoAdmin:
        typer.secho(NO_ADMIN, fg=typer.colors.YELLOW, err=True)
        raise typer.Exit(1) from None
    password = (
        generate_password()
        if generate
        else typer.prompt(f"New password for {username}", hide_input=True, confirmation_prompt=True)
    )
    try:
        ended = auth.reset_password(password)
    except PasswordPolicyError as exc:
        typer.secho(f"That password is not acceptable: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from None
    typer.secho(f"The password of {username} is changed. {ended} session(s) were ended.", fg=typer.colors.GREEN)
    if generate:
        typer.echo(f"New password: {password}")
        typer.echo("It is not stored anywhere else: sign in with it, then change it under Settings → Account.")
