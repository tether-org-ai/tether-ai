"""System routes. /api/health needs no sign-in and reveals only the status and version (SDD 19.3)."""

from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from tether import __version__

router = APIRouter(tags=["system"])


class Health(BaseModel):
    status: Literal["ok"]
    version: str


@router.get("/health")
def health() -> Health:
    return Health(status="ok", version=__version__)


@router.get("/openapi.json", include_in_schema=False)
def openapi_document(request: Request) -> dict[str, Any]:
    """The API description. It is behind the sign-in like the rest, and nothing is fetched from the internet."""
    document: dict[str, Any] = request.app.openapi()
    return document
