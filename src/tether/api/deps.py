"""Dependencies for routers: the one way a route reaches a service (SDD 11.1)."""

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request

from tether.services.auth.service import AuthService
from tether.services.container import Services


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]


def get_auth(request: Request) -> AuthService:
    auth: AuthService = request.app.state.auth
    return auth


AuthDep = Annotated[AuthService, Depends(get_auth)]


def get_index(services: ServicesDep) -> Iterator[sqlite3.Connection]:
    """An index connection for this request, closed afterwards."""
    with services.index() as conn:
        yield conn


IndexDep = Annotated[sqlite3.Connection, Depends(get_index)]


def get_history(services: ServicesDep) -> Iterator[sqlite3.Connection]:
    """A history.db connection for this request, closed afterwards."""
    with services.history() as conn:
        yield conn


HistoryDep = Annotated[sqlite3.Connection, Depends(get_history)]
