"""Skills and MCP servers, which both programs take from `~/.gemini/config`, and what is never opened (FR-SAFE-09)."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from tether.adapters.antigravity.adapter import Adapter
from tether.adapters.antigravity_cli.adapter import Adapter as CliAdapter
from tether.adapters.sdk.guard import CredentialAccessError, check_readable

FIXTURES = ("antigravity/2.39.0", "antigravity-cli/1.5.30")


@pytest.fixture
def home(fixture_home: Callable[..., Path]) -> Path:
    return fixture_home(*FIXTURES)


@pytest.mark.parametrize("made", [Adapter, CliAdapter])
def test_both_programs_have_the_same_servers_and_skills(home: Path, made: type[Adapter]) -> None:
    adapter = made(home=home)
    (profile,) = adapter.detect()

    servers = {e.server.name: e for e in adapter.read_mcp(profile)}
    skills = {(s.name, s.scope) for s in adapter.list_skills(profile)}

    assert servers["docs"].server.transport == "stdio"
    assert (servers["docs"].server.command, servers["docs"].server.args) == ("uvx", ["docs-server"])
    assert servers["remote"].server.transport == "http"
    assert servers["remote"].server.url == "https://example.test/mcp"
    assert servers["docs"].server.env["DOCS_TOKEN"].get_secret_value() == "planted-secret-value"
    assert "planted-secret-value" not in str([e.model_dump(mode="json") for e in servers.values()])
    assert ("release-notes", "global") in skills
    assert adapter.config_sources(profile) == [
        home / ".gemini" / "config" / "mcp_config.json",
        home / ".gemini" / "config" / "skills",
    ]


def test_a_server_that_is_switched_off_says_so(home: Path) -> None:
    path = home / ".gemini" / "config" / "mcp_config.json"
    path.write_text('{"mcpServers": {"off": {"command": "x", "disabled": true}}}')
    adapter = Adapter(home=home)

    (entry,) = adapter.read_mcp(adapter.detect()[0])

    assert not entry.server.enabled


def test_the_skills_of_a_project_are_listed_with_it(home: Path, tmp_path: Path) -> None:
    project = tmp_path / "work"
    skill = project / ".agents" / "skills" / "deploy"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: deploy\ndescription: Ship it.\n---\n")
    record = home / ".gemini" / "config" / "projects" / "new.json"
    listed = [{"gitFolder": {"folderUri": project.as_uri()}}]
    record.write_text(json.dumps({"projectResources": {"resources": listed}}))
    adapter = Adapter(home=home)

    found = [s for s in adapter.list_skills(adapter.detect()[0]) if s.scope == "project"]

    assert [(s.name, s.project) for s in found] == [("deploy", project)]


@pytest.mark.parametrize(
    "path",
    [
        ".config/Antigravity/app_storage.json",
        ".config/antigravity/plugin-secrets.json",
        "Library/Application Support/Antigravity/app_storage.json",
        ".gemini/antigravity/daemon/hub_4000.json",
        ".gemini/antigravity-cli/daemon/hub_4000.json",
        "anywhere/plugin-secrets.json",
    ],
)
def test_reading_a_denied_file_raises(tmp_path: Path, path: str) -> None:
    with pytest.raises(CredentialAccessError):
        check_readable(tmp_path / path)


@pytest.mark.parametrize(
    "path",
    [".gemini/antigravity/annotations/a.pbtxt", ".gemini/config/mcp_config.json", "work/antigravity/daemon.py"],
)
def test_the_files_the_reader_needs_are_allowed(tmp_path: Path, path: str) -> None:
    assert check_readable(tmp_path / path)
