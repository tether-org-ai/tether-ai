"""The file operations the engine builds on: atomic writes, removal, database state. Fingerprints live in
infra.fingerprint so that adapters can fingerprint a file when they plan a write; they are re-exported here."""

import hashlib
import os
import shutil
import sqlite3
from pathlib import Path

from tether.domain.operations import FileAction
from tether.infra.fingerprint import ABSENT, file_hash, state_of, walk
from tether.infra.sqlite_read import read_database


def written_path(action: FileAction) -> Path:
    """The path an action really changes: writing to a link changes what it points at, deleting it removes the link."""
    if action.kind in ("create", "replace", "sqlite") and action.path.is_symlink():
        return action.path.resolve()
    return action.path


def sqlite_state(path: Path) -> str:
    """A fingerprint of a database's content; its bytes on disk change without it (WAL, page counters)."""
    if not path.is_file():
        return ABSENT

    def digest_of(conn: sqlite3.Connection) -> str:
        digest = hashlib.sha256()
        for line in conn.iterdump():
            digest.update(line.encode("utf-8", "surrogateescape") + b"\n")
        return digest.hexdigest()

    return read_database(path, digest_of)


def sync_folder(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_atomic(path: Path, data: bytes, mode: int | None = None, mtime_ns: int | None = None) -> None:
    """Replace a file in one step (FR-SAFE-04). An existing file keeps its mode; a new one is private."""
    if mode is None:
        mode = path.stat().st_mode & 0o7777 if path.is_file() else 0o600
    temporary = path.with_name(f".{path.name}.tether-tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fchmod(handle.fileno(), mode)
            os.fsync(handle.fileno())
        if mtime_ns is not None:
            os.utime(temporary, ns=(mtime_ns, mtime_ns))
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    sync_folder(path.parent)


def remove(path: Path) -> None:
    """Remove a file, a link or a whole folder; nothing to remove is fine, even where nothing can be removed (on a
    read-only mount an unlink fails even for a file that is not there)."""
    if not os.path.lexists(path):
        return
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


__all__ = [
    "ABSENT",
    "file_hash",
    "remove",
    "sqlite_state",
    "state_of",
    "sync_folder",
    "walk",
    "write_atomic",
    "written_path",
]
