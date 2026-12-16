"""Authentication routes (SDD 11.2, 11.3). Setup, sign-in and out, the account and its sessions."""

import math
from datetime import datetime

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from tether.api.deps import AuthDep, SignedIn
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
    _clear_cookie(response, request)


class AccountBody(BaseModel):
    username: str
    created_at: str
    password_changed_at: str


class ChangeBody(BaseModel):
    current_password: str = Field(max_length=1024)
    new_username: str | None = Field(default=None, max_length=100)
    new_password: str | None = Field(default=None, max_length=1024)


class ChangeResult(AccountBody):
    username_changed: bool
    password_changed: bool
    other_sessions_ended: int


class SessionBody(BaseModel):
    id: str
    """What identifies the session in this API: a hash of its cookie, which cannot be turned back into the cookie."""
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    user_agent: str | None
    client_addr: str | None
    current: bool


class EndedBody(BaseModel):
    ended: int


def _clear_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="strict", secure=is_secure(request))


@router.get("/account")
def get_account(_: SignedIn, auth: AuthDep) -> AccountBody:
    info = auth.account()
    return AccountBody(username=info.username, created_at=info.created_at, password_changed_at=info.password_changed_at)


@router.patch("/account")
def change_account(body: ChangeBody, request: Request, session: SignedIn, auth: AuthDep) -> ChangeResult:
    """Change the username, the password or both. The current password is required; a new password ends every other
    session. A wrong current password is `403`, not `401`, so the web app does not mistake it for an expired session."""
    if body.new_username is None and body.new_password is None:
        raise _invalid("new_password", "Give a new username, a new password, or both.", "nothing_to_change")
    try:
        change = auth.change_account(
            session.id,
            body.current_password,
            new_username=body.new_username,
            new_password=body.new_password,
            address=throttle_key(request),
        )
    except TooManyAttempts as exc:
        seconds = math.ceil(exc.retry_after)
        raise ApiError(
            "TOO_MANY_ATTEMPTS",
            f"Too many failed attempts. Try again in {seconds} seconds.",
            headers={"Retry-After": str(seconds)},
        ) from None
    except InvalidCredentials:
        raise ApiError("WRONG_CURRENT_PASSWORD", "The current password is wrong.") from None
    except UsernameError as exc:
        raise _invalid("new_username", str(exc), "username") from None
    except PasswordPolicyError as exc:
        raise _invalid("new_password", str(exc), f"password.{exc.reason}") from None
    account = change.account
    return ChangeResult(
        username=account.username,
        created_at=account.created_at,
        password_changed_at=account.password_changed_at,
        username_changed=change.username_changed,
        password_changed=change.password_changed,
        other_sessions_ended=change.other_sessions_ended,
    )


@router.get("/sessions")
def list_sessions(session: SignedIn, auth: AuthDep) -> list[SessionBody]:
    """Every live sign-in, newest activity first, with a flag on the one making this request."""
    return [
        SessionBody(
            id=s.id,
            created_at=s.created_at,
            last_seen_at=s.last_seen_at,
            expires_at=s.expires_at,
            user_agent=s.user_agent,
            client_addr=s.client_addr,
            current=s.id == session.id,
        )
        for s in auth.list_sessions()
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def end_session(session_id: str, request: Request, response: Response, session: SignedIn, auth: AuthDep) -> None:
    """End one sign-in. Ending the current one signs this browser out."""
    if not auth.end_session(session_id):
        raise ApiError("NOT_FOUND", "No such session.")
    log.info("session_ended", session=session_id[:8], by=session.id[:8], client=client_ip(request))
    if session_id == session.id:
        _clear_cookie(response, request)


@router.delete("/sessions")
def end_all_sessions(request: Request, response: Response, session: SignedIn, auth: AuthDep) -> EndedBody:
    """Sign out everywhere, this browser included."""
    ended = auth.end_all_sessions()
    log.info("sessions_ended_all", count=ended, by=session.id[:8], client=client_ip(request))
    _clear_cookie(response, request)
    return EndedBody(ended=ended)
