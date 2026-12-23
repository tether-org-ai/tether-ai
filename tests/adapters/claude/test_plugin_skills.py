"""The skills that come with Claude plugins, and those claude.ai syncs for an account."""

import json
from pathlib import Path

import pytest

from tests.adapters.claude.test_plugin_servers import ACCOUNT, ORG, OTHER, install, profiles, sync, write
from tether.domain.extensions import Skill


def skill(folder: Path, name: str | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    front = f"name: {name}\n" if name else ""
    (folder / "SKILL.md").write_text(f"---\n{front}description: Does it\n---\nText\n")
    return folder


def named(skills: list[Skill]) -> dict[str, Skill]:
    return {s.name: s for s in skills}


def test_the_skills_of_installed_plugins_have_the_names_claude_gives_them(isolated_home: Path) -> None:
    folder = skill(install(isolated_home, "docs", {}) / "skills" / "write", "write")
    skill(install(isolated_home, "off", {}, on=False) / "skills" / "hidden")
    skill(isolated_home / ".claude" / "skills" / "mine", "mine")
    adapter, found = profiles(isolated_home)

    skills = named(adapter.list_skills(found["config-dir"]))

    assert set(skills) == {"mine", "docs:write"}
    entry = skills["docs:write"]
    assert (entry.scope, entry.plugin, entry.path) == ("plugin", "docs", folder)
    assert entry.place == isolated_home / ".claude" / "plugins" / "cache"
    assert (skills["mine"].scope, skills["mine"].plugin, skills["mine"].place) == ("global", None, None)


def test_a_manifest_can_name_more_skill_folders_but_not_outside_the_plugin(isolated_home: Path) -> None:
    folder = install(isolated_home, "multi", {})
    skill(folder / "skills" / "a", "a")
    skill(folder / "extra" / "b", "b")
    skill(folder / "single", "c")
    skill(isolated_home / "outside" / "evil", "evil")
    (folder / "skills" / "link").symlink_to(isolated_home / "outside" / "evil")
    listed = ["./extra", "./single", "./skills/", "../../../../../../outside"]
    write(folder / ".claude-plugin" / "plugin.json", {"name": "multi", "skills": listed})
    adapter, found = profiles(isolated_home)

    skills = adapter.list_skills(found["config-dir"])

    assert sorted(s.name for s in skills) == ["multi:a", "multi:b", "multi:c"], "each once"


def test_a_plugin_that_is_one_skill_has_it_at_its_top(isolated_home: Path) -> None:
    skill(install(isolated_home, "audit", {}))
    adapter, found = profiles(isolated_home)

    assert [s.name for s in adapter.list_skills(found["config-dir"])] == ["audit:audit"]


def test_synced_plugins_and_skills_belong_to_their_account(isolated_home: Path) -> None:
    for account in (ACCOUNT, OTHER):
        (isolated_home / ".config/Claude/claude-code-sessions" / account / ORG).mkdir(parents=True)
    bucket = sync(isolated_home, ACCOUNT, "0f-1", "design", {})
    skill(bucket / "0f-1" / "skills" / "critique", "critique")
    synced = isolated_home / ".claude" / "skills" / "synced" / f"{ORG}_{ACCOUNT}"
    skill(synced / "pdf", "pdf")
    skill(synced / "left-over", "left-over")
    write(synced / "manifest.json", {"skills": [{"name": "pdf"}, {"name": "../../../x"}]})
    adapter, found = profiles(isolated_home, account=ACCOUNT)

    mine = named(adapter.list_skills(found[ACCOUNT]))
    assert set(mine) == {"design:critique", "anthropic-skills:pdf"}
    assert {s.place for s in mine.values()} == {bucket}, "one column for the account"
    assert adapter.list_skills(found[OTHER]) == []
    assert set(named(adapter.list_skills(found["config-dir"]))) == set(mine), "Claude Code is signed in to it"
    assert synced in adapter.config_sources(found[ACCOUNT])


def test_a_broken_manifest_of_synced_skills_lists_none(isolated_home: Path) -> None:
    synced = isolated_home / ".claude" / "skills" / "synced" / f"{ORG}_{ACCOUNT}"
    skill(synced / "pdf", "pdf")
    adapter, found = profiles(isolated_home, account=ACCOUNT)
    for text in ("{nope", json.dumps({"skills": "odd"}), json.dumps({"skills": ["odd", {"name": 3}]})):
        (synced / "manifest.json").write_text(text)
        assert adapter.list_skills(found["config-dir"]) == [], text


def test_a_skill_is_read_again_only_when_a_file_of_it_changed(
    isolated_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = skill(isolated_home / ".claude" / "skills" / "mine", "mine")
    (folder / "notes.md").write_text("one")
    adapter, found = profiles(isolated_home)
    read: list[str] = []
    read_bytes = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: read.append(self.name) or read_bytes(self))  # type: ignore[func-returns-value]

    [first] = adapter.list_skills(found["config-dir"])
    assert sorted(read) == ["SKILL.md", "notes.md"]
    assert adapter.list_skills(found["config-dir"]) == [first]
    assert len(read) == 2, "nothing changed, so nothing is read"

    (folder / "notes.md").write_text("another")
    [changed] = adapter.list_skills(found["config-dir"])
    assert changed.content_hash != first.content_hash
