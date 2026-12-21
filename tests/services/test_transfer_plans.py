"""Where a session sent to another agent goes: a session that ran in a Claude Code worktree goes to its project."""

import shutil
import subprocess
from pathlib import Path

import pytest

from tether.services.transfer_plans import project_of_worktree


def git(*args: str, cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)  # noqa: S603, S607 - test setup


def test_a_worktree_folder_that_is_gone_goes_by_its_name() -> None:
    assert project_of_worktree("/work/api/.claude/worktrees/fix-login") == "/work/api"
    assert project_of_worktree("/work/api/.claude/worktrees/fix-login/") == "/work/api"
    assert project_of_worktree("C:\\work\\api\\.claude\\worktrees\\fix") == "C:\\work\\api"


@pytest.mark.parametrize(
    "folder",
    [
        "/work/api",
        "/work/api/.claude",
        "/work/api/.claude/worktrees",
        "/work/api/.claude/worktrees/fix/src",  # inside a worktree: keeps its own folder
        "/work/api/.claude/worktreesx/fix",
        "/work/api/claude/worktrees/fix",
    ],
)
def test_any_other_folder_is_not_a_worktree(folder: str) -> None:
    assert project_of_worktree(folder) is None


@pytest.mark.skipif(shutil.which("git") is None, reason="git")
def test_a_worktree_that_exists_must_belong_to_that_project_in_git(tmp_path: Path) -> None:
    repo = tmp_path / "api"
    repo.mkdir()
    git("init", "-q", cwd=repo)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x", cwd=repo)
    real = repo / ".claude" / "worktrees" / "fix"
    git("worktree", "add", "-q", "--detach", str(real), cwd=repo)
    assert project_of_worktree(str(real)) == str(repo)

    # a folder with that name that is its own repository, not a worktree of the project, keeps its own folder
    other = tmp_path / "other" / ".claude" / "worktrees" / "fix"
    other.mkdir(parents=True)
    git("init", "-q", cwd=other)
    assert project_of_worktree(str(other)) is None
