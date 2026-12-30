"""The project a new session belongs to (docs/formats/opencode.md).

OpenCode names a project by the first commit of its git repository, or by its folder when there is none. A folder that
can't be looked at here (Tether.ai in a container sees none of them, and has no git) belongs to the project OpenCode
already knows there. When the guess is wrong OpenCode still opens the session, and gives it the right project itself.
"""

import hashlib
import os
import sqlite3
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePath

from tether.adapters.sdk.sqlite import Statement, insert_row


@dataclass(frozen=True)
class Project:
    id: str
    path: str
    """The session's folder inside the project; empty for the project's own folder."""
    rows: list[Statement]
    """What the database does not have yet."""


def _git_root(folder: Path) -> Path | None:
    return next((place for place in (folder, *folder.parents) if (place / ".git").exists()), None)


def _first_commit(root: Path) -> str | None:
    try:
        done = subprocess.run(  # noqa: S603 - fixed arguments, no shell
            ["git", "-C", str(root), "rev-list", "--max-parents=0", "HEAD"],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            env={"GIT_OPTIONAL_LOCKS": "0", "PATH": os.environ.get("PATH", "")},
        )
    except (OSError, subprocess.SubprocessError):
        return None
    commits = done.stdout.split()
    return min(commits) if done.returncode == 0 and commits else None


def _inside(folder: str, root: str) -> str | None:
    """`folder` relative to `root`, or None when it is not in it."""
    try:
        path = PurePath(folder).relative_to(root).as_posix()
    except ValueError:
        return None
    return "" if path == "." else path


@dataclass(frozen=True)
class _Known:
    id: str
    root: str
    is_git: bool
    has_worktree: bool


def _known(db: sqlite3.Connection, folder: str, *, exactly: bool) -> _Known | None:
    """The closest project OpenCode has for the folder."""
    found = [
        _Known(r["id"], r["root"], r["vcs"] is not None, bool(r["listed"]))
        for r in db.execute(
            "SELECT w.project_id AS id, w.directory AS root, p.vcs, 1 AS listed"
            " FROM worktree w JOIN project p ON p.id = w.project_id UNION ALL"
            " SELECT id, worktree, vcs, 0 FROM project"
        )
    ]
    # a project without git is its folder and nothing below it
    mine = [k for k in found if k.root == folder or (not exactly and k.is_git and _inside(folder, k.root))]
    return max(mine, key=lambda k: (len(k.root), k.has_worktree), default=None)


def _if_missing(statement: Statement) -> Statement:
    """OpenCode may add the same row before the plan is applied."""
    return statement[0].replace("INSERT INTO", "INSERT OR IGNORE INTO", 1), statement[1]


def _worktree(project: str, root: str, now: int) -> Statement:
    return _if_missing(insert_row("worktree", {"project_id": project, "directory": root, "time_created": now}))


def project_of(db: sqlite3.Connection, folder: str, now: int) -> Project:
    place = Path(folder)
    seen = place.is_dir()
    git = _git_root(place) if seen else None
    root = str(git) if git else folder
    known = _known(db, root, exactly=seen)
    if known is not None:
        missing = known.is_git and not known.has_worktree
        rows = [_worktree(known.id, known.root, now)] if missing else []
        return Project(known.id, _inside(folder, known.root) or "", rows)
    commit = _first_commit(git) if git else None
    own = hashlib.sha1(f"directory:{root}".encode(), usedforsecurity=False).hexdigest()
    row = {
        "id": commit or own,
        "worktree": root,
        "vcs": "git" if git else None,
        "time_created": now,
        "time_updated": now,
        "sandboxes": "[]",
    }
    rows = [_if_missing(insert_row("project", row))]
    if git:
        rows.append(_worktree(commit or own, root, now))
    return Project(commit or own, _inside(folder, root) or "", rows)
