"""Dependencies for routers: the one way a route reaches a service (SDD 11.1)."""

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request

from tether.api.errors import ApiError
from tether.api.security import MISSING
from tether.services.auth.service import AuthService
from tether.services.auth.sessions import COOKIE_NAME, Session
from tether.services.container import Services


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]


def get_auth(request: Request) -> AuthService:
    auth: AuthService = request.app.state.auth
    return auth


AuthDep = Annotated[AuthService, Depends(get_auth)]


def current_session(request: Request) -> Session | None:
    """The signed-in session of this request: the one the sign-in guard found, or a lookup of the cookie when the
    request did not pass through it (never the case for /api in the app itself). None when signed out."""
    found = request.scope.get("state", {}).get("session", MISSING)
    if found is not MISSING:
        session: Session | None = found
        return session
    auth: AuthService = request.app.state.auth
    return auth.resolve(request.cookies.get(COOKIE_NAME))


get_session = current_session
SessionDep = Annotated[Session | None, Depends(get_session)]


def require_session(session: SessionDep) -> Session:
    if session is None:
        raise ApiError("UNAUTHENTICATED", "Sign in first.")
    return session


SignedIn = Annotated[Session, Depends(require_session)]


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
