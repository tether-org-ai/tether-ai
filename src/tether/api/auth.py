"""Authentication routes (SDD 11.2, 11.3). Setup is here; sign-in, sessions and the account arrive task by task."""

import math

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from tether.api.deps import AuthDep
from tether.api.errors import ApiError
from tether.api.security import client_ip, is_secure, throttle_key
from tether.infra.logs import get_logger
from tether.services.auth.errors import AlreadySetUp, InvalidCredentials, SetupCodeInvalid, TooManyAttempts
from tether.services.auth.passwords import PasswordPolicyError
from tether.services.auth.sessions import COOKIE_NAME
from tether.services.auth.store import UsernameError

log = get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


class SetupBody(BaseModel):
    code: str = Field(max_length=200)
    username: str = Field(max_length=100)
    password: str = Field(max_length=1024)


class SetupResult(BaseModel):
    username: str


class LoginBody(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=1024)


class AuthStatusBody(BaseModel):
    setup_required: bool
    authenticated: bool
    username: str | None


def set_session_cookie(response: Response, request: Request, token: str, max_age: int) -> None:
    """HttpOnly (no script can read it), SameSite=Strict (never sent on a cross-site request), Secure over HTTPS."""
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=max_age,
        path="/",
        httponly=True,
        samesite="strict",
        secure=is_secure(request),
    )


def _invalid(field: str, message: str, kind: str) -> ApiError:
    return ApiError("INVALID_REQUEST", message, errors=[{"loc": ["body", field], "message": message, "type": kind}])


@router.post("/setup")
def setup(body: SetupBody, request: Request, response: Response, auth: AuthDep) -> SetupResult:
    """Create the admin. Needs the one-time code the server printed at start-up; `409` once the admin exists."""
    try:
        admin = auth.setup(body.code, body.username, body.password)
    except AlreadySetUp:
        raise ApiError("ALREADY_SET_UP", "The admin account already exists.") from None
    except SetupCodeInvalid:
        log.warning("setup_refused", client=client_ip(request))
        raise ApiError("SETUP_CODE_INVALID", "Use the setup link printed when the server started.") from None
    except UsernameError as exc:
        raise _invalid("username", str(exc), "username") from None
    except PasswordPolicyError as exc:
        raise _invalid("password", str(exc), f"password.{exc.reason}") from None
    token, _ = auth.open_session(request.headers.get("user-agent"), client_ip(request))
    set_session_cookie(response, request, token, auth.cookie_max_age)
    log.info("setup_done", username=admin.username, client=client_ip(request))
    return SetupResult(username=admin.username)


@router.get("/status")
def status(request: Request, auth: AuthDep) -> AuthStatusBody:
    """Where the web app starts: set up, sign in, or carry on. Needs no sign-in."""
    state = auth.status(request.cookies.get(COOKIE_NAME))
    return AuthStatusBody(
        setup_required=state.setup_required, authenticated=state.authenticated, username=state.username
    )


@router.post("/login")
def login(body: LoginBody, request: Request, response: Response, auth: AuthDep) -> SetupResult:
    """Sign in. One answer for a wrong username and a wrong password."""
    client = client_ip(request)
    try:
        result = auth.login(
            body.username,
            body.password,
            request.headers.get("user-agent"),
            client,
            origin=throttle_key(request),
        )
    except TooManyAttempts as exc:
        seconds = math.ceil(exc.retry_after)
        raise ApiError(
            "TOO_MANY_ATTEMPTS",
            f"Too many failed sign-in attempts. Try again in {seconds} seconds.",
            headers={"Retry-After": str(seconds)},
        ) from None
    except InvalidCredentials:
        raise ApiError("INVALID_CREDENTIALS", "Wrong username or password.") from None
    set_session_cookie(response, request, result.token, auth.cookie_max_age)
    return SetupResult(username=result.username)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, auth: AuthDep) -> None:
    """End this session and clear the cookie. Signing out twice is fine."""
    auth.logout(request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="strict", secure=is_secure(request))
