from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from tests.api.test_login import CHEAP, GOOD
from tether.adapters.registry import Registry
from tether.api.app import create_app
from tether.cli import app as cli
from tether.infra import history_db
from tether.infra.settings import Settings
from tether.services.auth.passwords import check_policy, generate_password
from tether.services.auth.sessions import SessionStore
from tether.services.auth.store import AdminStore
from tether.services.container import Services, build_services

runner = CliRunner()
NEW = "a brand new long passphrase"  # gitleaks:allow


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "tether-home"
    monkeypatch.setenv("TETHER_HOME", str(path))
    return path


def with_admin(home: Path) -> Services:
    services = build_services(Settings(home=home), Registry())
    history_db.migrate(services.data.history_db, "0.0.0")
    with services.history() as conn:
        AdminStore(conn).create("yasser", CHEAP.hash(GOOD))
    return services


def sign_in_somewhere(services: Services, times: int = 2) -> None:
    from datetime import timedelta

    with services.history() as conn:
        store = SessionStore(conn, idle=timedelta(hours=12), absolute=timedelta(days=30))
        for i in range(times):
            store.create(f"browser {i}", "203.0.113.5")


def sessions_left(services: Services) -> int:
    with services.history() as conn:
        return int(conn.execute("SELECT count(*) FROM auth_sessions").fetchone()[0])


def test_without_a_data_folder_there_is_nothing_to_show_and_nothing_gets_made(home: Path) -> None:
    for command in (["admin", "show"], ["admin", "reset-password", "--generate"]):
        result = runner.invoke(cli, command)
        assert result.exit_code == 1
        assert "no admin yet" in result.output.lower()
    assert not home.exists(), "looking must not create the data folder"


def test_a_data_folder_without_an_admin_says_so(home: Path) -> None:
    services = build_services(Settings(home=home), Registry())
    history_db.migrate(services.data.history_db, "0.0.0")
    result = runner.invoke(cli, ["admin", "show"])
    assert result.exit_code == 1
    assert "no admin yet" in result.output.lower()
    result = runner.invoke(cli, ["admin", "reset-password", "--generate"])
    assert result.exit_code == 1


def test_show_prints_the_username_and_the_dates_but_never_the_hash(home: Path) -> None:
    services = with_admin(home)
    sign_in_somewhere(services, 3)
    result = runner.invoke(cli, ["admin", "show"])
    assert result.exit_code == 0
    assert "yasser" in result.output
    assert "Password changed" in result.output
    assert "3 session(s)" in result.output
    assert "$argon2" not in result.output


def test_reset_asks_for_the_password_hidden_changes_it_and_signs_everyone_out(home: Path) -> None:
    services = with_admin(home)
    sign_in_somewhere(services, 2)
    result = runner.invoke(cli, ["admin", "reset-password"], input=f"{NEW}\n{NEW}\n")
    assert result.exit_code == 0, result.output
    assert "2 session(s) were ended" in result.output
    assert NEW not in result.output, "a hidden prompt does not echo, and nothing prints it back"
    assert sessions_left(services) == 0
    with services.history() as conn:
        admin = AdminStore(conn).get()
    assert admin is not None
    assert CHEAP.verify(admin.password_hash, NEW).ok is True
    assert CHEAP.verify(admin.password_hash, GOOD).ok is False


def test_generate_makes_a_strong_password_prints_it_once_and_it_works(home: Path) -> None:
    services = with_admin(home)
    result = runner.invoke(cli, ["admin", "reset-password", "--generate"])
    assert result.exit_code == 0, result.output
    printed = next(line for line in result.output.splitlines() if line.startswith("New password: "))
    password = printed.removeprefix("New password: ").strip()
    assert len(password) >= 24
    check_policy(password, "yasser")
    with services.history() as conn:
        admin = AdminStore(conn).get()
    assert admin is not None
    assert CHEAP.verify(admin.password_hash, password).ok is True


def test_a_weak_password_is_refused_and_nothing_changes(home: Path) -> None:
    services = with_admin(home)
    sign_in_somewhere(services, 2)
    result = runner.invoke(cli, ["admin", "reset-password"], input="tiny-pw\ntiny-pw\n")
    assert result.exit_code == 1
    assert "not acceptable" in result.output
    assert "tiny-pw" not in result.output
    assert sessions_left(services) == 2, "a refused reset signs nobody out"
    with services.history() as conn:
        admin = AdminStore(conn).get()
    assert admin is not None
    assert CHEAP.verify(admin.password_hash, GOOD).ok is True


def test_a_password_that_contains_the_username_is_refused(home: Path) -> None:
    with_admin(home)
    result = runner.invoke(cli, ["admin", "reset-password"], input="yasser is my passphrase\nyasser is my passphrase\n")
    assert result.exit_code == 1
    assert "username" in result.output


def test_the_reset_is_logged_to_the_log_file_without_the_password(home: Path) -> None:
    import json

    with_admin(home)
    result = runner.invoke(cli, ["admin", "reset-password"], input=f"{NEW}\n{NEW}\n")
    assert result.exit_code == 0, result.output
    text = "\n".join(f.read_text() for f in (home / "logs").iterdir() if f.is_file())
    entries = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
    reset = [e for e in entries if e.get("event") == "password_reset"]
    assert len(reset) == 1
    assert (reset[0]["username"], reset[0]["via"]) == ("yasser", "cli")
    assert NEW not in text
    assert NEW not in result.output


def test_generated_passwords_always_pass_the_policy_and_differ() -> None:
    made = {generate_password() for _ in range(25)}
    assert len(made) == 25
    for password in made:
        check_policy(password)


def test_generate_skips_a_candidate_the_policy_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    candidates = iter(["aaaaaaaaaaaaaaaaaaaaaaaa", "k3J9-xQp2LmZ8vRt5NbW7cYd"])
    monkeypatch.setattr("tether.services.auth.passwords.secrets.token_urlsafe", lambda _n: next(candidates))
    assert generate_password() == "k3J9-xQp2LmZ8vRt5NbW7cYd"


def test_ac_15_after_a_reset_the_old_password_and_every_earlier_sign_in_stop_working(home: Path) -> None:
    """The last sentence of SRS AC-15, against a running app and the real command."""
    services = with_admin(home)
    app = create_app(web_dist=None, services=services, start_background=False)
    body = {"username": "yasser", "password": GOOD}
    with TestClient(app, base_url="http://localhost") as one, TestClient(app, base_url="http://localhost") as two:
        app.state.auth.passwords = CHEAP
        assert one.post("/api/auth/login", json=body).status_code == 200
        assert two.post("/api/auth/login", json=body).status_code == 200
        assert one.get("/api/auth/account").status_code == 200
        result = runner.invoke(cli, ["admin", "reset-password"], input=f"{NEW}\n{NEW}\n")
        assert result.exit_code == 0, result.output
        assert one.get("/api/auth/account").status_code == 401, "an earlier sign-in is gone"
        assert two.get("/api/auth/account").status_code == 401
        assert one.post("/api/auth/login", json=body).status_code == 401, "so is the old password"
        assert one.post("/api/auth/login", json={"username": "yasser", "password": NEW}).status_code == 200
