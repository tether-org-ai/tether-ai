"""One error shape for the whole API: RFC 9457 `application/problem+json` with a stable `code` (SDD 11.5).

The web app and scripts branch on `code`, never on the wording. An error that was not planned for answers 500
`INTERNAL_ERROR` with a request id and nothing else: no traceback, path or message reaches the client, and the
details go to the log under the same id. Validation errors never echo the values that were sent, because they may be
passwords.
"""

import sqlite3
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from tether.infra.logs import get_logger

log = get_logger(__name__)
PROBLEM_JSON = "application/problem+json"

# code -> (HTTP status, short title). New codes are added here and nowhere else.
CODES: dict[str, tuple[int, str]] = {
    "LIVE_TARGET": (409, "The agent is using a file the plan touches"),
    "HASH_CONFLICT": (409, "A file changed between plan and apply"),
    "PLAN_EXPIRED": (410, "The plan is older than 10 minutes; build it again"),
    "UNSUPPORTED": (422, "This agent cannot do that"),
    "READ_ONLY_MODE": (403, "The server was started read-only"),
    "WRITES_DISABLED": (403, "Changing agent files is switched off on this server"),
    "PATH_NOT_ALLOWED": (403, "The plan touches a file outside the agents' folders"),
    "NOT_WRITABLE": (403, "A folder the plan writes in is read-only"),
    "NO_SPACE": (507, "The disk has no room for the copy that makes undo possible"),
    "WRITE_LOCK_BUSY": (409, "Another change is being written"),
    "VERIFY_FAILED": (500, "The write was rolled back after the check"),
    "UNAUTHENTICATED": (401, "Sign in first"),
    "INVALID_CREDENTIALS": (401, "Wrong username or password"),
    "WRONG_CURRENT_PASSWORD": (403, "The current password is wrong"),
    "TOO_MANY_ATTEMPTS": (429, "Too many failed sign-in attempts"),
    "ALREADY_SET_UP": (409, "The admin account already exists"),
    "BAD_HOST": (400, "This host name is not allowed"),
    "BAD_ORIGIN": (403, "This request came from another origin"),
    "NOT_FOUND": (404, "Not found"),
    "METHOD_NOT_ALLOWED": (405, "Method not allowed"),
    "SESSION_UNREADABLE": (422, "The session could not be read"),
    "PACKAGE_INVALID": (422, "The package is damaged, or is not one Tether.ai can use"),
    "PACKAGE_TOO_LARGE": (413, "The package is larger than the limit"),
    "FOLDER_NOT_FOUND": (422, "The folder is not on this computer"),
    "INVALID_REQUEST": (422, "The request is not valid"),
    "HTTP_ERROR": (400, "The request failed"),
    "INDEX_REBUILDING": (503, "The search index was damaged and is being built again; try again in a moment"),
    "INDEX_REBUILD_FAILED": (500, "The search index could not be rebuilt"),
    "INTERNAL_ERROR": (500, "Something went wrong on the server"),
}
STATUS_CODES = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 401: "UNAUTHENTICATED"}


class Problem(BaseModel):
    """The body of every error response."""

    type: str = "about:blank"
    title: str
    status: int
    code: str
    detail: str | None = None
    instance: str | None = None
    request_id: str | None = None
    errors: list[dict[str, Any]] | None = None


class ApiError(Exception):
    """Raise this from a route or service to answer with a problem document."""

    def __init__(
        self,
        code: str,
        detail: str | None = None,
        *,
        headers: dict[str, str] | None = None,
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        if code not in CODES:
            raise KeyError(f"unknown error code {code!r}: add it to tether.api.errors.CODES")
        super().__init__(f"{code}: {detail or CODES[code][1]}")
        self.code, self.detail, self.headers, self.errors = code, detail, headers or {}, errors

    @property
    def status(self) -> int:
        return CODES[self.code][0]


def _request_id(request: Request) -> str | None:
    value = request.scope.get("state", {}).get("request_id")
    return value if isinstance(value, str) else None


def problem_response(
    request: Request,
    code: str,
    detail: str | None = None,
    *,
    errors: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    status, title = CODES[code]
    body = Problem(
        title=title,
        status=status,
        code=code,
        detail=detail,
        instance=request.url.path,
        request_id=_request_id(request),
        errors=errors,
    )
    out = dict(headers or {})
    if body.request_id:  # the outermost error middleware answers unexpected errors after ours has finished
        out["X-Request-ID"] = body.request_id
    return JSONResponse(body.model_dump(exclude_none=True), status_code=status, media_type=PROBLEM_JSON, headers=out)


async def _api_error(request: Request, exc: Exception) -> JSONResponse:
    error = cast(ApiError, exc)
    return problem_response(request, error.code, error.detail, headers=error.headers, errors=error.errors)


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    invalid = cast(RequestValidationError, exc)
    # Where and why, never what: the value may be a password.
    errors = [
        {"loc": [str(part) for part in e["loc"]], "message": e["msg"], "type": e["type"]} for e in invalid.errors()
    ]
    return problem_response(request, "INVALID_REQUEST", errors=errors)


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    failure = cast(StarletteHTTPException, exc)
    code = STATUS_CODES.get(failure.status_code, "HTTP_ERROR")
    response = problem_response(request, code, headers=dict(failure.headers or {}))
    if CODES[code][0] != failure.status_code:  # a status without its own code keeps its real number
        response.status_code = failure.status_code
    return response


async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
    log.error(
        "unhandled_error",
        request_id=_request_id(request),
        method=request.method,
        path=request.url.path,
        error_type=type(exc).__name__,
        exc_info=exc,
    )
    return problem_response(request, "INTERNAL_ERROR")


async def _database_error(request: Request, exc: Exception) -> JSONResponse:
    background = getattr(request.app.state, "background", None)
    if background is not None and await run_in_threadpool(background.repair, exc):
        return problem_response(request, "INDEX_REBUILDING")
    return await _unexpected(request, exc)


def install(app: FastAPI) -> None:
    app.add_exception_handler(sqlite3.DatabaseError, _database_error)
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected)
