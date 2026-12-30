"""Sync groups in `config.toml` (SDD 10.3, task 26.1): read, save and remove, with every other line kept."""

import tomllib
from pathlib import Path

import pytest
from pydantic import ValidationError

from tether.domain.sync import SyncGroup, SyncKind
from tether.infra import sync_store

MINE = """# my settings
[server]
port = 9000  # moved

[[profiles]]
agent = "claude"
path = "~/.claude-work"

[safety]
retention_days = 7
"""


def group(name: str = "core", kind: SyncKind = "skills", items: tuple[str, ...] = ("review",)) -> SyncGroup:
    return SyncGroup(
        kind=kind,
        name=name,
        items=list(items),
        profiles=["claude:~/.claude", "codex:~/.codex"],
        source="claude:~/.claude",
    )


def test_a_file_that_is_not_there_has_no_groups(tmp_path: Path) -> None:
    assert sync_store.load(tmp_path / "config.toml") == []


def test_a_group_is_saved_and_read_back_and_the_rest_of_the_file_stays(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    config.write_text(MINE)

    sync_store.save(config, group())
    sync_store.save(config, group("databases", "mcp", ("postgres", "redis")))

    assert config.read_text().startswith(MINE), "comments and other settings are untouched"
    assert sync_store.load(config) == [group(), group("databases", "mcp", ("postgres", "redis"))]
    written = tomllib.loads(config.read_text())["sync"]
    assert written["skills"][0]["skills"] == ["review"]
    assert written["mcp"][0]["servers"] == ["postgres", "redis"]


def test_saving_a_name_again_replaces_that_group_only(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    sync_store.save(config, group())
    sync_store.save(config, group("other"))

    sync_store.save(config, group(items=("review", "release-notes")))

    assert [(g.name, g.items) for g in sync_store.load(config)] == [
        ("core", ["review", "release-notes"]),
        ("other", ["review"]),
    ]


def test_a_group_is_removed_and_the_file_is_as_before_it(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    config.write_text(MINE)
    sync_store.save(config, group())

    assert sync_store.remove(config, "skills", "core") is True

    assert sync_store.load(config) == []
    assert config.read_text().strip() == MINE.strip()
    assert sync_store.remove(config, "skills", "core") is False


def test_a_new_file_is_private(tmp_path: Path) -> None:
    config = tmp_path / "data" / "config.toml"

    sync_store.save(config, group())

    assert config.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize(
    "text",
    ["[sync]\nskills = 3\n", '[[sync.skills]]\nname = "x"\n', "[[sync.mcp]]\nservers = [1]\n", "not toml ["],
)
def test_a_broken_entry_is_said_and_nothing_is_written(tmp_path: Path, text: str) -> None:
    config = tmp_path / "config.toml"
    config.write_text(text)

    with pytest.raises(sync_store.SyncConfigError, match=r"config\.toml"):
        sync_store.load(config)
    with pytest.raises(sync_store.SyncConfigError):
        sync_store.save(config, group())

    assert config.read_text() == text


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": " "},
        {"name": "a\nb"},
        {"name": "a/b"},
        {"name": ".."},
        {"items": []},
        {"profiles": ["claude:~/.claude"]},
        {"source": "codex:~/elsewhere"},
    ],
)
def test_a_group_needs_a_name_items_two_places_and_a_source_among_them(wrong: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SyncGroup.model_validate(group().model_dump() | wrong)
