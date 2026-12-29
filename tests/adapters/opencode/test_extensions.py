"""OpenCode's MCP servers and skills: its own, its projects', and the folders it shares with other agents."""

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from tether.adapters.opencode.adapter import Adapter
from tether.domain.extensions import McpEntry, Skill


@pytest.fixture
def home(fixture_home: Callable[..., Path]) -> Path:
    return fixture_home("opencode/2.5.1")


@pytest.fixture
def project(home: Path, tmp_path: Path) -> Path:
    """A project OpenCode knows."""
    folder = tmp_path / "work"
    folder.mkdir()
    with closing(sqlite3.connect(home / ".local/share/opencode/opencode.db")) as db:
        db.execute(
            "INSERT INTO project (id, worktree, time_created, time_updated, sandboxes) VALUES ('p', ?, 1, 1, '[]')",
            (str(folder),),
        )
        db.commit()
    return folder


def servers(home: Path) -> dict[tuple[str, str], McpEntry]:
    adapter = Adapter(home=home, env={})
    return {(e.scope, e.server.name): e for e in adapter.read_mcp(adapter.detect()[0])}


def skills(home: Path) -> list[Skill]:
    adapter = Adapter(home=home, env={})
    return adapter.list_skills(adapter.detect()[0])


def add_skill(folder: Path, name: str) -> None:
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Does {name}.\n---\n", encoding="utf-8")


def test_the_users_servers_are_read_from_a_file_with_comments(home: Path) -> None:
    found = servers(home)

    docs, tickets = found["user", "docs"].server, found["user", "tickets"].server
    assert (docs.transport, docs.command, docs.args, docs.enabled) == (
        "stdio",
        "npx",
        ["-y", "@example/docs-mcp"],
        True,
    )
    assert docs.env["DOCS_TOKEN"].get_secret_value() == "planted" * 3
    assert (tickets.transport, tickets.url, tickets.enabled) == ("http", "https://tickets.example.com/mcp", False)
    assert list(tickets.headers) == ["Authorization"]
    assert found["user", "docs"].source == home / ".config" / "opencode" / "opencode.jsonc"


def test_a_projects_servers_and_the_older_shape_are_read(home: Path, project: Path) -> None:
    old = {"type": "local", "command": ["old-mcp"], "timeout": 5}
    config = {
        "mcp": {
            "old": old,
            "off": {**old, "enabled": False},
            "servers": {
                "new": {"type": "local", "command": ["new-mcp"], "enabled": False},
                "broken": {"type": "local"},
            },
        }
    }
    (project / "opencode.json").write_text(json.dumps(config), encoding="utf-8")

    found = {name: e for (scope, name), e in servers(home).items() if scope == "project"}

    assert {n: e.server.enabled for n, e in found.items()} == {"old": True, "off": False, "new": True}
    assert found["old"].project == project
    assert found["old"].server.extra == {"timeout": 5}


def test_a_name_in_both_files_is_one_server(home: Path) -> None:
    config = {"mcp": {"servers": {"docs": {"type": "local", "command": ["other"]}}}}
    (home / ".config" / "opencode" / "opencode.json").write_text(json.dumps(config), encoding="utf-8")

    assert servers(home)["user", "docs"].server.command == "npx"


def test_skills_are_found_in_every_folder_opencode_reads(home: Path, project: Path) -> None:
    config = home / ".config" / "opencode"
    add_skill(config / "skill" / "one", "one")
    add_skill(config / "skills" / "team" / "nested", "nested")
    add_skill(home / ".claude" / "skills" / "shared", "shared")
    add_skill(home / ".claude" / "skills" / "one", "one")
    add_skill(home / ".agents" / "skills" / "agents", "agents")
    add_skill(project / ".opencode" / "skills" / "local", "local")
    add_skill(home / ".opencode" / "skills" / "not-read", "not-read")

    found = {(s.scope, s.name): s.path for s in skills(home)}

    assert set(found) == {
        *(("global", n) for n in ("release-notes", "one", "nested", "shared", "agents")),
        ("project", "local"),
    }
    assert found["global", "one"] == config / "skill" / "one", "OpenCode's own comes first"


def test_the_config_folder_can_be_somewhere_else(home: Path, tmp_path: Path) -> None:
    (tmp_path / "conf").mkdir()
    (home / ".config" / "opencode").rename(tmp_path / "conf" / "opencode")
    adapter = Adapter(home=home, env={"XDG_CONFIG_HOME": str(tmp_path / "conf")})

    assert [e.server.name for e in adapter.read_mcp(adapter.detect()[0])] == ["docs", "tickets"]


def test_a_data_folder_in_another_home_has_that_homes_settings(home: Path, tmp_path: Path) -> None:
    adapter = Adapter(home=tmp_path / "nobody", env={}, extra_profiles=[home / ".local" / "share" / "opencode"])
    (profile,) = adapter.detect()

    assert [s.name for s in adapter.list_skills(profile)] == ["release-notes"]
