"""Read-only mode (SDD 19.2): with `tether serve --read-only` every plan and apply route answers 403 READ_ONLY_MODE.

A route that changes something is declared on `write_router()`, which carries the check as a dependency. Nothing else
decides: there is no list of paths to keep in sync, only a test that finds write-looking routes without the check.
"""

import re

from fastapi import APIRouter, Depends, FastAPI, Request

from tether.api.errors import ApiError
from tether.services.container import Services


def writes_allowed(request: Request) -> None:
    services: Services = request.app.state.services
    if services.settings.read_only:
        raise ApiError("READ_ONLY_MODE", "The server was started with --read-only, so it makes no changes.")
    if not services.settings.enable_writes:
        raise ApiError(
            "WRITES_DISABLED", "Changing agent files is switched off here. Remove TETHER_ENABLE_WRITES=0 to allow it."
        )


def not_read_only(request: Request) -> None:
    """For a route that makes a file or sends text out, but changes nothing an agent owns: only read-only mode stops
    it."""
    services: Services = request.app.state.services
    if services.settings.read_only:
        raise ApiError("READ_ONLY_MODE", "The server was started with --read-only, so it makes no changes.")


def file_router(**kwargs: object) -> APIRouter:
    """A router whose routes make a file for the person (a download) and are refused in read-only mode."""
    return APIRouter(dependencies=[Depends(not_read_only)], **kwargs)  # type: ignore[arg-type]


def write_router(**kwargs: object) -> APIRouter:
    """A router whose routes refuse to run in read-only mode."""
    return APIRouter(dependencies=[Depends(writes_allowed)], **kwargs)  # type: ignore[arg-type]


# Paths that plan or apply a change (SDD 11.3). Every method under /api/plans and /api/batches counts, because a
# plan is part of the change; elsewhere only the methods that are not GET do.
EVERY_METHOD = re.compile(r"^/api/(plans|batches)(/|$)")
CHANGING_METHOD = (
    re.compile(r"/apply$"),
    re.compile(r"/undo$"),
    re.compile(r"^/api/packages$"),
    re.compile(r"^/api/sessions/\{[^/}]+\}/share$"),
    re.compile(r"/handoff/model$"),
    re.compile(r"^/api/sync/"),
)
HTTP_METHODS = ("get", "put", "post", "delete", "patch")


def write_looking_routes(app: FastAPI) -> list[tuple[str, str]]:
    """(METHOD, path) for every documented route that plans or applies a change, from the OpenAPI document.

    Using the public schema keeps this independent of how FastAPI stores included routers. The route-table test calls
    each of these in read-only mode and expects 403 READ_ONLY_MODE, so a write route declared on a plain router is
    caught the day it is added.
    """
    found = []
    for path, operations in app.openapi()["paths"].items():
        for method in (m for m in HTTP_METHODS if m in operations):
            if EVERY_METHOD.search(path) or (method != "get" and any(p.search(path) for p in CHANGING_METHOD)):
                found.append((method.upper(), path))
    return sorted(found)
