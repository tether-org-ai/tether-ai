"""Application factory (SDD section 11.1)."""

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from tether import __version__
from tether.api import (
    accounts,
    errors,
    events,
    extensions,
    folders,
    launch,
    packages,
    plans,
    search,
    security,
    sessions,
    sharing,
    system,
)
from tether.api import auth as auth_routes
from tether.api.request_id import RequestIdMiddleware
from tether.api.web import PACKAGED_WEB_DIST, mount_web_app
from tether.infra import history_db
from tether.infra.logs import configure_logging, get_logger
from tether.infra.presence import BEAT_S, Presence
from tether.infra.settings import load_settings
from tether.services.auth.service import AuthService
from tether.services.background import Background
from tether.services.container import Services, build_services

log = get_logger(__name__)
SESSION_CLEANUP_S = 3600.0  # expired sign-ins are deleted at start-up and once an hour


def display_url(host: str, port: int) -> str:
    """Where a person on this machine can reach the server: a wildcard bind is shown as 127.0.0.1."""
    shown = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host  # noqa: S104 - display only
    return f"http://[{shown}]:{port}" if ":" in shown else f"http://{shown}:{port}"


def announce_setup(url: str) -> None:
    """Say, on the console and in the log, where the admin account is created and with which one-time code. The log is
    private to the user. The browser is opened on the plain setup page (see `launch`): the code is typed from here."""
    page, _, code = url.partition("#code=")
    sys.stderr.write(
        "\nTether.ai has no admin account yet. Create it at:\n"
        f"  {page}\n"
        f"and enter this setup code: {code}\n"
        f"Or open this link, which has the code filled in:\n  {url}\n\n"
    )
    sys.stderr.flush()
    log.warning("setup_required", setup_url=url)


def create_app(
    web_dist: Path | None = PACKAGED_WEB_DIST,
    services: Services | None = None,
    *,
    start_background: bool = True,
) -> FastAPI:
    """Build the FastAPI app.

    Routers reach services only through `tether.api.deps`. When `services` is not given, start-up builds them from the
    settings (the normal case: uvicorn calls this factory with no arguments). Start-up then migrates history.db and,
    unless `start_background` is false, scans the agents and starts the file watcher on their own threads.

    Every API route lives under /api. When the built web app is present (it is in the wheel), it is served for every
    other path; in development Vite serves it instead and this folder does not exist.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        given: Services | None = getattr(app.state, "services", None)
        if given is None:
            settings = load_settings()
            configure_logging(settings.log_level, settings.home / "logs")
            given = build_services(settings)
            app.state.services = given
        history_db.migrate(given.data.history_db, __version__)
        try:
            given.writes.recover()  # put right any change a crash cut off (SDD 8.6)
        except Exception as error:
            log.error("recovery_failed", error=f"{type(error).__name__}: {error}")
        auth = AuthService(given)
        app.state.auth = auth
        home_url = display_url(given.settings.server.host, given.settings.server.port)
        setup_url = auth.prepare(home_url)
        if setup_url:
            announce_setup(setup_url)
        launch.open_browser(f"{home_url}/setup" if setup_url else f"{home_url}/")
        auth.purge_expired()
        presence = Presence(given.data.run)
        background = Background(given, chores=[(SESSION_CLEANUP_S, auth.purge_expired), (BEAT_S, presence.beat)])
        app.state.background = background
        if start_background:
            presence.beat()  # from here on, a copy on another kernel does not start (SDD 14.1)
            background.start()
        try:
            yield
        finally:
            background.stop()
            presence.leave()
            given.jobs.shutdown()

    app = FastAPI(
        title="Tether.ai",
        version=__version__,
        docs_url=None,  # the interactive docs page loads its code from a CDN; this app talks to nothing outside
        redoc_url=None,
        openapi_url=None,  # served by system.router instead, behind the sign-in
        lifespan=lifespan,
    )
    errors.install(app)
    security.install(app)
    app.add_middleware(RequestIdMiddleware)
    if services is not None:
        app.state.services = services
    app.include_router(system.router, prefix="/api")
    app.include_router(auth_routes.router, prefix="/api")
    app.include_router(sessions.router, prefix="/api")
    app.include_router(search.router, prefix="/api")
    app.include_router(extensions.router, prefix="/api")
    app.include_router(accounts.router, prefix="/api")
    app.include_router(sharing.router, prefix="/api")
    app.include_router(sharing.downloads, prefix="/api")
    app.include_router(packages.router, prefix="/api")
    app.include_router(folders.router, prefix="/api")
    app.include_router(packages.uploads, prefix="/api")
    app.include_router(plans.writes, prefix="/api")
    app.include_router(plans.reads, prefix="/api")
    app.include_router(events.router, prefix="/api")
    if web_dist is not None and (web_dist / "index.html").is_file():
        mount_web_app(app, web_dist)
    return app
