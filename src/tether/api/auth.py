"""Authentication routes (SDD 11.2, 11.3). Setup is here; sign-in, sessions and the account arrive task by task."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from tether.api.deps import AuthDep
from tether.api.errors import ApiError
from tether.api.security import client_ip
from tether.infra.logs import get_logger
from tether.services.auth.errors import AlreadySetUp, SetupCodeInvalid
from tether.services.auth.passwords import PasswordPolicyError
from tether.services.auth.store import UsernameError

log = get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


class SetupBody(BaseModel):
    code: str = Field(max_length=200)
    username: str = Field(max_length=100)
    password: str = Field(max_length=1024)


class SetupResult(BaseModel):
    username: str


def _invalid(field: str, message: str, kind: str) -> ApiError:
    return ApiError("INVALID_REQUEST", message, errors=[{"loc": ["body", field], "message": message, "type": kind}])


@router.post("/setup")
def setup(body: SetupBody, request: Request, auth: AuthDep) -> SetupResult:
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
    log.info("setup_done", username=admin.username, client=client_ip(request))
    return SetupResult(username=admin.username)
