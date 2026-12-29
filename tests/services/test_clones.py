"""Find the local clone of a shared repository (FR-SHR-05, SDD 9.5)."""

import subprocess
from datetime import UTC, datetime
from pathlib import Path

from tether.domain.sharing import RepoInfo
from tether.services import clones
from tether.services.sharing import repo_info

NOW = datetime(2026, 12, 18, tzinfo=UTC)


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)  # noqa: S603, S607
    return done.stdout.strip()


def make_repo(folder: Path, remote: str) -> Path:
    folder.mkdir(parents=True)
    git(folder, "init", "-q", "-b", "main")
    git(folder, "config", "user.email", "a@b.c")
    git(folder, "config", "user.name", "Dana")
    git(folder, "remote", "add", "origin", remote)
    (folder / "a.txt").write_text("a")
    git(folder, "add", "a.txt")
    git(folder, "commit", "-q", "-m", "first")
    return folder


def test_a_clone_is_found_by_its_remote_however_it_is_written(tmp_path: Path) -> None:
    mine = make_repo(tmp_path / "work" / "billing", "git@github.com:Acme/Billing-API.git")
    make_repo(tmp_path / "work" / "other", "https://github.com/acme/other.git")
    shared = RepoInfo(
        remote_url="https://github.com/acme/billing-api.git",
        remote_key="github.com/acme/billing-api",
        branch="main",
        commit="0" * 40,
        dirty=False,
    )

    found = clones.find_clones(shared, clones.candidates({}, [tmp_path / "work"]))

    assert [c.path for c in found] == [mine]


def test_sibling_folders_of_where_sessions_ran_are_looked_in(tmp_path: Path) -> None:
    ran = tmp_path / "work" / "something"
    ran.mkdir(parents=True)
    mine = make_repo(tmp_path / "work" / "billing", "https://github.com/acme/billing-api.git")

    found = clones.candidates({ran: NOW}, [])

    assert mine in found


def test_the_commit_is_compared_without_changing_the_repository(tmp_path: Path) -> None:
    sharer = make_repo(tmp_path / "sharer", "https://github.com/acme/x.git")
    shared_at = repo_info(sharer)
    assert shared_at is not None
    mine = tmp_path / "mine"
    subprocess.run(["git", "clone", "-q", str(sharer), str(mine)], check=True)  # noqa: S603, S607
    before = sorted(p.name for p in (mine / ".git").iterdir())

    same = clones.commit_state(mine, shared_at)
    (mine / "b.txt").write_text("b")
    git(mine, "config", "user.email", "a@b.c")
    git(mine, "config", "user.name", "Dana")
    git(mine, "add", "b.txt")
    git(mine, "commit", "-q", "-m", "second")
    ahead = clones.commit_state(mine, shared_at)
    git(sharer, "commit", "-q", "--allow-empty", "-m", "newer")
    newer = repo_info(sharer)
    assert newer is not None
    missing = clones.commit_state(mine, newer)

    assert (same.state, ahead.state, missing.state) == ("same", "ahead", "missing")
    assert missing.command is not None
    assert "fetch" in missing.command
    assert sorted(p.name for p in (mine / ".git").iterdir() if p.name in before) == before


def test_the_commands_shown_to_the_person_are_quoted_for_a_folder_with_odd_characters(tmp_path: Path) -> None:
    sharer = make_repo(tmp_path / "sharer", "https://github.com/acme/x.git")
    shared = repo_info(sharer)
    assert shared is not None
    odd = tmp_path / "my work; touch pwned"
    subprocess.run(["git", "clone", "-q", str(sharer), str(odd)], check=True)  # noqa: S603, S607
    git(sharer, "commit", "-q", "--allow-empty", "-m", "newer")
    newer = repo_info(sharer)
    assert newer is not None

    state = clones.commit_state(odd, newer)

    assert state.command is not None
    assert f"'{odd}'" in state.command


def test_a_repository_cannot_run_a_program_through_its_own_config(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "evil", "https://github.com/acme/x.git")
    marker = tmp_path / "ran"
    git(repo, "config", "core.fsmonitor", f"touch {marker}")
    shared = repo_info(repo)

    assert shared is not None
    assert not marker.exists()


def test_a_commit_that_is_not_a_hash_is_refused_when_the_manifest_is_read() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        RepoInfo(remote_url="u", remote_key="k", commit="--upload-pack=touch x")


def test_looking_at_a_clone_never_runs_a_filter_its_config_names(tmp_path: Path) -> None:
    sharer = make_repo(tmp_path / "sharer", "https://github.com/acme/x.git")
    shared = repo_info(sharer)
    assert shared is not None
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(sharer), str(other)], check=True)  # noqa: S603, S607
    marker = tmp_path / "filter-ran"
    git(other, "config", "filter.x.clean", f"touch {marker}; cat")
    (other / ".gitattributes").write_text("* filter=x\n")
    (other / "a.txt").write_text("changed")

    clones.commit_state(other, shared)

    assert not marker.exists()
