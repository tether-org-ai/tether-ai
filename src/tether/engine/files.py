"""The file operations the engine builds on: fingerprints, atomic writes, removal."""

import hashlib
import os
import shutil
import sqlite3
from collections.abc import Iterator
from pathlib import Path

from tether.domain.operations import FileAction

ABSENT = "absent"
"""The fingerprint of a path with nothing at it."""


def written_path(action: FileAction) -> Path:
    """The path an action really changes: writing to a link changes what it points at, deleting it removes the link."""
    if action.kind in ("create", "replace", "sqlite") and action.path.is_symlink():
        return action.path.resolve()
    return action.path


def walk(folder: Path) -> Iterator[Path]:
    """Everything under a folder, each folder before what is in it. Links are listed, never followed."""
    for path in sorted(folder.iterdir()):
        yield path
        if path.is_dir() and not path.is_symlink():
            yield from walk(path)


def file_hash(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def state_of(path: Path) -> str:
    """A fingerprint of what is at a path: a file's bytes, a link's target, a folder's whole tree, or nothing."""
    if path.is_symlink():
        return hashlib.sha256(f"link\0{path.readlink()}".encode()).hexdigest()
    if path.is_dir():
        tree = "".join(
            f"{inner.relative_to(path)}\0{'folder' if inner.is_dir() and not inner.is_symlink() else state_of(inner)}\n"
            for inner in walk(path)
        )
        return hashlib.sha256(f"tree\0{tree}".encode()).hexdigest()
    return file_hash(path) if path.is_file() else ABSENT


def sqlite_state(path: Path) -> str:
    """A fingerprint of a database's content; its bytes on disk change without it (WAL, page counters)."""
    if not path.is_file():
        return ABSENT
    conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    try:
        digest = hashlib.sha256()
        for line in conn.iterdump():
            digest.update(line.encode("utf-8", "surrogateescape") + b"\n")
        return digest.hexdigest()
    finally:
        conn.close()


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
    """Remove a file, a link or a whole folder; nothing to remove is fine."""
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)
