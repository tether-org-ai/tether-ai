"""Find where a shared session's repository lives on this computer, and rewrite its paths to there (SDD 9.5, FR-SHR-05).

Tether.ai only reads the repository: remotes from `.git/config`, and `git cat-file` and `git merge-base` to compare
commits. It never runs fetch, checkout or anything else that changes it; the screen shows the command to run."""

import re
import shlex
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from tether.domain.sharing import RepoInfo
from tether.domain.uir import UIRSession
from tether.services.sharing import _git, remote_key

CommitState = Literal["same", "behind", "ahead", "diverged", "missing", "unknown"]
_REMOTE = re.compile(r'^\s*\[remote\s+"[^"]*"\]\s*$')
_URL = re.compile(r"^\s*url\s*=\s*(\S.*?)\s*$")


class Clone(BaseModel):
    path: Path
    remotes: list[str]
    last_active: datetime | None = None


class CloneState(BaseModel):
    path: Path
    state: CommitState
    branch: str | None = None
    head: str | None = None
    command: str | None = None
    """What the person could run to get to the shared commit. Tether.ai does not run it."""


def _git_config(folder: Path) -> Path | None:
    dot = folder / ".git"
    try:
        if dot.is_dir():
            return dot / "config"
        if dot.is_file():
            text = dot.read_text(encoding="utf-8", errors="replace").strip()
            if text.startswith("gitdir:"):
                gitdir = (folder / text.removeprefix("gitdir:").strip()).resolve()
                common = gitdir / "commondir"
                base = (gitdir / common.read_text().strip()).resolve() if common.is_file() else gitdir
                return base / "config"
    except OSError:
        return None
    return None


def remotes_of(folder: Path) -> list[str]:
    """The remote URLs in the folder's `.git/config` (a worktree's go to the main one), with their keys left to the
    caller."""
    config = _git_config(folder)
    if config is None:
        return []
    try:
        lines = config.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    urls: list[str] = []
    inside = False
    for line in lines:
        if line.lstrip().startswith("["):
            inside = bool(_REMOTE.match(line))
        elif inside and (match := _URL.match(line)):
            urls.append(match.group(1))
    return urls


def candidates(active: dict[Path, datetime | None], roots: list[Path]) -> dict[Path, datetime | None]:
    """The folders worth looking in: where sessions ran, the folders listed as project roots and what is directly in
    them, and the folders next to where sessions ran (a sibling clone). The value is when the folder was last used."""
    found: dict[Path, datetime | None] = dict(active)
    parents = {folder.parent for folder in active if folder.parent != folder}
    for root in [*roots, *parents]:
        found.setdefault(root, None)
        try:
            children = [child for child in root.iterdir() if child.is_dir()]
        except OSError:
            continue
        for child in children:
            found.setdefault(child, None)
    return found


def find_clones(repo: RepoInfo, found: dict[Path, datetime | None]) -> list[Clone]:
    """The folders whose remote is the package's repository, the most recently used first. Names are compared without
    regard to case: the hosts people share through do not tell `Acme/Api` and `acme/api` apart."""
    matches: list[Clone] = []
    for folder, last in found.items():
        urls = remotes_of(folder)
        if any(remote_key(url).lower() == repo.remote_key.lower() for url in urls):
            matches.append(Clone(path=folder, remotes=urls, last_active=last))
    return sorted(matches, key=lambda c: c.last_active.timestamp() if c.last_active else -1.0, reverse=True)


def commit_state(folder: Path, repo: RepoInfo) -> CloneState:
    """Whether the shared commit is in `folder` and how its checkout stands against it. Read-only, and only with
    commands that read refs and objects (`rev-parse`, `cat-file`, `merge-base`). It never runs `git status`: that
    compares files with the index and can run the clean filters a repository's own config names, and this folder was
    found by looking around, not chosen by the person."""
    head = _git(folder, "rev-parse", "HEAD")
    if head is None:
        return CloneState(path=folder, state="unknown")
    branch = _git(folder, "branch", "--show-current") or None
    base: dict[str, Any] = {"path": folder, "branch": branch, "head": head}
    if _git(folder, "cat-file", "-e", f"{repo.commit}^{{commit}}") is None:
        fetch = shlex.join(["git", "-C", str(folder), "fetch", "origin"])
        checkout = shlex.join(["git", "-C", str(folder), "checkout", repo.commit[:10]])
        return CloneState(**base, state="missing", command=f"{fetch} && {checkout}")
    if head == repo.commit:
        return CloneState(**base, state="same")
    shared_is_ancestor = _git(folder, "merge-base", "--is-ancestor", repo.commit, head) is not None
    head_is_ancestor = _git(folder, "merge-base", "--is-ancestor", head, repo.commit) is not None
    state: CommitState = "ahead" if shared_is_ancestor else "behind" if head_is_ancestor else "diverged"
    checkout = shlex.join(["git", "-C", str(folder), "checkout", repo.commit[:10]])
    return CloneState(**base, state=state, command=checkout)


def _swap(value: Any, pattern: re.Pattern[str], new: str) -> Any:
    if isinstance(value, str):
        return pattern.sub(lambda _: new, value)
    if isinstance(value, dict):
        return {k: _swap(v, pattern, new) for k, v in value.items()}
    if isinstance(value, list):
        return [_swap(v, pattern, new) for v in value]
    return value


def rewrite_paths(session: UIRSession, old: str, new: str) -> UIRSession:
    """The session with the sharer's working folder replaced by the local one wherever it is a whole path or the start
    of one (`/home/dana/api` and `/home/dana/api/src/x.py`, but not `/home/dana/api2`), in the folder field, the
    messages and the agent's own records."""
    if not old or old == new:
        return session
    pattern = re.compile(rf"(?<![\w.~-]){re.escape(old.rstrip('/'))}(?![\w.-])")
    document = _swap(session.model_dump(mode="json"), pattern, new.rstrip("/"))
    document["cwd"] = new
    return UIRSession.model_validate(document)
