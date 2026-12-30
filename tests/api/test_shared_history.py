"""Shared history for Claude Code profiles (SDD 10.4, FR-ACC-05): several profiles whose `projects/` is a link to one
folder."""

import json
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.api.conftest import Api, signed_in_api
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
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
