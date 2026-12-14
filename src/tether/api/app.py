"""Application factory (SDD section 11.1)."""

from fastapi import FastAPI

from tether import __version__
from tether.api import system


def create_app() -> FastAPI:
    """Build the FastAPI app. Every route lives under /api; the web app is served elsewhere."""
    app = FastAPI(
        title="Tether.ai",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.include_router(system.router, prefix="/api")
    return app
