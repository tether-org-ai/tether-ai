"""Shared history for Claude Code profiles (SDD 10.4): each profile's `projects/` becomes a link to one folder.

The transcripts are renamed into the shared folder, never copied. A file the shared folder already has is set aside, and
a session that two profiles hold with different content stops the setup.
"""

import filecmp
import os
from collections.abc import Iterator, Sequence
from pathlib import Path, PurePath

from tether.adapters.claude.profiles import AGENT, UUID_NAME
from tether.adapters.sdk.history import HistoryDraft, HistoryRefused, Join
from tether.domain.identity import Profile, SessionRef
from tether.domain.operations import FileAction, Gather, SessionCheck

DEFAULT_SHARED = (".claude-shared", "projects")
NAMED_AT_MOST = 5
CLEANUP = (
    "Claude Code deletes transcripts older than cleanupPeriodDays in the background after a session starts (30 days by "
    "default). With one shared history, the profile with the shortest setting decides for all of them."
)
OWN = (
    "Each profile keeps its own sign-in, settings, skills and the list of prompts you typed. Claude Code's auto memory "
    "is kept with the history, so it is shared too."
)


def sharing(profile: Profile, everyone: Sequence[Profile]) -> list[str]:
    """The profiles whose `projects/` is the same folder as this one's, in the order they are found. Empty when the
    profile's history is its own."""
    projects = profile.root / "projects"
    if profile.kind != "config-dir" or not projects.is_dir():
        return []
    real = projects.resolve()
    found = [p.id for p in everyone if p.kind == "config-dir" and (p.root / "projects").resolve() == real]
    return found if len(found) > 1 else []


def shared_folder(home: Path, wanted: str | None) -> Path:
    if not wanted:
        return home.joinpath(*DEFAULT_SHARED)
    path = home / wanted[2:] if wanted.startswith("~/") else Path(wanted)
    if not path.is_absolute():
        raise HistoryRefused("Give the shared folder as a full path, such as ~/.claude-shared/projects.")
    return Path(os.path.normpath(path))


def draft(profiles: Sequence[Profile], shared: Path, everyone: Sequence[Profile]) -> HistoryDraft:
    """What it takes for `profiles` to share `shared`. `everyone` is every profile on the computer."""
    chosen = list({p.id: p for p in profiles}.values())
    if len(chosen) < 2:
        raise HistoryRefused("Choose two or more Claude Code profiles.")
    if any(p.kind != "config-dir" for p in chosen):
        raise HistoryRefused("Only Claude Code profiles can share a history, not Claude Desktop accounts.")
    joining = _joining(chosen, shared, everyone)
    made = HistoryDraft(shared=shared, set_aside=shared.with_name(f"{shared.name}-set-aside"), warnings=[CLEANUP, OWN])
    if not shared.is_dir():
        made.actions.append(FileAction(kind="mkdir", path=shared))
    _Merge(made, [p for p in chosen if p not in joining]).run(joining)
    return made


def _joining(chosen: list[Profile], shared: Path, everyone: Sequence[Profile]) -> list[Profile]:
    """The chosen profiles that do not share the folder yet, once the folder and their links are found usable."""
    real = shared.resolve()
    if shared.is_symlink() or (shared.exists() and not shared.is_dir()):
        raise HistoryRefused(f"{shared} is not a plain folder.")
    for profile in everyone:
        if profile.kind == "config-dir" and real.is_relative_to(profile.root.resolve()):
            raise HistoryRefused(f"The shared folder cannot be inside a profile's folder ({profile.root}).")
    joining: list[Profile] = []
    for profile in chosen:
        projects = profile.root / "projects"
        if projects.is_symlink():
            if projects.resolve() != real:
                raise HistoryRefused(f"{projects} is already a link to {projects.resolve()}.")
            continue
        if projects.exists() and not projects.is_dir():
            raise HistoryRefused(f"{projects} is not a folder.")
        if real.is_relative_to(projects.resolve()) or projects.resolve().is_relative_to(real):
            raise HistoryRefused(f"The shared folder cannot be inside {projects}, or hold it.")
        joining.append(profile)
    if not joining:
        raise HistoryRefused("These profiles already share one history.")
    return joining


class _Merge:
    def __init__(self, made: HistoryDraft, sharing: list[Profile]) -> None:
        self.made = made
        self.sharing = sharing
        """The chosen profiles that share the folder already."""
        self.files: dict[PurePath, Path] = {}
        """Each file the shared folder will have, and where it is now."""
        self.owner: dict[PurePath, Profile] = {}
        self.differing: list[PurePath] = []
        self.used: set[Path] = set()
        self.follow: dict[str, Path] = {}
        """The folder of a moved session's own files, and the history the session came from."""

    def run(self, joining: list[Profile]) -> None:
        sessions: dict[str, set[str]] = {p.id: set() for p in (*self.sharing, *joining)}
        everywhere: dict[str, None] = dict.fromkeys(_transcripts(self.made.shared))
        for profile in self.sharing:
            sessions[profile.id].update(everywhere)
        names: set[str] = set()
        before = [path.relative_to(self.made.shared).as_posix() for path, _ in _walk(self.made.shared)]
        for profile in joining:
            name = profile.root.name
            while name in names:
                name += "-2"
            names.add(name)
            projects = profile.root / "projects"
            sessions[profile.id].update(_transcripts(projects))
            everywhere.update(dict.fromkeys(_transcripts(projects)))
            self._join(profile, projects, name)
        if not self.sharing:  # this change makes the shared history, so undoing it ends it
            self._gather_on_undo(joining, before)
        for profile in (*self.sharing, *joining):
            missing = next((s for s in everywhere if s not in sessions[profile.id]), None)
            if missing:
                ref = SessionRef(agent=AGENT, profile_id=profile.id, native_id=missing)
                self.made.checks.append(SessionCheck(ref=ref))
        if self.differing:
            named = ", ".join(str(p) for p in self.differing[:NAMED_AT_MOST])
            more = len(self.differing) - NAMED_AT_MOST
            self.made.cautions.append(
                f"Some files differ between the profiles. The shared folder gets the first one, and the others are set "
                f"aside in {self.made.set_aside}: {named}{f' and {more} more' if more > 0 else ''}."
            )

    def _join(self, profile: Profile, projects: Path, name: str) -> None:
        join = Join(profile=profile, projects=projects)
        folders: list[Path] = []
        for path, is_folder in _walk(projects):
            if is_folder:
                folders.append(path)
                continue
            rel = path.relative_to(projects)
            destination = self._place(profile, path, rel)
            if destination is None:
                destination = self._aside(name, rel)
                join.set_aside += 1
            else:
                join.moved += 1
                if len(rel.parts) == 2 and (session := _session_of(rel)):
                    self.follow[f"{rel.parts[0]}/{session}"] = projects
            self.made.actions.append(FileAction(kind="move", path=path, target=destination))
        if projects.is_dir():
            deepest_first = sorted(folders, key=lambda p: len(p.parts), reverse=True)
            self.made.actions += [FileAction(kind="rmdir", path=folder) for folder in (*deepest_first, projects)]
        # relative, so the link also works where the home folder is mounted somewhere else
        target = Path(os.path.relpath(self.made.shared, projects.parent))
        self.made.actions.append(FileAction(kind="symlink", path=projects, target=target))
        self.made.joins.append(join)

    def _gather_on_undo(self, joining: list[Profile], before: list[str]) -> None:
        folders = [profile.root / "projects" for profile in joining]
        into = next((projects for projects in folders if projects.is_dir()), folders[0])
        self.made.gather = Gather(folder=self.made.shared, into=into, follow=self.follow, keep=before)
        self.made.warnings.append(f"If you undo this, the sessions made since go to {into.parent}.")

    def _place(self, profile: Profile, path: Path, rel: PurePath) -> Path | None:
        """Where in the shared folder the file goes. None: the folder has one of this name, so it is set aside."""
        destination = self.made.shared / rel
        for parent in list(rel.parents)[:-1]:
            if parent in self.files or _is_file(self.made.shared / parent):
                raise HistoryRefused(f"{parent} is a file in one profile and a folder in another.")
        holder = self.files.get(rel) or (destination if os.path.lexists(destination) else None)
        if holder is None:
            self.files[rel] = path
            self.owner[rel] = profile
            return destination
        if _same(holder, path):
            return None
        if session := _session_of(rel):
            other = self.owner.get(rel)
            where = str(other.root) if other else str(self.made.shared)
            raise HistoryRefused(
                f"The session {session} is different in {where} and in {profile.root}. Delete one of the two first."
            )
        self.differing.append(rel)
        return None

    def _aside(self, name: str, rel: PurePath) -> Path:
        wanted = self.made.set_aside / name / rel
        found, number = wanted, 1
        while found in self.used or os.path.lexists(found):
            number += 1
            found = wanted.with_name(f"{wanted.stem} ({number}){wanted.suffix}")
        self.used.add(found)
        return found


def _walk(folder: Path) -> Iterator[tuple[Path, bool]]:
    """Every entry under `folder` and whether it is a folder. A link is an entry of its own and is not followed."""
    if not folder.is_dir():
        return
    for path in sorted(folder.iterdir()):
        is_folder = path.is_dir() and not path.is_symlink()
        yield path, is_folder
        if is_folder:
            yield from _walk(path)


def _is_file(path: Path) -> bool:
    return os.path.lexists(path) and (path.is_symlink() or not path.is_dir())


def _same(a: Path, b: Path) -> bool:
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and a.readlink() == b.readlink()
    return a.is_file() and b.is_file() and filecmp.cmp(a, b, shallow=False)


def _session_of(rel: PurePath) -> str | None:
    """The session a file under `projects/` belongs to: `<project>/<id>.jsonl`, or anything in `<project>/<id>/`."""
    if len(rel.parts) < 2:
        return None
    name = rel.parts[1]
    if len(rel.parts) == 2:
        if not name.endswith(".jsonl"):
            return None
        name = name.removesuffix(".jsonl")
    return name if UUID_NAME.match(name) else None


def _transcripts(projects: Path) -> Iterator[str]:
    for path in sorted(projects.glob("*/*.jsonl")):
        if UUID_NAME.match(path.stem):
            yield path.stem
