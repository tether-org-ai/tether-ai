from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from argon2 import PasswordHasher

from tether.adapters.registry import Registry
from tether.infra import history_db
from tether.infra.settings import Settings
from tether.services.auth.errors import AlreadySetUp, UnattendedSetupError
from tether.services.auth.passwords import PasswordPolicyError, Passwords
from tether.services.auth.service import AuthService
from tether.services.auth.store import AdminStore, UsernameError
from tether.services.container import Services, build_services

CHEAP = Passwords(PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))
GOOD = "correct horse battery staple"


def make(tmp_path: Path, **settings: object) -> tuple[AuthService, Services]:
    services = build_services(Settings(home=tmp_path / "h", **settings), Registry())  # type: ignore[arg-type]
    history_db.migrate(services.data.history_db, "0.0.0")
    return AuthService(services, CHEAP), services


def admin_row(services: Services) -> object:
    with services.history() as conn:
        return AdminStore(conn).get()


def test_a_fresh_start_needs_setup(tmp_path: Path) -> None:
    auth, services = make(tmp_path)
    assert auth.prepare() is True
    assert auth.setup_required is True
    assert admin_row(services) is None


def test_setup_creates_the_admin_from_a_username_and_a_password(tmp_path: Path) -> None:
    auth, services = make(tmp_path)
    auth.prepare()
    admin = auth.setup("Yasser", GOOD)
    assert admin.username == "yasser"
    assert admin.password_hash.startswith("$argon2id$")
    assert GOOD not in admin.password_hash
    assert admin_row(services) == admin
    assert auth.setup_required is False


def test_an_existing_admin_ends_setup_for_good(tmp_path: Path) -> None:
    auth, services = make(tmp_path)
    first = auth.setup("yasser", GOOD)
    assert auth.prepare() is False, "nothing to set up at the next start"
    with pytest.raises(AlreadySetUp):
        auth.setup("second", GOOD)
    with pytest.raises(AlreadySetUp):
        auth.setup("second", "short")  # the password rules are not even looked at
    assert admin_row(services) == first


def test_two_setups_at_once_create_one_admin(tmp_path: Path) -> None:
    auth, services = make(tmp_path)

    def attempt(name: str) -> str | None:
        try:
            return auth.setup(name, GOOD).username
        except AlreadySetUp:
            return None

    with ThreadPoolExecutor(8) as pool:
        created = [name for name in pool.map(attempt, [f"admin-{n}" for n in range(8)]) if name]
    assert len(created) == 1
    assert admin_row(services).username == created[0]  # type: ignore[attr-defined]


def test_after_a_bad_username_or_password_the_user_can_try_again(tmp_path: Path) -> None:
    auth, services = make(tmp_path)
    auth.prepare()
    with pytest.raises(UsernameError):
        auth.setup("no", GOOD)
    for weak in ("short", "password1234", "yasser-yasser-2026"):
        with pytest.raises(PasswordPolicyError):
            auth.setup("yasser", weak)
    assert admin_row(services) is None
    assert auth.setup("yasser", GOOD).username == "yasser"


def test_unattended_setup_reads_the_password_from_a_file(tmp_path: Path) -> None:
    secret = tmp_path / "admin_password"
    secret.write_text(GOOD + "\n")
    auth, services = make(tmp_path, admin_username="Admin", admin_password_file=secret)
    assert auth.prepare() is False, "no setup screen"
    admin = admin_row(services)
    assert admin is not None
    assert admin.username == "admin"  # type: ignore[attr-defined]
    assert CHEAP.verify(admin.password_hash, GOOD).ok is True  # type: ignore[attr-defined]
    assert auth.setup_required is False


def test_unattended_setup_does_nothing_when_the_admin_exists(tmp_path: Path) -> None:
    secret = tmp_path / "pw"
    secret.write_text(GOOD)
    auth, services = make(tmp_path, admin_username="admin", admin_password_file=secret)
    auth.prepare()
    secret.write_text("another long password!")
    assert auth.prepare() is False
    assert CHEAP.verify(admin_row(services).password_hash, GOOD).ok is True  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"admin_username": "admin"},
        {"admin_password_file": Path("/nonexistent/secret")},
        {"admin_username": "admin", "admin_password_file": Path("/nonexistent/secret")},
    ],
)
def test_unattended_setup_that_cannot_work_stops_the_start_instead_of_falling_back(
    tmp_path: Path, kwargs: dict[str, object]
) -> None:
    auth, services = make(tmp_path, **kwargs)
    with pytest.raises(UnattendedSetupError):
        auth.prepare()
    assert admin_row(services) is None


def test_an_unacceptable_unattended_password_is_refused_and_never_echoed(tmp_path: Path) -> None:
    secret = tmp_path / "pw"
    secret.write_text("password1234")
    auth, _ = make(tmp_path, admin_username="admin", admin_password_file=secret)
    with pytest.raises(UnattendedSetupError) as caught:
        auth.prepare()
    assert "password1234" not in str(caught.value)
    assert "too common" in str(caught.value)
