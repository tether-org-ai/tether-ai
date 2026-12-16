import tomllib
from pathlib import Path

import pytest

from tether.infra.config_file import ConfigFileError, set_label


def read(path: Path) -> dict[str, object]:
    return tomllib.loads(path.read_text())


def test_a_label_is_written_to_a_file_that_does_not_exist_yet(tmp_path: Path) -> None:
    path = tmp_path / "home" / "config.toml"
    set_label(path, "claude:~/.claude", "Work")
    assert read(path) == {"labels": {"claude:~/.claude": "Work"}}


def test_the_rest_of_the_file_comments_and_order_survive(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    original = (
        '# my settings\n[server]\nport = 9000  # not the default\n\n[index]\nexclude_projects = ["~/scratch/*"]\n'
    )
    path.write_text(original)
    set_label(path, "codex:~/.codex", "Home")
    text = path.read_text()
    assert text.startswith(original.rstrip("\n"))
    assert "# my settings" in text
    assert "port = 9000  # not the default" in text
    assert read(path)["labels"] == {"codex:~/.codex": "Home"}


def test_labels_are_replaced_and_removed_and_an_empty_table_goes_away(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    set_label(path, "a", "One")
    set_label(path, "b", "Two")
    set_label(path, "a", "Uno")
    assert read(path)["labels"] == {"a": "Uno", "b": "Two"}
    set_label(path, "a", None)
    set_label(path, "b", None)
    assert "labels" not in read(path)


def test_removing_a_label_that_is_not_there_leaves_the_file_alone(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    set_label(path, "x", None)
    assert not path.exists()
    path.write_text("[server]\nport = 1234\n")
    set_label(path, "x", None)
    assert path.read_text() == "[server]\nport = 1234\n"


def test_labels_with_odd_characters_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    label = 'Work "Max" \\ é 日本 # not a comment\nsecond line'
    set_label(path, "claude:desktop/uuid/org", label)
    assert read(path)["labels"] == {"claude:desktop/uuid/org": label}


def test_a_file_that_is_not_toml_is_refused_and_left_untouched(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("this is = = not toml\n")
    with pytest.raises(ConfigFileError):
        set_label(path, "x", "y")
    assert path.read_text() == "this is = = not toml\n"


def test_no_temporary_file_is_left_behind(tmp_path: Path) -> None:
    set_label(tmp_path / "config.toml", "x", "y")
    assert [p.name for p in tmp_path.iterdir()] == ["config.toml"]


def test_a_failed_write_raises_a_config_error_and_cleans_up(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("")
    with pytest.raises(ConfigFileError):
        set_label(blocker / "config.toml", "x", "y")
