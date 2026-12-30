"""Shared history for Claude Code profiles (SDD 10.4, FR-ACC-05): several profiles whose `projects/` is a link to one
folder."""

import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, signed_in_api
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.operations import Operation, WritePlan
from tether.engine.guards import PlanRefused
from tether.services import history_plans
from tether.services.watcher import route, targets_of

pytestmark = pytest.mark.usefixtures("gate_open")

FIRST = "11111111-1111-4111-8111-111111111111"
SECOND = "22222222-2222-4222-8222-222222222222"
OLD = 1_798_000_000


def transcript(folder: Path, session: str, text: str) -> Path:
    """A transcript of one question and its answer, last written long ago."""
    folder.mkdir(parents=True, exist_ok=True)
    base = {"sessionId": session, "cwd": "/home/me/code", "version": "2.1.339", "isSidechain": False}
    lines = [
        {
            **base,
            "type": "user",
            "uuid": f"u-{session}",
            "parentUuid": None,
            "timestamp": "2026-12-01T10:00:00Z",
            "message": {"role": "user", "content": text},
        },
        {
            **base,
            "type": "assistant",
            "uuid": f"a-{session}",
            "parentUuid": f"u-{session}",
            "timestamp": "2026-12-01T10:00:05Z",
            "message": {
                "role": "assistant",
                "content": [{"type": "text", "text": "Done."}],
                "model": "claude-opus-5-6",
            },
        },
    ]
    path = folder / f"{session}.jsonl"
    path.write_text("".join(json.dumps(line) + "\n" for line in lines))
    os.utime(path, (OLD, OLD))
    return path


def make_home(home: Path) -> Path:
    """Two Claude Code profiles with a session each, in the same project."""
    for name, session, text in ((".claude", FIRST, "Fix the login"), (".claude-work", SECOND, "Write the report")):
        transcript(home / name / "projects" / "-home-me-code", session, text)
        (home / name / "settings.json").write_text("{}\n")
    return home


def link_by_hand(home: Path) -> Path:
    """What someone who shares history without Tether.ai has: both `projects/` link to one folder."""
    shared = home / ".claude-shared" / "projects"
    shared.parent.mkdir()
    (home / ".claude" / "projects").rename(shared)
    theirs = home / ".claude-work" / "projects" / "-home-me-code" / f"{SECOND}.jsonl"
    theirs.rename(shared / "-home-me-code" / theirs.name)
    theirs.parent.rmdir()
    (home / ".claude-work" / "projects").rmdir()
    for name in (".claude", ".claude-work"):
        (home / name / "projects").symlink_to(shared)
    return shared


def app(home: Path, tmp_path: Path) -> Iterator[Api]:
    adapter = ClaudeAdapter(home=home, env={}, platform="linux")
    registry = Registry(adapters={"claude": LoadedAdapter("claude", adapter, set(adapter.capabilities))})
    with signed_in_api(registry, tmp_path, home) as made:
        made.services.settings.enable_writes = True
        yield made


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return make_home(tmp_path / "home")


@pytest.fixture
def linked(home: Path, tmp_path: Path) -> Iterator[Api]:
    link_by_hand(home)
    yield from app(home, tmp_path)


def test_the_shared_folder_is_not_a_profile(home: Path) -> None:
    link_by_hand(home)

    found = ClaudeAdapter(home=home, env={}, platform="linux").detect()

    assert sorted(profile.root.name for profile in found) == [".claude", ".claude-work"]


def test_a_session_in_the_shared_folder_can_be_renamed(linked: Api) -> None:
    [session] = [s for s in linked.client.get("/api/sessions").json()["items"] if s["title"] == "Fix the login"][:1]
    plan = linked.services.writes.build("rename", {"session": session["key"], "title": "The login"})

    done = linked.services.writes.apply_now(plan)

    assert done.status == "applied", done.error
    shared = linked.home / ".claude-shared" / "projects" / "-home-me-code" / f"{FIRST}.jsonl"
    assert "The login" in shared.read_text()
    linked.services.writes.undo_now(done.id)
    assert "The login" not in shared.read_text()


def test_a_change_in_the_shared_folder_is_noticed_for_every_profile_that_links_to_it(linked: Api) -> None:
    targets = targets_of(linked.services.registry.adapters.values())
    changed = linked.home / ".claude-shared" / "projects" / "-home-me-code" / f"{FIRST}.jsonl"

    affected = route({(2, str(changed))}, targets)

    assert len(affected) == 2, affected


A, B = "claude:~/.claude", "claude:~/.claude-work"
PROJECT = "-home-me-code"


@pytest.fixture
def api(home: Path, tmp_path: Path) -> Iterator[Api]:
    yield from app(home, tmp_path)


def shared_of(home: Path) -> Path:
    return home / ".claude-shared" / "projects"


def built(api: Api, **params: object) -> WritePlan:
    return api.services.writes.build("history_share", {"profiles": [A, B], **params})


def shared_now(api: Api) -> Operation:
    done = api.services.writes.apply_now(built(api))
    assert done.status == "applied", done.error
    return done


def note(home: Path, profile: str, text: str) -> Path:
    path = home / profile / "projects" / PROJECT / "memory" / "MEMORY.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.utime(path, (OLD, OLD))
    return path


def test_two_profiles_come_to_share_one_history(api: Api) -> None:
    plan = built(api)
    assert not shared_of(api.home).exists()

    done = api.services.writes.apply_now(plan)

    assert done.status == "applied", done.error
    shared = shared_of(api.home)
    assert sorted(p.stem for p in (shared / PROJECT).glob("*.jsonl")) == [FIRST, SECOND]
    for name in (".claude", ".claude-work"):
        link = api.home / name / "projects"
        assert link.resolve() == shared
        assert not link.readlink().is_absolute(), "it works where the home folder is mounted elsewhere"
    assert any("cleanupPeriodDays" in warning for warning in plan.warnings)
    assert [item.path.name for item in plan.preview] == ["projects", "projects"]
    assert "1 file" in plan.preview[0].summary


def test_a_copy_that_another_profile_has_is_set_aside(api: Api) -> None:
    mine = api.home / ".claude" / "projects" / PROJECT / f"{FIRST}.jsonl"
    theirs = api.home / ".claude-work" / "projects" / PROJECT / mine.name
    theirs.write_bytes(mine.read_bytes())
    os.utime(theirs, (OLD, OLD))

    shared_now(api)

    aside = api.home / ".claude-shared" / "projects-set-aside" / ".claude-work" / PROJECT / mine.name
    assert aside.read_bytes() == (shared_of(api.home) / PROJECT / mine.name).read_bytes()


def test_two_versions_of_one_session_stop_the_setup_and_are_named(api: Api) -> None:
    transcript(api.home / ".claude-work" / "projects" / PROJECT, FIRST, "Another question")

    with pytest.raises(PlanRefused, match=FIRST):
        built(api)


def test_a_memory_file_that_differs_is_set_aside_and_said(api: Api) -> None:
    note(api.home, ".claude", "mine\n")
    note(api.home, ".claude-work", "theirs\n")

    plan = built(api)
    api.services.writes.apply_now(plan)

    assert any("MEMORY.md" in caution for caution in plan.cautions)
    assert (shared_of(api.home) / PROJECT / "memory" / "MEMORY.md").read_text() == "mine\n"
    aside = api.home / ".claude-shared" / "projects-set-aside" / ".claude-work" / PROJECT / "memory" / "MEMORY.md"
    assert aside.read_text() == "theirs\n"


def test_a_third_profile_can_join_later(api: Api) -> None:
    shared_now(api)
    transcript(api.home / ".claude-old" / "projects" / PROJECT, "33333333-3333-4333-8333-333333333333", "Old")
    (api.home / ".claude-old" / "settings.json").write_text("{}\n")

    done = api.services.writes.apply_now(built(api, profiles=[A, B, "claude:~/.claude-old"]))

    assert done.status == "applied", done.error
    assert (api.home / ".claude-old" / "projects").resolve() == shared_of(api.home)
    assert len(list((shared_of(api.home) / PROJECT).glob("*.jsonl"))) == 3


def refusal(api: Api, **params: object) -> str:
    with pytest.raises(PlanRefused) as refused:
        built(api, **params)
    assert not shared_of(api.home).exists()
    return str(refused.value)


def test_it_is_refused_while_claude_code_runs(api: Api) -> None:
    (api.home / ".claude-work" / "sessions").mkdir()
    (api.home / ".claude-work" / "sessions" / "1.json").write_text(json.dumps({"pid": os.getpid()}))

    assert "Claude Code is running" in refusal(api)


def test_it_is_refused_from_a_container(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TETHER_CONTAINER", "1")

    assert "Docker" in refusal(api)


def test_it_is_refused_across_two_file_systems(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(history_plans, "device_of", lambda path: 2 if ".claude-work" in path.parts else 1)

    assert "file system" in refusal(api)


@pytest.mark.parametrize(
    ("params", "said"),
    [
        ({"profiles": [A]}, "two"),
        ({"profiles": [A, A]}, "two"),
        ({"shared": "~/.claude/projects/all"}, "inside"),
        ({"shared": "relative/folder"}, "full path"),
    ],
)
def test_what_cannot_work_is_refused(api: Api, params: dict[str, object], said: str) -> None:
    assert said in refusal(api, **params)


def test_a_profile_linked_somewhere_else_is_refused(api: Api, tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere"
    (api.home / ".claude-work" / "projects").rename(elsewhere)
    (api.home / ".claude-work" / "projects").symlink_to(elsewhere)

    assert "already a link" in refusal(api)


def listed(api: Api, **params: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = api.client.get("/api/sessions", params=params).json()["items"]
    return items


def test_a_shared_session_is_listed_once_with_every_profile_that_shares_it(api: Api) -> None:
    before = sorted(session["title"] for session in listed(api))
    assert all(session["history_profiles"] == [] for session in listed(api))

    shared_now(api)

    after = listed(api)
    assert sorted(session["title"] for session in after) == before, "the same sessions, each once"
    assert all(session["history_profiles"] == [A, B] for session in after)
    assert {session["profile_id"] for session in after} == {A}


def test_every_profile_that_shares_the_history_counts_and_filters_its_sessions(api: Api) -> None:
    shared_now(api)

    accounts = {a["id"]: a["sessions"] for a in api.client.get("/api/accounts").json()["accounts"]}

    assert accounts == {A: 2, B: 2}
    for profile in (A, B):
        assert len(listed(api, account=profile)) == 2, profile
    offered = api.client.get("/api/sessions/facets").json()["accounts"]
    assert {facet["value"]: facet["count"] for facet in offered} == {A: 2, B: 2}


def test_a_link_made_by_hand_is_listed_the_same_way(linked: Api) -> None:
    assert len(listed(linked)) == 2
    assert {session["profile_id"] for session in listed(linked)} == {A}


def test_the_key_a_session_had_under_the_other_profile_still_finds_it(api: Api) -> None:
    [report] = [s for s in listed(api) if s["profile_id"] == B]
    shared_now(api)

    found = api.client.get(f"/api/sessions/{report['key']}")

    assert found.status_code == 200, found.text
    assert found.json()["title"] == "Write the report"
    assert api.client.get(f"/api/sessions/{report['key']}/messages").status_code == 200


THIRD = "33333333-3333-4333-8333-333333333333"
C = "claude:~/.claude-old"


def tree(home: Path) -> dict[str, str]:
    """Everything under the profiles and the shared folder: each file's content and each link's target."""
    found: dict[str, str] = {}
    for top in sorted(home.glob(".claude*")):
        for path in sorted(top.rglob("*")):
            name = str(path.relative_to(home))
            if path.is_symlink():
                found[name] = f"-> {path.readlink()}"
            elif path.is_file():
                found[name] = path.read_text()
            elif path.is_dir():
                found[name] = "/"
    return found


def use_after_sharing(home: Path) -> None:
    """What Claude Code adds once the history is shared: a new session, output of one that was moved, a memory."""
    folder = shared_of(home) / PROJECT
    transcript(folder, THIRD, "Something new")
    (folder / SECOND / "tool-results").mkdir(parents=True)
    (folder / SECOND / "tool-results" / "out.txt").write_text("output\n")
    (folder / "memory").mkdir()
    (folder / "memory" / "new.md").write_text("learned\n")


def test_undo_gives_each_profile_its_own_back_and_the_newer_sessions_to_the_first(api: Api) -> None:
    before = tree(api.home)
    done = shared_now(api)
    use_after_sharing(api.home)

    api.services.writes.undo_now(done.id)

    after = tree(api.home)
    first, second = f".claude/projects/{PROJECT}", f".claude-work/projects/{PROJECT}"
    added = {name: after.pop(name) for name in sorted(set(after) - set(before))}
    assert after == before
    assert set(added) == {
        f"{first}/{THIRD}.jsonl",
        f"{first}/memory",
        f"{first}/memory/new.md",
        f"{second}/{SECOND}",
        f"{second}/{SECOND}/tool-results",
        f"{second}/{SECOND}/tool-results/out.txt",
    }
    assert not (api.home / ".claude-shared").exists()


def test_the_preview_says_where_newer_sessions_go_on_undo(api: Api) -> None:
    plan = built(api)

    assert any("undo" in warning.lower() and ".claude" in warning for warning in plan.warnings), plan.warnings


def test_an_undo_of_the_undo_shares_the_history_again_with_the_newer_sessions(api: Api) -> None:
    done = shared_now(api)
    use_after_sharing(api.home)
    shared = tree(api.home)
    undone = api.services.writes.undo_now(done.id)

    api.services.writes.undo_now(undone.id)

    assert {name: text for name, text in tree(api.home).items() if text != "/"} == {
        name: text for name, text in shared.items() if text != "/"
    }


def test_profiles_without_a_history_get_the_newer_sessions_on_undo(api: Api) -> None:
    for name in (".claude-old", ".claude-new"):
        (api.home / name).mkdir()
        (api.home / name / "settings.json").write_text("{}\n")
    done = api.services.writes.apply_now(built(api, profiles=[C, "claude:~/.claude-new"]))
    assert done.status == "applied", done.error
    transcript(shared_of(api.home) / PROJECT, THIRD, "Something new")

    api.services.writes.undo_now(done.id)

    assert (api.home / ".claude-old" / "projects" / PROJECT / f"{THIRD}.jsonl").is_file()
    assert not (api.home / ".claude-old" / "projects").is_symlink()
    assert not (api.home / ".claude-new" / "projects").exists()
    assert not (api.home / ".claude-shared").exists()


def test_the_first_setup_cannot_be_undone_while_a_later_profile_shares_the_history(api: Api) -> None:
    first = shared_now(api)
    transcript(api.home / ".claude-old" / "projects" / PROJECT, THIRD, "Old")
    (api.home / ".claude-old" / "settings.json").write_text("{}\n")
    joined = api.services.writes.apply_now(built(api, profiles=[A, B, C]))

    with pytest.raises(PlanRefused, match="claude-old"):
        api.services.writes.undo_now(first.id)

    transcript(shared_of(api.home) / PROJECT, "44444444-4444-4444-8444-444444444444", "After all three")
    api.services.writes.undo_now(joined.id)
    assert len(list((shared_of(api.home) / PROJECT).glob("*.jsonl"))) == 3, "the two that still share keep it"
    assert [p.stem for p in (api.home / ".claude-old" / "projects" / PROJECT).glob("*.jsonl")] == [THIRD]
    api.services.writes.undo_now(first.id)
    assert not (api.home / ".claude-shared").exists()
