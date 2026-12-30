"""Guards: what stops a plan before anything is touched (SDD 8.1)."""

import os
from datetime import timedelta
from pathlib import Path

import pytest

from tether.domain.operations import FileAction, WritePlan
from tether.engine.files import state_of
from tether.engine.guards import PlanRefused, check_plan

from .plans import NOW, create, plan_of


@pytest.fixture
def root(tmp_path: Path) -> Path:
    folder = tmp_path / "agent"
    folder.mkdir()
    return folder


def check(plan: WritePlan, root: Path, **changes: object) -> None:
    settings: dict[str, object] = {"roots": [root], "read_only": False, "now": NOW}
    check_plan(plan, **{**settings, **changes})  # type: ignore[arg-type]


def refused(plan: WritePlan, root: Path, **changes: object) -> PlanRefused:
    with pytest.raises(PlanRefused) as caught:
        check(plan, root, **changes)
    return caught.value


def test_a_plan_inside_the_roots_passes(root: Path) -> None:
    check(plan_of(create(root / "sessions" / "a.jsonl")), root)


def test_read_only_mode_stops_every_write(root: Path) -> None:
    assert refused(plan_of(create(root / "a")), root, read_only=True).code == "READ_ONLY_MODE"


def test_a_plan_older_than_ten_minutes_is_refused(root: Path) -> None:
    plan = plan_of(create(root / "a"))

    check(plan, root, now=NOW + timedelta(minutes=9))
    assert refused(plan, root, now=NOW + timedelta(minutes=10)).code == "PLAN_EXPIRED"


@pytest.mark.parametrize("where", ["elsewhere", "dotdot", "through-a-link"])
def test_a_path_outside_the_roots_is_refused(root: Path, tmp_path: Path, where: str) -> None:
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (root / "link").symlink_to(outside)
    path = {
        "elsewhere": outside / "a",
        "dotdot": root / ".." / "elsewhere" / "a",
        "through-a-link": root / "link" / "a",
    }[where]

    error = refused(plan_of(create(path)), root)

    assert error.code == "PATH_NOT_ALLOWED"
    assert error.paths == [path]


def test_a_project_folder_named_in_the_plan_is_allowed(root: Path, tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()

    check(plan_of(create(project / ".mcp.json"), projects=[project]), root)
    assert refused(plan_of(create(project / ".mcp.json")), root).code == "PATH_NOT_ALLOWED"


def test_deleting_a_link_is_judged_by_where_the_link_is_not_where_it_points(root: Path, tmp_path: Path) -> None:
    shared = tmp_path / "shared-skill"
    shared.mkdir()
    (root / "skill").symlink_to(shared)

    check(plan_of(FileAction(kind="delete", path=root / "skill", expected_hash=state_of(root / "skill"))), root)


def test_a_file_that_changed_since_the_plan_was_built_is_refused(root: Path) -> None:
    path = root / "config.toml"
    path.write_text("before")
    action = FileAction(kind="replace", path=path, content=b"after", expected_hash=state_of(path))
    plan = plan_of(action)

    check(plan, root)
    path.write_text("changed by the agent")
    error = refused(plan, root)

    assert (error.code, error.paths) == ("HASH_CONFLICT", [path])


def test_a_delete_of_a_file_that_is_already_gone_is_a_conflict(root: Path) -> None:
    path = root / "a"
    path.write_text("x")
    plan = plan_of(FileAction(kind="delete", path=path, expected_hash=state_of(path)))
    path.unlink()

    assert refused(plan, root).code == "HASH_CONFLICT"


def test_a_create_over_a_file_that_appeared_is_a_conflict(root: Path) -> None:
    plan = plan_of(create(root / "a"))
    (root / "a").write_text("someone else's")

    assert refused(plan, root).code == "HASH_CONFLICT"


def test_a_plan_with_its_contents_removed_cannot_be_applied(root: Path) -> None:
    plan = plan_of(create(root / "a")).without_content()

    assert refused(plan, root).code == "UNSUPPORTED"


def test_a_guard_stops_the_whole_plan_before_the_first_file_is_touched(root: Path) -> None:
    fine = create(root / "fine")
    bad = create(root.parent / "outside")

    refused(plan_of(fine, bad), root)

    assert not (root / "fine").exists()


def test_a_single_file_named_as_allowed_is_allowed_and_its_neighbours_are_not(root: Path, tmp_path: Path) -> None:
    state = tmp_path / ".claude.json"

    check(plan_of(create(state)), root, files=[state])
    assert refused(plan_of(create(tmp_path / ".other.json")), root, files=[state]).code == "PATH_NOT_ALLOWED"
    assert refused(plan_of(create(state)), root).code == "PATH_NOT_ALLOWED"


def test_a_folder_is_planned_over_one_the_plan_deletes_first(root: Path) -> None:
    target = root / "skills" / "review"
    target.mkdir(parents=True)
    (target / "SKILL.md").write_text("old")
    state = state_of(target)
    source = root / "elsewhere"
    source.mkdir()
    delete = FileAction(kind="delete", path=target, expected_hash=state)
    copy = FileAction(kind="copytree", path=target, target=source)

    check(plan_of(delete, copy), root)
    assert refused(plan_of(copy), root).code == "HASH_CONFLICT"


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write in a folder whatever its mode")
def test_a_plan_that_writes_where_nothing_can_be_written_is_refused_before_it_starts(root: Path) -> None:
    """A folder mounted read-only (Claude Desktop's, in the sample Compose file) is found when the plan is built, not
    when the write fails halfway."""
    locked = root / "sessions"
    locked.mkdir()
    locked.chmod(0o500)
    try:
        for action in (create(locked / "a.json"), create(locked / "deeper" / "a.json")):
            refusal = refused(plan_of(action), root)

            assert refusal.code == "NOT_WRITABLE"
            assert refusal.paths == [locked]
            assert "read-only" in str(refusal)
    finally:
        locked.chmod(0o700)


def test_a_plan_that_writes_where_it_can_is_not_refused_for_a_folder_that_does_not_exist_yet(root: Path) -> None:
    check(plan_of(create(root / "new" / "deeper" / "a.json")), root)


def test_a_folder_on_the_way_to_an_allowed_one_may_be_made_or_unmade_and_nothing_else(tmp_path: Path) -> None:
    """An agent with no skills folder yet: a copy makes it, and undo takes away what was made (with `rmdir`)."""
    (tmp_path / "agent").mkdir()
    root = tmp_path / "agent" / "config" / "skills"

    check(plan_of(FileAction(kind="mkdir", path=root), FileAction(kind="mkdir", path=root.parent)), root)

    assert (
        refused(plan_of(FileAction(kind="mkdir", path=tmp_path / "agent" / "other")), root).code == "PATH_NOT_ALLOWED"
    )
    gone = FileAction(kind="delete", path=root, expected_hash="absent")
    assert refused(plan_of(gone), root).code == "PATH_NOT_ALLOWED", "an allowed folder itself is never deleted"
