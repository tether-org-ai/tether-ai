"""Snapshots (SDD 8.2): what was there before a write, so that rollback and undo can put it back.

One folder per operation: `manifest.json` and private copies of the files under `files/`.
"""

import contextlib
import hashlib
import os
import shutil
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from tether.domain.base import Model
from tether.domain.credentials import CredentialAccessError, is_denied
from tether.domain.operations import FileAction, Gather
from tether.engine.files import file_hash, remove, sqlite_state, state_of, sync_folder, walk, write_atomic, written_path
from tether.engine.guards import PlanRefused
from tether.engine.rows import RowChange, are_back, changes_of, conflicts, put_back

FORMAT = 1
MANIFEST = "manifest.json"


class SnapshotError(RuntimeError):
    """A snapshot is missing or damaged, or something could not be restored."""


class SnapshotEntry(Model):
    path: Path
    kind: Literal["missing", "file", "folder", "symlink", "sqlite", "moved"]
    made: Literal["file", "folder", "tree", "link"] | None = None
    """For a missing path: what the write puts there."""
    sha256_before: str | None = None
    sha256_after: str | None = None
    mode: int | None = None
    mtime_ns: int | None = None
    blob: str | None = None
    link_target: str | None = None
    whole: bool = False
    """For a folder a delete took whole: every path inside it is in the manifest, so anything else found there
    when the change is undone was put there by the write (a copy that replaced it) and goes."""
    rows: list[RowChange] | None = None
    """For a database: the rows the write changes, the only ones that go back. None in older snapshots, and when the
    statements could not be tried on a copy: the whole database goes back."""
    log: bool = False
    """The agent adds lines to the end of this file: what was added since the write stays."""
    size_after: int | None = None
    private: bool = False
    """A database that also holds credentials: there are only `rows` and no copy (ADR-19)."""
    moved_to: Path | None = None
    """Where the write renamed this path to. Undo renames it back (ADR-21)."""
    emptied: bool = False
    """A folder the write removes once it is empty. Nothing in it is copied."""


class Manifest(Model):
    format: Literal[1] = 1
    op_id: str
    created_at: datetime
    entries: list[SnapshotEntry]
    gather: Gather | None = None


def free_space(folder: Path) -> int:
    """The bytes free on the disk of a folder, which may not have been made yet."""
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    return shutil.disk_usage(folder).free


class SnapshotStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def folder(self, op_id: str) -> Path:
        return self.root / op_id

    def take(self, op_id: str, actions: Sequence[FileAction], at: datetime, gather: Gather | None = None) -> Manifest:
        """Copy what the actions will change. The snapshot is complete and on disk when this returns, or not there."""
        for action in actions:
            _refuse_credentials(action)
        folder = self.folder(op_id)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder.mkdir(mode=0o700)
        try:
            (folder / "files").mkdir(mode=0o700)
            manifest = Manifest(op_id=op_id, created_at=at, entries=self._entries(folder, actions), gather=gather)
            self._save(manifest)
            sync_folder(folder / "files")
            sync_folder(self.root)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return manifest

    def size_for(self, actions: Sequence[FileAction]) -> int:
        """How many bytes `take` would copy for these actions."""
        sizes: dict[Path, int] = {}
        for action in actions:
            path = written_path(action)
            if action.private or action.kind in ("move", "rmdir") or path.is_symlink():
                continue
            if path.is_dir():
                found = list(walk(path)) if action.kind == "delete" else []
            else:
                log = path.with_name(f"{path.name}-wal")  # its pages end up in the copy of the database
                found = [path, log] if action.kind == "sqlite" else [path]
            sizes.update({p: p.stat().st_size for p in found if p.is_file() and not p.is_symlink()})
        return sum(sizes.values())

    def load(self, op_id: str) -> Manifest:
        try:
            return Manifest.model_validate_json((self.folder(op_id) / MANIFEST).read_bytes())
        except (OSError, ValidationError) as error:
            raise SnapshotError(f"the snapshot of {op_id} is missing or damaged") from error

    def record_after(self, op_id: str) -> Manifest:
        """Note how the write left each path, so that undo can tell whether it changed since."""
        manifest = self.load(op_id)
        entries = [
            entry.model_copy(
                update={
                    "sha256_after": state_now(entry),
                    "size_after": entry.path.stat().st_size if entry.log and entry.path.is_file() else None,
                }
            )
            for entry in manifest.entries
        ]
        manifest = manifest.model_copy(update={"entries": entries})
        self._save(manifest)
        return manifest

    def restore(self, op_id: str) -> None:
        """Put every path back as it was. All copies are checked first: a damaged snapshot changes nothing."""
        manifest = self.load(op_id)
        folder = self.folder(op_id)
        damaged = [
            str(entry.path)
            for entry in manifest.entries
            if entry.blob and not _blob_is_whole(folder / entry.blob, entry)
        ]
        if damaged:
            raise SnapshotError(f"the snapshot of {op_id} is damaged for {', '.join(damaged)}")
        failed: list[str] = []
        moved = [entry for entry in manifest.entries if entry.kind == "moved"]
        if moved:
            failed += _move_back(manifest, folder)
        failed += _gather(manifest)
        keep_files = bool(moved) or manifest.gather is not None
        # A profile that had no history of its own keeps what was added since: the folder stands where a link was made.
        kept = manifest.gather.into if manifest.gather and _holds_files(manifest.gather.into) else None
        entries = [e for e in manifest.entries if not (e.kind == "missing" and e.path == kept)]
        for entry in reversed(entries):
            if entry.kind == "missing":
                try:
                    _unmake(entry, keep_files=keep_files)
                except OSError:
                    failed.append(str(entry.path))
        for entry in entries:
            if entry.kind not in ("missing", "moved"):
                try:
                    _put_back(entry, folder, keep_files=keep_files)
                except (OSError, sqlite3.Error):
                    failed.append(str(entry.path))
        failed += _clear_strays(manifest)
        failed += [str(e.path) for e in entries if str(e.path) not in failed and not _is_back(e, folder)]
        if failed:
            raise SnapshotError(f"could not restore {', '.join(failed)}")

    def ids(self) -> list[str]:
        return sorted(path.name for path in self.root.iterdir() if path.is_dir()) if self.root.is_dir() else []

    def created_at(self, op_id: str) -> datetime:
        """When the snapshot was taken; for a damaged one, when its folder last changed."""
        try:
            return self.load(op_id).created_at
        except SnapshotError:
            return datetime.fromtimestamp(self.folder(op_id).stat().st_mtime, tz=UTC)

    def delete(self, op_id: str) -> None:
        shutil.rmtree(self.folder(op_id), ignore_errors=True)

    def size(self, op_id: str) -> int:
        return sum(path.stat().st_size for path in walk(self.folder(op_id)) if path.is_file())

    def _save(self, manifest: Manifest) -> None:
        write_atomic(self.folder(manifest.op_id) / MANIFEST, manifest.model_dump_json(indent=2).encode(), mode=0o600)

    def _entries(self, folder: Path, actions: Sequence[FileAction]) -> list[SnapshotEntry]:
        entries: dict[Path, SnapshotEntry] = {}

        unlinked = {a.path for a in actions if a.kind == "delete" and a.path.is_symlink()}

        def there(path: Path) -> bool:
            """Not a path that is only seen through a link the plan removes first."""
            return path.exists() and not any(parent in unlinked for parent in path.parents)

        def add_parents(path: Path) -> None:
            for parent in reversed(path.parents):
                if not there(parent) and parent not in unlinked and parent not in entries:
                    entries[parent] = SnapshotEntry(path=parent, kind="missing", made="folder")

        def add(
            path: Path, made: Literal["file", "folder", "tree", "link"], database: bool = False, log: bool = False
        ) -> None:
            if path in entries:
                return
            if not path.is_symlink() and not there(path):
                add_parents(path)
                entries[path] = SnapshotEntry(path=path, kind="missing", made=made, log=log)
                return
            changes = [a for a in actions if a.kind == "sqlite" and written_path(a) == path]
            statements = [s for a in changes for s in a.sql or []]
            if database and path.is_file() and any(a.private for a in changes):
                entries[path] = _rows_only(path, statements)
                return
            entry = _copy(path, folder, database)
            if entry.kind == "sqlite" and entry.blob:
                entry = entry.model_copy(update={"rows": changes_of(folder / entry.blob, statements)})
            entries[path] = entry.model_copy(update={"log": log and entry.kind == "file"})

        for action in actions:
            path = written_path(action)
            if action.kind == "move" and action.target is not None:
                entries.setdefault(path, SnapshotEntry(path=path, kind="moved", moved_to=action.target))
                add_parents(action.target)
            elif action.kind == "rmdir":
                mode = path.stat().st_mode & 0o7777
                entries.setdefault(path, SnapshotEntry(path=path, kind="folder", mode=mode, emptied=True))
            elif action.kind == "delete" and path.is_dir() and not path.is_symlink():
                add(path, "folder")
                entries[path] = entries[path].model_copy(update={"whole": True})
                for inner in walk(path):
                    add(inner, "file")
            else:
                made: dict[str, Literal["folder", "tree", "link"]] = {
                    "mkdir": "folder",
                    "copytree": "tree",
                    "symlink": "link",
                }
                add(path, made.get(action.kind, "file"), database=action.kind == "sqlite", log=action.log)
        return list(entries.values())


def _refuse_credentials(action: FileAction) -> None:
    """A plan that touches a credential file is refused whole, before anything is copied (FR-SAFE-09)."""
    for path in (action.path, action.target and action.path.parent / action.target):  # a link may be relative
        if path is None:
            continue
        inside = list(walk(path)) if path.is_dir() and not path.is_symlink() else []
        for candidate in (path, path.resolve(), *inside, *(inner.resolve() for inner in inside)):
            if is_denied(candidate):
                raise CredentialAccessError(f"{candidate.name} holds credentials and is never copied or changed")


def _rows_only(path: Path, statements: Sequence[tuple[str, tuple[object, ...]]]) -> SnapshotEntry:
    """The snapshot of a database that is never copied: the rows that change are all there is to go back to, so a change
    whose rows cannot be worked out is not made."""
    rows = changes_of(path, statements)
    if rows is None:
        raise PlanRefused(
            "UNSUPPORTED",
            f"Tether.ai could not work out which rows of {path.name} this changes. That file also holds sign-ins, so "
            "it is never copied, and without the rows the change could not be undone. If the agent is running, close "
            "it and try again.",
            [path],
        )
    if not rows:
        raise PlanRefused(
            "HASH_CONFLICT",
            f"Nothing in {path.name} would change: it already is that way, or the agent changed the session since this "
            "was planned. Look at the session again and retry.",
            [path],
        )
    stat = path.stat()
    return SnapshotEntry(
        path=path, kind="sqlite", mode=stat.st_mode & 0o7777, mtime_ns=stat.st_mtime_ns, rows=rows, private=True
    )


def _copy(path: Path, folder: Path, database: bool) -> SnapshotEntry:
    if path.is_symlink():
        return SnapshotEntry(path=path, kind="symlink", link_target=str(path.readlink()), sha256_before=state_of(path))
    stat = path.stat()
    mode = stat.st_mode & 0o7777
    if path.is_dir():
        return SnapshotEntry(path=path, kind="folder", mode=mode, sha256_before=state_of(path))
    blob = f"files/{hashlib.sha256(str(path).encode()).hexdigest()}"
    if database:
        _backup(path, folder / blob)
        (folder / blob).chmod(0o600)
        before = sqlite_state(folder / blob)
    else:
        write_atomic(folder / blob, path.read_bytes(), mode=0o600)
        before = file_hash(folder / blob)
    return SnapshotEntry(
        path=path,
        kind="sqlite" if database else "file",
        mode=mode,
        mtime_ns=stat.st_mtime_ns,
        blob=blob,
        sha256_before=before,
    )


def _backup(source: Path, target: Path) -> None:
    """Copy a database with SQLite itself, never byte for byte (SDD 8.2)."""
    reading = sqlite3.connect(source, timeout=2)
    writing = sqlite3.connect(target)
    try:
        reading.backup(writing)
    finally:
        writing.close()
        reading.close()


def _blob_is_whole(blob: Path, entry: SnapshotEntry) -> bool:
    try:
        return (sqlite_state(blob) if entry.kind == "sqlite" else file_hash(blob)) == entry.sha256_before
    except (OSError, sqlite3.Error):
        return False


def state_now(entry: SnapshotEntry) -> str | None:
    """How the entry's path is now, as `sha256_after` records it. None for folders: they hold other files too."""
    if entry.kind == "moved" or entry.emptied:
        return None  # a moved file may go on growing; where it went is what counts
    if entry.rows is not None:
        return None  # its rows say what the write changed; the agent goes on writing to the others
    if entry.made == "folder" or (entry.kind == "folder" and entry.path.is_dir()):
        return None  # other files may come and go in a folder; its contents have entries of their own
    if entry.kind == "sqlite" or (entry.made == "file" and _is_database(entry.path)):
        return sqlite_state(entry.path)
    return state_of(entry.path)


def _is_database(path: Path) -> bool:
    """Whether a file a write made is a database: a later change that was undone leaves it the same rows in other
    bytes."""
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as handle:
        return handle.read(16) == b"SQLite format 3\0"


def changed_since(entry: SnapshotEntry) -> bool:
    """Whether something else changed what the write changed, so that undoing it would lose that."""
    if entry.moved_to is not None:
        return not os.path.lexists(entry.moved_to)
    if entry.rows is not None:
        return conflicts(entry.path, entry.rows)
    if entry.sha256_after is None or state_now(entry) == entry.sha256_after:
        return False
    return _added_since(entry) is None


def _added_since(entry: SnapshotEntry) -> bytes | None:
    """What the agent added to the end of a log since the write. None when the file is not a log, or no longer starts
    with what the write left there."""
    if not entry.log or entry.size_after is None or not entry.path.is_file():
        return None
    body = entry.path.read_bytes()
    left = hashlib.sha256(body[: entry.size_after]).hexdigest()
    return body[entry.size_after :] if left == entry.sha256_after else None


def _move_back(manifest: Manifest, folder: Path) -> list[str]:
    """Bring back the folders the files were in, then the files. A folder that became a link is unlinked first, so
    nothing is renamed through it. Returns what could not be done."""
    failed: list[str] = []
    for entry in sorted((e for e in manifest.entries if e.kind == "folder"), key=lambda e: len(e.path.parts)):
        try:
            _put_back(entry, folder, keep_files=True)
        except OSError:
            failed.append(str(entry.path))
    for entry in reversed(manifest.entries):
        destination = entry.moved_to
        if destination is None or not os.path.lexists(destination) or os.path.lexists(entry.path):
            continue  # not moved yet, already back, or removed since by someone else
        try:
            entry.path.parent.mkdir(parents=True, exist_ok=True)
            destination.rename(entry.path)
        except OSError:
            failed.append(str(entry.path))
    return failed


def gathered(manifest: Manifest) -> list[tuple[Path, Path]]:
    """The files added to the shared folder since the change, and where each goes. The moved ones are not among them:
    they are renamed back to where they were."""
    gather = manifest.gather
    if gather is None or gather.folder.is_symlink() or not gather.folder.is_dir():
        return []
    moved = {entry.moved_to for entry in manifest.entries if entry.moved_to is not None}
    kept = set(gather.keep)
    found: list[tuple[Path, Path]] = []
    for path in sorted(walk(gather.folder)):
        if (path.is_dir() and not path.is_symlink()) or path in moved:
            continue
        rel = path.relative_to(gather.folder)
        if rel.as_posix() in kept:
            continue
        root = next((home for prefix, home in gather.follow.items() if rel.is_relative_to(prefix)), gather.into)
        found.append((path, root / rel))
    return found


def _gather(manifest: Manifest) -> list[str]:
    """Move what was added to the shared folder out of it. Returns what could not be moved."""
    gather = manifest.gather
    moves = gathered(manifest)
    if gather is None:
        return []
    failed: list[str] = []
    if moves and gather.into.is_symlink():
        gather.into.unlink()  # this profile had no history of its own: a folder takes the link's place
    for source, destination in moves:
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            if os.path.lexists(destination):
                raise FileExistsError(destination)
            source.rename(destination)
        except OSError:
            failed.append(str(source))
    _remove_emptied(gather)
    return failed


def _remove_emptied(gather: Gather) -> None:
    """Remove the folders inside the shared one that are empty now and were not there before the change."""
    if gather.folder.is_symlink() or not gather.folder.is_dir():
        return
    kept = set(gather.keep)
    folders = [p for p in walk(gather.folder) if p.is_dir() and not p.is_symlink()]
    for path in sorted(folders, key=lambda p: len(p.parts), reverse=True):
        if path.relative_to(gather.folder).as_posix() not in kept:
            with contextlib.suppress(OSError):  # it still holds something
                path.rmdir()


def _holds_files(path: Path) -> bool:
    if path.is_symlink() or not path.is_dir():
        return False
    return any(inner.is_symlink() or not inner.is_dir() for inner in walk(path))


def _unmake(entry: SnapshotEntry, *, keep_files: bool = False) -> None:
    """`keep_files`: the write only moved files, so a folder where it made a link must not be removed with what is in
    it."""
    if entry.made != "folder" and keep_files and _holds_files(entry.path):
        raise OSError(f"{entry.path} holds files")
    if entry.made != "folder":
        if added := _added_since(entry):
            write_atomic(entry.path, added)
        else:
            remove(entry.path)
    elif entry.path.is_dir():
        with contextlib.suppress(OSError):  # someone else put a file in it: it stays
            entry.path.rmdir()


def _clear_strays(manifest: Manifest) -> list[str]:
    """Remove what a write put inside a folder that was taken whole, so that the folder comes back as it was."""
    known = {entry.path for entry in manifest.entries}
    failed: list[str] = []
    for entry in manifest.entries:
        if not entry.whole or not entry.path.is_dir() or entry.path.is_symlink():
            continue
        for current, dirs, names in os.walk(entry.path, topdown=False, followlinks=False):
            for name in (*names, *dirs):
                stray = Path(current) / name
                if stray not in known:
                    try:
                        remove(stray)
                    except OSError:
                        failed.append(str(stray))
    return failed


def _put_back(entry: SnapshotEntry, folder: Path, *, keep_files: bool = False) -> None:
    path = entry.path
    if entry.kind == "symlink":
        if keep_files and _holds_files(path):
            raise OSError(f"{path} holds files")
        remove(path)
        path.symlink_to(str(entry.link_target))
    elif entry.kind == "folder":
        if path.is_symlink() or path.is_file():
            path.unlink()
        path.mkdir(exist_ok=True)
        path.chmod(entry.mode or 0o700)
    elif entry.rows is not None and path.is_file():
        put_back(path, entry.rows)
    elif entry.kind == "sqlite" and entry.blob is None:
        raise FileNotFoundError(f"{path} is gone, and no copy of it was made")
    elif entry.kind == "sqlite":
        _backup(folder / str(entry.blob), path)
        path.chmod(entry.mode or 0o600)
    else:
        if path.is_dir() or path.is_symlink():
            remove(path)
        added = _added_since(entry)
        body = (folder / str(entry.blob)).read_bytes()
        write_atomic(path, body + (added or b""), entry.mode, None if added else entry.mtime_ns)


def _is_back(entry: SnapshotEntry, folder: Path) -> bool:
    if entry.moved_to is not None:  # seen through a link that was put back, both names are the one file
        there = os.path.lexists(entry.moved_to)
        return not there or (entry.path.exists() and entry.path.samefile(entry.moved_to))
    if entry.kind == "missing":
        return entry.made == "folder" or entry.log or state_of(entry.path) == "absent"
    if entry.rows is not None:
        return are_back(entry.path, entry.rows)
    if entry.log and entry.blob and entry.path.is_file():
        return entry.path.read_bytes().startswith((folder / entry.blob).read_bytes())
    if entry.kind == "folder":
        return entry.path.is_dir()
    current = sqlite_state(entry.path) if entry.kind == "sqlite" else state_of(entry.path)
    return current == entry.sha256_before
