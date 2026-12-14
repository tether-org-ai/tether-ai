"""System routes. /api/health needs no sign-in and reveals only the status and version (SDD 19.3)."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from tether import __version__

router = APIRouter(tags=["system"])


class Health(BaseModel):
    status: Literal["ok"]
    version: str


@router.get("/health")
def health() -> Health:
    return Health(status="ok", version=__version__)
