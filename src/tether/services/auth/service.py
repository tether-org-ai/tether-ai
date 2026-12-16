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
    NoAdmin,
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
class AccountInfo:
    username: str
    created_at: str
    password_changed_at: str


@dataclass(frozen=True)
class AccountChange:
    account: AccountInfo
    username_changed: bool
    password_changed: bool
    other_sessions_ended: int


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

    def session_alive(self, session_id: str) -> bool:
        """Whether a signed-in session is still valid, without counting as activity (used by the event stream)."""
        with self.services.history() as conn:
            return self._sessions(conn).is_alive(session_id)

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

    # --- the account: username, password, sessions -------------------------------------------------------------

    def account(self) -> AccountInfo:
        with self.services.history() as conn:
            admin = AdminStore(conn).get()
        if admin is None:
            raise NoAdmin
        return AccountInfo(admin.username, admin.created_at, admin.password_changed_at)

    def change_account(
        self,
        session_id: str,
        current_password: str,
        *,
        new_username: str | None,
        new_password: str | None,
        address: str,
    ) -> AccountChange:
        """Change the username, the password or both. The current password is required and is checked under the same
        back-off as signing in, so a stolen session cannot be used to guess it. The new values are checked first (that
        needs no secret), then everything is written in one transaction; a new password ends every other session."""
        if new_username is None and new_password is None:
            raise ValueError("nothing to change")
        with self.services.history() as conn:
            before = AdminStore(conn).get()
        if before is None:  # pragma: no cover - a signed-in session implies an admin
            raise InvalidCredentials
        name = normalise_username(new_username) if new_username is not None else before.username  # UsernameError
        if new_password is not None:
            check_policy(new_password, name)  # PasswordPolicyError

        wait = self.throttle.begin(address)
        if wait > 0:
            log.warning("account_change_blocked", client=address, retry_after_s=round(wait))
            raise TooManyAttempts(wait)
        try:
            ended = self._apply_account_change(session_id, current_password, before, name, new_password)
        except InvalidCredentials:
            failure = self.throttle.fail(address)
            log.warning("account_change_refused", client=address, failures=failure.failures)
            raise
        except BaseException:
            self.throttle.abandon(address)
            raise
        self.throttle.succeed(address)
        username_changed = name != before.username
        if username_changed:
            log.info("username_changed", old=before.username, new=name, client=address)
        if new_password is not None:
            log.info("password_changed", username=name, sessions_ended=ended, client=address)
        return AccountChange(self.account(), username_changed, new_password is not None, ended)

    def _apply_account_change(
        self, session_id: str, current_password: str, before: Admin, name: str, new_password: str | None
    ) -> int:
        with self._hashing, self.services.history() as conn:
            store = AdminStore(conn)
            if not self.passwords.verify(before.password_hash, current_password).ok:
                raise InvalidCredentials
            new_hash = self.passwords.hash(new_password) if new_password is not None else None
            conn.execute("BEGIN IMMEDIATE")
            try:
                if name != before.username:
                    store.set_username(name)
                ended = 0
                if new_hash is not None:
                    store.set_password_hash(new_hash)
                    ended = self._sessions(conn).end_all(keep=session_id)
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return ended

    def reset_password(self, new_password: str) -> int:
        """Set a new password without the old one and end every session (SDD 11.2.4). Only code that already runs on
        this machine with the data folder's permissions calls this: the CLI, never a route. Returns how many sessions
        were ended. Raises NoAdmin, or PasswordPolicyError for a password that breaks the rules."""
        with self.services.history() as conn:
            admin = AdminStore(conn).get()
        if admin is None:
            raise NoAdmin
        check_policy(new_password, admin.username)
        with self._hashing:
            new_hash = self.passwords.hash(new_password)
        with self.services.history() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                AdminStore(conn).set_password_hash(new_hash)
                ended = self._sessions(conn).end_all()
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        log.warning("password_reset", username=admin.username, sessions_ended=ended, via="cli")
        return ended

    def list_sessions(self) -> list[Session]:
        with self.services.history() as conn:
            return self._sessions(conn).list()

    def end_session(self, session_id: str) -> bool:
        with self.services.history() as conn:
            return self._sessions(conn).end(session_id)

    def end_all_sessions(self) -> int:
        with self.services.history() as conn:
            return self._sessions(conn).end_all()
