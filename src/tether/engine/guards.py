"""Guards (SDD 8.1): the checks that stop a plan before anything is touched.

They run when a plan is built and again just before it is applied. A plan that fails one changes nothing.
"""

import os
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from tether.domain.operations import FileAction, WritePlan
from tether.engine.files import ABSENT, state_of, written_path

_MAKES_ITS_PATH = ("create", "mkdir", "symlink", "copytree")


class PlanRefused(RuntimeError):
    """A guard stopped the plan. `code` is one of the API's error codes (api/errors.py)."""

    def __init__(self, code: str, message: str, paths: Sequence[Path] = ()) -> None:
        super().__init__(message)
        self.code = code
        self.paths = list(paths)


def check_plan(
    plan: WritePlan, *, roots: Sequence[Path], read_only: bool, now: datetime, files: Sequence[Path] = ()
) -> None:
    """Raise PlanRefused if the plan must not run. The live check is separate (engine/live.py).

    `roots` are the folders a plan may write in: the profile roots and the data folder. The plan adds its project
    folders. `files` are single files that may be written too, such as an agent's state file in the home folder.
    An agent version Tether.ai was not tested on is not checked here: it is a warning on the plan (ADR-15).
    """
    if read_only:
        raise PlanRefused("READ_ONLY_MODE", "The server was started read-only, so nothing is written.")
    if plan.expired(now):
        raise PlanRefused("PLAN_EXPIRED", "The plan is older than 10 minutes. Build it again.")
    stripped = [a.path for a in plan.actions if a.kind in ("create", "replace") and a.content is None]
    if stripped:
        raise PlanRefused(
            "UNSUPPORTED", "This plan was stored without its file contents and cannot be applied.", stripped
        )
    allowed = [root.resolve() for root in (*roots, *plan.projects)]
    single = {f.resolve() for f in files}
    outside = [
        path
        for a in plan.actions
        for path, real in _places(a)
        if not (_inside(real, allowed) or real in single or _on_the_way(a, allowed))
    ]
    if outside:
        raise PlanRefused("PATH_NOT_ALLOWED", "The plan writes outside the folders Tether.ai may change.", outside)
    unwritable = _unwritable(plan.actions)
    if unwritable:
        raise PlanRefused(
            "NOT_WRITABLE",
            "Tether.ai cannot write in "
            + ", ".join(str(folder) for folder in unwritable)
            + ": it is read-only here. With Docker, mount that folder without `:ro` to allow changes in it.",
            unwritable,
        )
    changed: list[Path] = []
    cleared: set[Path] = set()
    for action in plan.actions:
        if _changed_since_planned(action, cleared):
            changed.append(action.path)
        if action.kind in ("delete", "rmdir", "move"):  # nothing is at this path once it ran
            cleared.add(action.path)
    if changed:
        raise PlanRefused("HASH_CONFLICT", "A file changed after the plan was built. Build it again.", changed)


def _unwritable(actions: Sequence[FileAction]) -> list[Path]:
    """The folders the plan writes in that cannot be written: a read-only mount, or one that is not ours. Found now so
    that the preview says so, instead of the write failing halfway."""
    found: list[Path] = []
    for folder in (real.parent for action in actions for _, real in _places(action)):
        while not folder.exists() and folder != folder.parent:  # a folder the write makes is judged by where it starts
            folder = folder.parent
        if not os.access(folder, os.W_OK | os.X_OK) and folder not in found:
            found.append(folder)
    return found


def _places(action: FileAction) -> list[tuple[Path, Path]]:
    """Each path the action changes, as planned and as it really lands. A move changes two."""
    places = [(action.path, _real_path(action))]
    if action.kind == "move" and action.target is not None:
        places.append((action.target, action.target.parent.resolve() / action.target.name))
    return places


def _real_path(action: FileAction) -> Path:
    """Where the action really lands, with every link on the way resolved (a deleted link counts where it lies)."""
    if action.kind in ("delete", "mkdir", "symlink", "copytree", "move", "rmdir"):
        return action.path.parent.resolve() / action.path.name
    return written_path(action).resolve()


def _inside(path: Path, roots: Sequence[Path]) -> bool:
    return path.name not in ("", "..", ".") and any(path != root and path.is_relative_to(root) for root in roots)


def _on_the_way(action: FileAction, roots: Sequence[Path]) -> bool:
    """Making an allowed folder that is not there, or one above it. Undo names the same folders, and takes away only
    those the change made, and only empty (`rmdir`)."""
    if action.kind != "mkdir":
        return False
    path = _real_path(action)
    return any(root.is_relative_to(path) for root in roots)


def _changed_since_planned(action: FileAction, cleared: set[Path]) -> bool:
    """`cleared`: paths an earlier action of the plan deletes or moves away. Putting something there is how a replace is
    made."""
    if action.kind == "sqlite":
        return False  # a database changes all the time; its statements run in one transaction
    if action.kind == "rmdir":  # what is in it may change; it has to be empty by the time it is removed
        return action.path.is_symlink() or not action.path.is_dir()
    if action.kind == "move" and action.target is not None:
        # nothing is lost by a move, so the content may change; the place it goes to has to be free
        taken = os.path.lexists(action.target) and not any(action.target.is_relative_to(path) for path in cleared)
        return not os.path.lexists(action.path) or taken
    current = state_of(written_path(action))
    if action.kind in _MAKES_ITS_PATH:
        if action.path in cleared:
            return False
        return current != ABSENT and not (action.kind == "mkdir" and Path(action.path).is_dir())
    return current != action.expected_hash
