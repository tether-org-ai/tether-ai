"""Application factory (SDD section 11.1)."""

from pathlib import Path

from fastapi import FastAPI

from tether import __version__
from tether.api import system
from tether.api.web import PACKAGED_WEB_DIST, mount_web_app
from tether.services.container import Services


def create_app(web_dist: Path | None = PACKAGED_WEB_DIST, services: Services | None = None) -> FastAPI:
    """Build the FastAPI app. Routers reach services only through `tether.api.deps`; `services` is built by the
    start-up when it is not given.

    Every API route lives under /api. When the built web app is present (it is
    in the wheel), it is served for every other path; in development Vite
    serves it instead and this folder does not exist.
    """
    app = FastAPI(
        title="Tether.ai",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    if services is not None:
        app.state.services = services
    app.include_router(system.router, prefix="/api")
    if web_dist is not None and (web_dist / "index.html").is_file():
        mount_web_app(app, web_dist)
    return app
