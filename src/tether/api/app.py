"""Application factory (SDD section 11.1)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from tether import __version__
from tether.api import errors, security, system
from tether.api.request_id import RequestIdMiddleware
from tether.api.web import PACKAGED_WEB_DIST, mount_web_app
from tether.infra import history_db
from tether.infra.logs import configure_logging, get_logger
from tether.infra.settings import load_settings
from tether.services.background import Background
from tether.services.container import Services, build_services

log = get_logger(__name__)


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
        background = Background(given)
        app.state.background = background
        if start_background:
            background.start()
        try:
            yield
        finally:
            background.stop()

    app = FastAPI(
        title="Tether.ai",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    errors.install(app)
    security.install(app)
    app.add_middleware(RequestIdMiddleware)
    if services is not None:
        app.state.services = services
    app.include_router(system.router, prefix="/api")
    if web_dist is not None and (web_dist / "index.html").is_file():
        mount_web_app(app, web_dist)
    return app
