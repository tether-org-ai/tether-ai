"""Claude skills and MCP servers, from hand-built config files (the fixture holds one real skill and no servers)."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tether.adapters.claude.adapter import Adapter
from tether.domain.identity import Profile

FIXTURE = "claude/2.1.339"
ACCOUNT = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
ORG = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
SECRET = "sk-live-abcdef0123456789"  # noqa: S105  # gitleaks:allow - a made-up value, to prove it is never printed


def setup(home: Path, state: dict[str, Any]) -> tuple[Adapter, Profile]:
    (home / ".claude").mkdir(exist_ok=True)
    (home / ".claude.json").write_text(json.dumps(state))
    adapter = Adapter(home=home, env={}, platform="linux")
    return adapter, adapter.detect()[0]


def test_user_local_and_project_servers_are_read_with_their_scope_and_project(isolated_home: Path) -> None:
    project = isolated_home / "code" / "app"
    project.mkdir(parents=True)
    (project / ".mcp.json").write_text(
        json.dumps(
            {
                "mcpServers": {
                    "shared": {"command": "npx", "args": ["-y", "shared-mcp"]},
                    "off": {"url": "https://x.dev/mcp"},
                }
            }
        )
    )
    state = {
        "mcpServers": {"files": {"type": "stdio", "command": "uvx", "args": ["files-mcp"], "env": {"TOKEN": SECRET}}},
        "projects": {
            str(project): {
                "mcpServers": {"here": {"type": "sse", "url": "https://h.dev/sse"}},
                "disabledMcpjsonServers": ["off"],
            },
            "/does/not/exist": {"mcpServers": {"ghost": {"command": "x"}}},
        },
    }
    adapter, profile = setup(isolated_home, state)
    entries = {e.server.name: e for e in adapter.read_mcp(profile)}
    assert set(entries) == {"files", "here", "shared", "off"}
    assert (entries["files"].scope, entries["files"].project) == ("user", None)
    assert (entries["here"].scope, entries["here"].project) == ("local", project)
    assert (entries["shared"].scope, entries["shared"].source) == ("project", project / ".mcp.json")
    assert entries["files"].server.transport == "stdio"
    assert entries["here"].server.transport == "sse"
    assert entries["off"].server.transport == "http"
    assert entries["off"].server.enabled is False
    assert entries["shared"].server.enabled is True


def test_secret_values_never_appear_in_a_dump_or_a_repr(isolated_home: Path) -> None:
    state = {"mcpServers": {"api": {"url": "https://a.dev/mcp", "headers": {"Authorization": f"Bearer {SECRET}"}}}}
    adapter, profile = setup(isolated_home, state)
    [entry] = adapter.read_mcp(profile)
    assert SECRET not in repr(entry)
    assert SECRET not in entry.model_dump_json()
    assert entry.server.headers["Authorization"].get_secret_value() == f"Bearer {SECRET}"


def test_unknown_keys_are_kept_and_unreadable_definitions_are_skipped(isolated_home: Path) -> None:
    state = {
        "mcpServers": {"a": {"command": "x", "timeout": 30}, "bad": "nope", "none": {}, "b": {"type": "carrier-pigeon"}}
    }
    adapter, profile = setup(isolated_home, state)
    [entry] = adapter.read_mcp(profile)
    assert entry.server.extra == {"timeout": 30}


def test_the_same_definition_hashes_the_same_whatever_its_name(isolated_home: Path) -> None:
    server = {"command": "uvx", "args": ["x"], "env": {"K": "v"}}
    adapter, profile = setup(
        isolated_home, {"mcpServers": {"one": server, "two": server, "three": {**server, "args": ["y"]}}}
    )
    hashes = {e.server.name: e.spec_hash for e in adapter.read_mcp(profile)}
    assert hashes["one"] == hashes["two"] != hashes["three"]


def test_a_missing_or_broken_state_file_means_no_servers(isolated_home: Path) -> None:
    (isolated_home / ".claude").mkdir()
    adapter = Adapter(home=isolated_home, env={}, platform="linux")
    assert adapter.read_mcp(adapter.detect()[0]) == []
    (isolated_home / ".claude.json").write_text("{broken")
    assert adapter.read_mcp(adapter.detect()[0]) == []


def test_desktop_servers_come_from_the_desktop_config_file(isolated_home: Path) -> None:
    folder = isolated_home / ".config" / "Claude"
    (folder / "claude-code-sessions" / ACCOUNT / ORG).mkdir(parents=True)
    (folder / "claude_desktop_config.json").write_text(
        json.dumps({"preferences": {}, "mcpServers": {"fs": {"command": "npx", "args": ["fs"]}}})
    )
    adapter = Adapter(home=isolated_home, env={}, platform="linux")
    [desktop] = adapter.detect()
    [entry] = adapter.read_mcp(desktop)
    assert (entry.server.name, entry.scope, entry.source) == ("fs", "user", folder / "claude_desktop_config.json")
    assert adapter.config_sources(desktop) == [folder / "claude_desktop_config.json"]


def test_config_sources_name_the_files_a_cli_profile_reads(isolated_home: Path) -> None:
    adapter, profile = setup(isolated_home, {})
    assert adapter.config_sources(profile) == [isolated_home / ".claude.json", isolated_home / ".claude" / "skills"]


def write_skill(base: Path, folder: str, text: str, **files: str) -> Path:
    path = base / folder
    path.mkdir(parents=True)
    (path / "SKILL.md").write_text(text)
    for name, content in files.items():
        (path / name).write_text(content)
    return path


def test_global_and_project_skills_are_listed_with_front_matter_and_a_content_hash(isolated_home: Path) -> None:
    project = isolated_home / "code" / "app"
    write_skill(
        isolated_home / ".claude" / "skills",
        "review",
        "---\nname: code-review\ndescription: >\n  Review\n  a diff.\n---\nBody\n",
        **{"notes.md": "x"},
    )
    write_skill(project / ".claude" / "skills", "deploy", "# no front matter\n")
    adapter, profile = setup(isolated_home, {"projects": {str(project): {}}})
    skills = {s.name: s for s in adapter.list_skills(profile)}
    assert set(skills) == {"code-review", "deploy"}
    review = skills["code-review"]
    assert (review.scope, review.project, review.description) == ("global", None, "Review a diff.")
    assert review.frontmatter["name"] == "code-review"
    assert (skills["deploy"].scope, skills["deploy"].project) == ("project", project)
    assert skills["deploy"].description is None


def test_the_content_hash_follows_the_files_not_the_folder_name(isolated_home: Path) -> None:
    text = "---\nname: s\n---\nBody\n"
    one = write_skill(isolated_home / ".claude" / "skills", "one", text, **{"a.txt": "1"})
    write_skill(isolated_home / ".claude" / "skills", "two", text, **{"a.txt": "1"})
    adapter, profile = setup(isolated_home, {})
    first = {s.path.name: s.content_hash for s in adapter.list_skills(profile)}
    assert first["one"] == first["two"]
    (one / "a.txt").write_text("changed")
    second = {s.path.name: s.content_hash for s in adapter.list_skills(profile)}
    assert second["one"] != second["two"]


def test_credential_files_and_links_inside_a_skill_are_never_read(isolated_home: Path) -> None:
    skill = write_skill(isolated_home / ".claude" / "skills", "s", "---\nname: s\n---\n", **{"a.txt": "1"})
    adapter, profile = setup(isolated_home, {})
    baseline = adapter.list_skills(profile)[0].content_hash
    (skill / "secret.key").write_text("private")
    (skill / ".credentials.json").write_text("{}")
    (skill / "link.txt").symlink_to(isolated_home / "outside.txt")
    (isolated_home / "outside.txt").write_text("elsewhere")
    assert adapter.list_skills(profile)[0].content_hash == baseline


def test_the_fixture_has_one_global_skill_and_no_servers(fixture_home: Callable[..., Path]) -> None:
    adapter = Adapter(home=fixture_home(FIXTURE), env={}, platform="linux")
    cli = adapter.detect()[0]
    [skill] = adapter.list_skills(cli)
    assert skill.scope == "global"
    assert skill.name
    assert adapter.read_mcp(cli) == []
