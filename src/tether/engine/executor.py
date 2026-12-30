"""The executor (SDD 8.3): carries out one action at a time, and the lock that keeps two writers apart.

Files are written to a temporary file next to the target, flushed, and renamed over it, so a crash leaves either the
old file or the new one. Rolling back after a failure is the snapshot's job (engine/snapshot.py), not this module's.
"""

import fcntl
import os
import shutil
import sqlite3
import time
from pathlib import Path
from types import TracebackType
from typing import Self

from tether.domain.operations import FileAction
from tether.engine.files import remove, sync_folder, write_atomic, written_path
from tether.engine.guards import PlanRefused

SQLITE_BUSY_SECONDS = 2.0
"""How long a database may be busy before it counts as in use (SDD 8.3)."""


class WriteLockBusy(RuntimeError):
    """Another write is running (the server's, or the CLI's)."""


class WriteLock:
    """One lock for every writer on this data folder, held across processes (~/.tether/run/write.lock)."""

    def __init__(self, path: Path, wait_seconds: float = 30.0) -> None:
        self.path = path
        self.wait_seconds = wait_seconds
        self._fd: int | None = None

    def __enter__(self) -> Self:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT, 0o600)
        os.fchmod(fd, 0o600)
        deadline = time.monotonic() + self.wait_seconds
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    os.close(fd)
                    raise WriteLockBusy("another change is being written; try again in a moment") from None
                time.sleep(0.05)
        self._fd = fd
        return self

    def __exit__(self, *_exc: type[BaseException] | BaseException | TracebackType | None) -> None:
        if self._fd is not None:
            fcntl.flock(self._fd, fcntl.LOCK_UN)
            os.close(self._fd)
            self._fd = None


def execute(action: FileAction, *, busy_seconds: float = SQLITE_BUSY_SECONDS) -> None:
    """Carry out one action. The guards have already passed; the snapshot has already been taken."""
    path = written_path(action)
    match action.kind:
        case "create" | "replace":
            path.parent.mkdir(parents=True, exist_ok=True)
            write_atomic(path, _content(action))
        case "delete":
            remove(path)
            sync_folder(path.parent)
        case "mkdir":
            path.mkdir(parents=True, exist_ok=True)
        case "symlink":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to(_target(action))
        case "copytree":
            _copytree(_target(action), path)
        case "sqlite":
            _run_sql(path, action.sql or [], busy_seconds)
        case "move":
            _move(path, _target(action))
        case "rmdir":
            path.rmdir()  # only ever an empty folder
            sync_folder(path.parent)


def _content(action: FileAction) -> bytes:
    if action.content is None:
        raise ValueError(f"{action.path} has no content to write")
    return action.content


def _target(action: FileAction) -> Path:
    if action.target is None:
        raise ValueError(f"{action.path} has no target")
    return action.target


def _move(source: Path, destination: Path) -> None:
    """A rename on one file system (ADR-21). A rename would replace a file that is there, so that is checked first."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(destination):
        raise FileExistsError(f"{destination} is already there")
    source.rename(destination)
    sync_folder(destination.parent)
    sync_folder(source.parent)


def _copytree(source: Path, destination: Path) -> None:
    """Copy into a temporary sibling folder, then rename it into place."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.tether-tmp")
    shutil.rmtree(temporary, ignore_errors=True)
    try:
        shutil.copytree(source, temporary, symlinks=True)
        temporary.replace(destination)
    finally:
        shutil.rmtree(temporary, ignore_errors=True)
    sync_folder(destination.parent)


def _run_sql(path: Path, statements: list[tuple[str, tuple[object, ...]]], busy_seconds: float) -> None:
    """All statements in one transaction. A database someone else is writing to counts as a running agent."""
    conn = sqlite3.connect(path, timeout=busy_seconds, isolation_level=None)
    try:
        try:
            conn.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as error:
            if (error.sqlite_errorcode or 0) & 0xFF == sqlite3.SQLITE_BUSY:
                raise PlanRefused("LIVE_TARGET", f"{path.name} is in use by the agent", [path]) from error
            raise
        try:
            for text, parameters in statements:
                conn.execute(text, parameters)
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")
    finally:
        conn.close()
