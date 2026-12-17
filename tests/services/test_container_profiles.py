"""Folders listed under [[profiles]] in config.toml are found by their agent's adapter (SDD 14.2)."""

from pathlib import Path

from tether.cli.inspect import detect_profiles, load_registry
from tether.infra.settings import HomeMap, ProfileSetting, load_settings
from tether.services.container import build_services


def profile_ids(settings_overrides: dict[str, object]) -> dict[str, str | None]:
    services = build_services(load_settings(**settings_overrides))
    return {p.id: p.label for loaded in services.registry.adapters.values() for p in loaded.adapter.detect()}


def test_extra_folders_reach_their_adapter_with_their_label(isolated_home: Path) -> None:
    claude, codex = isolated_home / "work" / "claude", isolated_home / "work" / "codex"
    for folder in (claude, codex):
        folder.mkdir(parents=True)

    found = profile_ids(
        {
            "profiles": [
                ProfileSetting(agent="claude", path=claude, label="Work"),
                ProfileSetting(agent="codex", path=codex),
            ]
        }
    )

    assert found == {"claude:~/work/claude": "Work", "codex:~/work/codex": None}


def test_a_home_relative_folder_is_read_from_the_agents_home(isolated_home: Path) -> None:
    (isolated_home / "work").mkdir()

    found = profile_ids({"profiles": [ProfileSetting(agent="codex", path=Path("~/work"))]})

    assert "codex:~/work" in found


def test_extra_folders_are_read_on_the_container_side(tmp_path: Path, isolated_home: Path) -> None:
    mounted = tmp_path / "host-home"
    (mounted / "work" / "codex").mkdir(parents=True)

    found = profile_ids(
        {
            "home_map": HomeMap(Path("/home/me"), mounted),
            "profiles": [ProfileSetting(agent="codex", path=Path("/home/me/work/codex"))],
        }
    )

    assert "codex:~/work/codex" in found


def test_the_command_line_finds_them_too(isolated_home: Path) -> None:
    (isolated_home / "work").mkdir()
    settings = load_settings(profiles=[ProfileSetting(agent="codex", path=isolated_home / "work")])

    found = [p.id for p in detect_profiles(load_registry(settings), settings)]

    assert found == ["codex:~/work"]
