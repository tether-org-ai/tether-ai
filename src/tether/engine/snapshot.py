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
from tether.domain.operations import FileAction
from tether.engine.files import file_hash, remove, sqlite_state, state_of, sync_folder, walk, write_atomic, written_path

FORMAT = 1
MANIFEST = "manifest.json"


class SnapshotError(RuntimeError):
    """A snapshot is missing or damaged, or something could not be restored."""


class SnapshotEntry(Model):
    path: Path
    kind: Literal["missing", "file", "folder", "symlink", "sqlite"]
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


class Manifest(Model):
    format: Literal[1] = 1
    op_id: str
    created_at: datetime
    entries: list[SnapshotEntry]


class SnapshotStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def folder(self, op_id: str) -> Path:
        return self.root / op_id

    def take(self, op_id: str, actions: Sequence[FileAction], at: datetime) -> Manifest:
        """Copy what the actions will change. The snapshot is complete and on disk when this returns, or not there."""
        for action in actions:
            _refuse_credentials(action)
        folder = self.folder(op_id)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder.mkdir(mode=0o700)
        try:
            (folder / "files").mkdir(mode=0o700)
            manifest = Manifest(op_id=op_id, created_at=at, entries=self._entries(folder, actions))
            self._save(manifest)
            sync_folder(folder / "files")
            sync_folder(self.root)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return manifest

    def load(self, op_id: str) -> Manifest:
        try:
            return Manifest.model_validate_json((self.folder(op_id) / MANIFEST).read_bytes())
        except (OSError, ValidationError) as error:
            raise SnapshotError(f"the snapshot of {op_id} is missing or damaged") from error

    def record_after(self, op_id: str) -> Manifest:
        """Note how the write left each path, so that undo can tell whether it changed since."""
        manifest = self.load(op_id)
        entries = [entry.model_copy(update={"sha256_after": state_now(entry)}) for entry in manifest.entries]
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
        for entry in reversed(manifest.entries):
            if entry.kind == "missing":
                try:
                    _unmake(entry)
                except OSError:
                    failed.append(str(entry.path))
        for entry in manifest.entries:
            if entry.kind != "missing":
                try:
                    _put_back(entry, folder)
                except (OSError, sqlite3.Error):
                    failed.append(str(entry.path))
        failed += _clear_strays(manifest)
        failed += [str(e.path) for e in manifest.entries if str(e.path) not in failed and not _is_back(e)]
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

        def add(path: Path, made: Literal["file", "folder", "tree", "link"], database: bool = False) -> None:
            if path in entries:
                return
            if not path.is_symlink() and not path.exists():
                for parent in reversed(path.parents):
                    if not parent.exists() and parent not in entries:
                        entries[parent] = SnapshotEntry(path=parent, kind="missing", made="folder")
                entries[path] = SnapshotEntry(path=path, kind="missing", made=made)
                return
            entries[path] = _copy(path, folder, database)

        for action in actions:
            path = written_path(action)
            if action.kind == "delete" and path.is_dir() and not path.is_symlink():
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
                add(path, made.get(action.kind, "file"), database=action.kind == "sqlite")
        return list(entries.values())


def _refuse_credentials(action: FileAction) -> None:
    """A plan that touches a credential file is refused whole, before anything is copied (FR-SAFE-09)."""
    for path in (action.path, action.target):
        if path is None:
            continue
        inside = list(walk(path)) if path.is_dir() and not path.is_symlink() else []
        for candidate in (path, path.resolve(), *inside, *(inner.resolve() for inner in inside)):
            if is_denied(candidate):
                raise CredentialAccessError(f"{candidate.name} holds credentials and is never copied or changed")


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
    if entry.made == "folder" or (entry.kind == "folder" and entry.path.is_dir()):
        return None  # other files may come and go in a folder; its contents have entries of their own
    return sqlite_state(entry.path) if entry.kind == "sqlite" else state_of(entry.path)


def _unmake(entry: SnapshotEntry) -> None:
    if entry.made != "folder":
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


def _put_back(entry: SnapshotEntry, folder: Path) -> None:
    path = entry.path
    if entry.kind == "symlink":
        remove(path)
        path.symlink_to(str(entry.link_target))
    elif entry.kind == "folder":
        if path.is_symlink() or path.is_file():
            path.unlink()
        path.mkdir(exist_ok=True)
        path.chmod(entry.mode or 0o700)
    elif entry.kind == "sqlite":
        _backup(folder / str(entry.blob), path)
        path.chmod(entry.mode or 0o600)
    else:
        if path.is_dir() or path.is_symlink():
            remove(path)
        write_atomic(path, (folder / str(entry.blob)).read_bytes(), entry.mode, entry.mtime_ns)


def _is_back(entry: SnapshotEntry) -> bool:
    if entry.kind == "missing":
        return entry.made == "folder" or state_of(entry.path) == "absent"
    if entry.kind == "folder":
        return entry.path.is_dir()
    current = sqlite_state(entry.path) if entry.kind == "sqlite" else state_of(entry.path)
    return current == entry.sha256_before
