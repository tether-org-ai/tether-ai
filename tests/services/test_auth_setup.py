from pathlib import Path

import pytest
from argon2 import PasswordHasher

from tether.adapters.registry import Registry
from tether.infra import history_db
from tether.infra.settings import Settings
from tether.services.auth.errors import AlreadySetUp, SetupCodeInvalid, UnattendedSetupError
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


def test_a_fresh_start_makes_a_code_and_a_url_that_carries_it(tmp_path: Path) -> None:
    auth, _ = make(tmp_path)
    url = auth.prepare("http://127.0.0.1:8765")
    assert url is not None
    assert url.startswith("http://127.0.0.1:8765/setup#code=")
    code = url.split("#code=")[1]
    assert len(code) >= 43
    assert auth.setup_required is True


def test_every_start_makes_a_new_code_until_the_admin_exists(tmp_path: Path) -> None:
    auth, _ = make(tmp_path)
    first, second = auth.prepare("http://x"), auth.prepare("http://x")
    assert first != second
    with pytest.raises(SetupCodeInvalid):
        auth.setup(str(first).split("#code=")[1], "yasser", GOOD)  # the earlier code no longer works


def test_setup_with_the_right_code_creates_the_admin_and_kills_the_code(tmp_path: Path) -> None:
    auth, services = make(tmp_path)
    code = str(auth.prepare("http://x")).split("#code=")[1]
    admin = auth.setup(code, "Yasser", GOOD)
    assert admin.username == "yasser"
    assert admin.password_hash.startswith("$argon2id$")
    assert GOOD not in admin.password_hash
    assert admin_row(services) == admin
    assert auth.setup_required is False
    with pytest.raises(AlreadySetUp):
        auth.setup(code, "second", GOOD)


def test_no_code_no_admin(tmp_path: Path) -> None:
    auth, services = make(tmp_path)
    auth.prepare("http://x")
    for code in ("", "wrong", "x" * 100):
        with pytest.raises(SetupCodeInvalid):
            auth.setup(code, "yasser", GOOD)
    assert admin_row(services) is None


def test_setup_without_having_prepared_has_no_code_to_match(tmp_path: Path) -> None:
    auth, services = make(tmp_path)
    with pytest.raises(SetupCodeInvalid):
        auth.setup("", "yasser", GOOD)
    assert admin_row(services) is None


def test_the_code_is_checked_before_the_password_so_nothing_leaks_to_a_stranger(tmp_path: Path) -> None:
    auth, _ = make(tmp_path)
    auth.prepare("http://x")
    with pytest.raises(SetupCodeInvalid):
        auth.setup("wrong", "yasser", "short")  # a weak password is not mentioned to someone without the code


def test_an_existing_admin_ends_setup_whatever_the_code(tmp_path: Path) -> None:
    auth, services = make(tmp_path)
    with services.history() as conn:
        AdminStore(conn).create("existing", "hash")
    assert auth.prepare("http://x") is None
    with pytest.raises(AlreadySetUp):
        auth.setup("anything", "yasser", GOOD)


def test_a_bad_username_or_password_keeps_the_code_so_the_user_can_try_again(tmp_path: Path) -> None:
    auth, services = make(tmp_path)
    code = str(auth.prepare("http://x")).split("#code=")[1]
    with pytest.raises(UsernameError):
        auth.setup(code, "no", GOOD)
    with pytest.raises(PasswordPolicyError):
        auth.setup(code, "yasser", "short")
    with pytest.raises(PasswordPolicyError):
        auth.setup(code, "yasser", "password1234")
    with pytest.raises(PasswordPolicyError):
        auth.setup(code, "yasser", "yasser-yasser-2026")
    assert admin_row(services) is None
    assert auth.setup(code, "yasser", GOOD).username == "yasser"


def test_unattended_setup_reads_the_password_from_a_file(tmp_path: Path) -> None:
    secret = tmp_path / "admin_password"
    secret.write_text(GOOD + "\n")
    auth, services = make(tmp_path, admin_username="Admin", admin_password_file=secret)
    assert auth.prepare("http://x") is None, "no setup screen and no code"
    admin = admin_row(services)
    assert admin is not None
    assert admin.username == "admin"  # type: ignore[attr-defined]
    assert CHEAP.verify(admin.password_hash, GOOD).ok is True  # type: ignore[attr-defined]
    assert auth.setup_required is False


def test_unattended_setup_does_nothing_when_the_admin_exists(tmp_path: Path) -> None:
    secret = tmp_path / "pw"
    secret.write_text(GOOD)
    auth, services = make(tmp_path, admin_username="admin", admin_password_file=secret)
    auth.prepare("http://x")
    secret.write_text("another long password!")
    assert auth.prepare("http://x") is None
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
        auth.prepare("http://x")
    assert admin_row(services) is None


def test_an_unacceptable_unattended_password_is_refused_and_never_echoed(tmp_path: Path) -> None:
    secret = tmp_path / "pw"
    secret.write_text("password1234")
    auth, _ = make(tmp_path, admin_username="admin", admin_password_file=secret)
    with pytest.raises(UnattendedSetupError) as caught:
        auth.prepare("http://x")
    assert "password1234" not in str(caught.value)
    assert "too common" in str(caught.value)
