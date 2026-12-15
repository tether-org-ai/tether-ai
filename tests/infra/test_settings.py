from pathlib import Path

import pytest
from pydantic import ValidationError

from tether.infra.settings import load_settings


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("TETHER_SERVER__PORT", "TETHER_LOG_LEVEL", "TETHER_DEV_HOME"):
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "tether-home"
    home.mkdir()
    monkeypatch.setenv("TETHER_HOME", str(home))
    return home


def test_defaults(home: Path) -> None:
    settings = load_settings()
    assert settings.home == home
    assert settings.server.host == "127.0.0.1"
    assert settings.server.port == 8765
    assert settings.config_file == home / "config.toml"


def test_config_file_then_env_then_flags(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (home / "config.toml").write_text('log_level = "DEBUG"\n[server]\nport = 9000\nopen_browser = false\n')
    assert load_settings().server.port == 9000
    assert load_settings().server.open_browser is False
    assert load_settings().log_level == "DEBUG"

    monkeypatch.setenv("TETHER_SERVER__PORT", "9100")
    assert load_settings().server.port == 9100

    assert load_settings(log_level="ERROR").log_level == "ERROR"


def test_profiles_and_adapters_from_toml(home: Path) -> None:
    (home / "config.toml").write_text(
        '[[profiles]]\nagent = "claude"\npath = "~/.claude-work"\nlabel = "Work (Max)"\n'
        "\n[adapters.cursor]\nenabled = false\n"
    )
    settings = load_settings()
    assert settings.profiles[0].label == "Work (Max)"
    assert settings.adapters["cursor"].enabled is False


def test_typos_in_a_section_are_refused(home: Path) -> None:
    (home / "config.toml").write_text("[server]\nprot = 9000\n")
    with pytest.raises(ValidationError):
        load_settings()


def test_unknown_top_level_sections_are_ignored(home: Path) -> None:
    (home / "config.toml").write_text('[handoff]\nsummariser = "rules"\n')
    assert load_settings().server.port == 8765


def test_dev_home_redirects_agent_lookups(home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert load_settings().agents_home == Path.home()
    monkeypatch.setenv("TETHER_DEV_HOME", str(tmp_path / "fixtures"))
    assert load_settings().agents_home == tmp_path / "fixtures"
