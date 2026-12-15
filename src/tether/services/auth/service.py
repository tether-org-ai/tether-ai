"""Single-admin authentication (SDD 11.2): setup now; sign-in sessions and the rest are added task by task."""

import hmac
import secrets
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from tether.infra.logs import get_logger
from tether.services.auth.errors import (
    AlreadySetUp,
    InvalidCredentials,
    SetupCodeInvalid,
    TooManyAttempts,
    UnattendedSetupError,
)
from tether.services.auth.passwords import PasswordPolicyError, Passwords, check_policy
from tether.services.auth.sessions import Session, SessionStore, utcnow
from tether.services.auth.store import Admin, AdminExists, AdminStore, UsernameError, normalise_username
from tether.services.auth.throttle import LoginThrottle
from tether.services.container import Services

log = get_logger(__name__)
SETUP_CODE_BYTES = 32
MAX_CONCURRENT_HASHES = 4  # Argon2id takes tens of MiB each; a flood of sign-ins must queue, not exhaust memory
UNKNOWN_ADDRESS = "unknown"


@dataclass(frozen=True)
class Login:
    token: str
    """The cookie value. Shown to the browser once and never stored."""
    session: Session
    username: str


@dataclass(frozen=True)
class AuthStatus:
    setup_required: bool
    authenticated: bool
    username: str | None


class AuthService:
    def __init__(
        self,
        services: Services,
        passwords: Passwords | None = None,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.services = services
        self.passwords = passwords or Passwords()
        self.clock = clock
        self.throttle = LoginThrottle()
        self._hashing = threading.BoundedSemaphore(MAX_CONCURRENT_HASHES)
        self._setup_code: str | None = None
        self._lock = threading.Lock()

    def has_admin(self) -> bool:
        with self.services.history() as conn:
            return AdminStore(conn).exists()

    @property
    def setup_required(self) -> bool:
        return self._setup_code is not None or not self.has_admin()

    def _sessions(self, conn: sqlite3.Connection) -> SessionStore:
        settings = self.services.settings.auth
        return SessionStore(
            conn,
            idle=timedelta(hours=settings.idle_timeout_hours),
            absolute=timedelta(days=settings.session_max_days),
            clock=self.clock,
        )

    @property
    def cookie_max_age(self) -> int:
        """The cookie lives as long as a session can, in seconds."""
        return self.services.settings.auth.session_max_days * 86400

    # --- first run ---------------------------------------------------------------------------------------------

    def prepare(self, base_url: str) -> str | None:
        """Called at every start. Without an admin: create one from the password file when the settings ask for it
        (returns None), or make a one-time setup code and return the URL that carries it. With an admin: None."""
        if self.has_admin():
            self._setup_code = None
            return None
        settings = self.services.settings
        if settings.admin_username or settings.admin_password_file:
            self._create_unattended()
            return None
        code = secrets.token_urlsafe(SETUP_CODE_BYTES)
        with self._lock:
            self._setup_code = code
        return f"{base_url}/setup#code={code}"

    def setup(self, code: str, username: str, password: str) -> Admin:
        """Create the admin. Order matters: an existing admin ends the matter (409) whatever the code is; then the
        code is checked, in constant time; only then are the username and password looked at."""
        with self._lock:
            with self.services.history() as conn:
                store = AdminStore(conn)
                if store.exists():
                    raise AlreadySetUp
                expected = self._setup_code
                if expected is None or not hmac.compare_digest(code.encode(), expected.encode()):
                    raise SetupCodeInvalid
                name = normalise_username(username)  # raises UsernameError
                check_policy(password, name)  # raises PasswordPolicyError
                try:
                    admin = store.create(name, self.passwords.hash(password))
                except AdminExists as exc:  # pragma: no cover - the lock and the check above make this a formality
                    raise AlreadySetUp from exc
            self._setup_code = None  # the code dies with the admin
        return admin

    def _create_unattended(self) -> None:
        settings = self.services.settings
        if not (settings.admin_username and settings.admin_password_file):
            raise UnattendedSetupError(
                "Set both TETHER_ADMIN_USERNAME and TETHER_ADMIN_PASSWORD_FILE (or neither): "
                "the password is read from a file so that it never shows up in `ps` or `docker inspect`."
            )
        path = settings.admin_password_file
        try:
            password = path.read_text(encoding="utf-8").rstrip("\r\n")
        except OSError as exc:
            raise UnattendedSetupError(f"Cannot read the admin password file {path}: {exc.strerror}.") from exc
        try:
            name = normalise_username(settings.admin_username)
            check_policy(password, name)
        except (UsernameError, PasswordPolicyError) as exc:
            raise UnattendedSetupError(
                f"TETHER_ADMIN_USERNAME / the password file {path} are not acceptable: {exc}"
            ) from exc
        with self.services.history() as conn:
            AdminStore(conn).create(name, self.passwords.hash(password))
        log.info("admin_created_unattended", username=name)

    # --- signing in and out ------------------------------------------------------------------------------------

    def open_session(self, user_agent: str | None, client_addr: str | None) -> tuple[str, Session]:
        """Start a session for the admin without a password: used right after setup, when they just chose one."""
        with self.services.history() as conn:
            return self._sessions(conn).create(user_agent, client_addr)

    def login(
        self,
        username: str,
        password: str,
        user_agent: str | None,
        client_addr: str | None,
        *,
        origin: str | None = None,
    ) -> Login:
        """Check the credentials and start a session.

        A blocked address or a blocked server is refused first, before any hashing, and the check reserves a slot in
        the same step so parallel requests cannot all slip through before the first failure is counted. A wrong
        username and a wrong password then raise the same error after the same amount of work, and an outdated
        password hash is replaced while the password is at hand.

        `client_addr` is who to record and show; `origin` is the key the back-off counts by (it differs only for a
        request that came through a proxy we were not told to trust, see `api.security.throttle_key`)."""
        address = origin or client_addr or UNKNOWN_ADDRESS
        wait = self.throttle.begin(address)
        if wait > 0:
            log.warning("login_blocked", client=address, retry_after_s=round(wait))
            raise TooManyAttempts(wait)
        try:
            login = self._check_credentials(username, password, user_agent, client_addr)
        except InvalidCredentials:
            failure = self.throttle.fail(address)
            log.warning(
                "login_failed",
                client=address,
                failures=failure.failures,
                wait_s=round(failure.wait_s),
                global_block=failure.global_block,
            )
            raise
        except BaseException:
            self.throttle.abandon(address)  # an error of ours is not a wrong password: give the slot back
            raise
        self.throttle.succeed(address)
        log.info("login_ok", username=login.username, client=address)
        return login

    def _check_credentials(
        self, username: str, password: str, user_agent: str | None, client_addr: str | None
    ) -> Login:
        with self._hashing, self.services.history() as conn:
            store = AdminStore(conn)
            admin = store.get()
            if admin is None or admin.username != username.strip().lower():
                self.passwords.verify_nothing(password)  # as slow as a real check
                raise InvalidCredentials
            verified = self.passwords.verify(admin.password_hash, password)
            if not verified.ok:
                raise InvalidCredentials
            if verified.new_hash:
                store.set_password_hash(verified.new_hash, changed=False)
            token, session = self._sessions(conn).create(user_agent, client_addr)
        return Login(token, session, admin.username)

    def resolve(self, token: str | None) -> Session | None:
        """The live session for a cookie value, or None."""
        with self.services.history() as conn:
            return self._sessions(conn).resolve(token)

    def logout(self, token: str | None) -> None:
        with self.services.history() as conn:
            sessions = self._sessions(conn)
            session = sessions.resolve(token)
            if session:
                sessions.end(session.id)

    def purge_expired(self) -> int:
        """Delete sessions past their idle or absolute limit (at start-up and once an hour)."""
        with self.services.history() as conn:
            return self._sessions(conn).purge_expired()

    def status(self, token: str | None) -> AuthStatus:
        with self.services.history() as conn:
            admin = AdminStore(conn).get()
            session = self._sessions(conn).resolve(token) if admin else None
        return AuthStatus(
            setup_required=admin is None,
            authenticated=session is not None,
            username=admin.username if session and admin else None,
        )
