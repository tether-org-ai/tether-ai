from pathlib import Path

import pytest
from pydantic import ValidationError

from tether.infra.settings import HomeMap, load_settings


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("TETHER_SERVER__PORT", "TETHER_LOG_LEVEL", "TETHER_DEV_HOME", "TETHER_HOME_MAP"):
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
        '[[profiles]]\nagent = "claude"\npath = "~/.claude-work"\n\n[adapters.cursor]\nenabled = false\n'
    )
    settings = load_settings()
    assert settings.profiles[0].path == Path("~/.claude-work")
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


def test_home_map_is_read_from_the_variable(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TETHER_HOME_MAP", "/home/me=/host-home")
    home_map = load_settings().home_map
    assert home_map is not None
    assert home_map.host == Path("/home/me")
    assert home_map.container == Path("/host-home")


@pytest.mark.parametrize("value", ["/home/me", "home/me=/host-home", "/home/me=host-home", "=/host-home"])
def test_home_map_refuses_a_value_without_equals_or_with_a_relative_path(
    home: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("TETHER_HOME_MAP", value)
    with pytest.raises(ValidationError, match="TETHER_HOME_MAP"):
        load_settings()


def test_to_host_translates_paths_under_the_container_folder_and_leaves_others() -> None:
    home_map = HomeMap(host=Path("/home/me"), container=Path("/host-home"))
    assert home_map.to_host(Path("/host-home/.claude")) == Path("/home/me/.claude")
    assert home_map.to_host(Path("/host-home")) == Path("/home/me")
    assert home_map.to_host(Path("/data/x")) == Path("/data/x")
    assert home_map.to_host(Path("/host-homework/x")) == Path("/host-homework/x")
    assert home_map.to_container(Path("/home/me/.claude")) == Path("/host-home/.claude")
    assert home_map.to_container(Path("/srv/x")) == Path("/srv/x")


def test_agents_home_is_the_container_side_when_a_map_is_set(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TETHER_HOME_MAP", "/home/me=/host-home")
    assert load_settings().agents_home == Path("/host-home")


def test_dev_home_wins_over_the_map(home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("TETHER_HOME_MAP", "/home/me=/host-home")
    monkeypatch.setenv("TETHER_DEV_HOME", str(tmp_path))
    assert load_settings().agents_home == tmp_path


def test_text_to_host_translates_container_paths_inside_a_command() -> None:
    home_map = HomeMap(host=Path("/home/me"), container=Path("/host-home"))
    assert (
        home_map.text_to_host("CLAUDE_CONFIG_DIR=/host-home/.claude-work claude --resume 1")
        == "CLAUDE_CONFIG_DIR=/home/me/.claude-work claude --resume 1"
    )
    assert home_map.text_to_host("CLAUDE_CONFIG_DIR='/host-home/my dir' x") == "CLAUDE_CONFIG_DIR='/home/me/my dir' x"
    assert home_map.text_to_host("cd /host-homework && x") == "cd /host-homework && x"
    assert home_map.text_to_host("cd /srv/host-home/x") == "cd /srv/host-home/x"


def test_a_config_file_from_before_accounts_lost_their_labels_still_loads(home: Path) -> None:
    (home / "config.toml").write_text(
        '[labels]\n"claude:~/.claude" = "Work"\n\n'
        '[[profiles]]\nagent = "claude"\npath = "~/.claude-work"\nlabel = "Side"\n'
    )

    settings = load_settings()

    assert [str(entry.path) for entry in settings.profiles] == ["~/.claude-work"]
    assert settings.extra_profiles() == {"claude": [settings.agents_home / ".claude-work"]}
