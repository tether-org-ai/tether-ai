"""Single-admin authentication (SDD 11.2): setup now; sign-in sessions and the rest are added task by task."""

import hmac
import secrets
import threading

from tether.infra.logs import get_logger
from tether.services.auth.errors import AlreadySetUp, SetupCodeInvalid, UnattendedSetupError
from tether.services.auth.passwords import PasswordPolicyError, Passwords, check_policy
from tether.services.auth.store import Admin, AdminExists, AdminStore, UsernameError, normalise_username
from tether.services.container import Services

log = get_logger(__name__)
SETUP_CODE_BYTES = 32


class AuthService:
    def __init__(self, services: Services, passwords: Passwords | None = None) -> None:
        self.services = services
        self.passwords = passwords or Passwords()
        self._setup_code: str | None = None
        self._lock = threading.Lock()

    def has_admin(self) -> bool:
        with self.services.history() as conn:
            return AdminStore(conn).exists()

    @property
    def setup_required(self) -> bool:
        return self._setup_code is not None or not self.has_admin()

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
