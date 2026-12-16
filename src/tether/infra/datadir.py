"""Tether.ai's own data folder (SDD 14.1). Private: folders 0700, files 0600."""

import os
import stat
from dataclasses import dataclass
from pathlib import Path

FOLDER_MODE = 0o700
FILE_MODE = 0o600
SUBFOLDERS = ("snapshots", "plans", "inbox", "run", "logs")


@dataclass(frozen=True)
class DataDir:
    root: Path

    @property
    def config_file(self) -> Path:
        return self.root / "config.toml"

    @property
    def index_db(self) -> Path:
        return self.root / "index.db"

    @property
    def history_db(self) -> Path:
        return self.root / "history.db"

    @property
    def snapshots(self) -> Path:
        return self.root / "snapshots"

    @property
    def plans(self) -> Path:
        return self.root / "plans"

    @property
    def inbox(self) -> Path:
        return self.root / "inbox"

    @property
    def run(self) -> Path:
        return self.root / "run"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    def ensure(self) -> "DataDir":
        """Create the folder tree if needed and make it private. Safe to call at every start.

        A data folder that belongs to another user (a mount point, the /data folder of the Docker image when the
        container runs as the host user's id) cannot be tightened; it is used as it is, and everything inside it is
        still made private. `tether doctor` reports its mode.
        """
        for folder in (self.root, *(self.root / name for name in SUBFOLDERS)):
            folder.mkdir(mode=FOLDER_MODE, parents=True, exist_ok=True)
            if folder.is_symlink():
                continue
            try:
                folder.chmod(FOLDER_MODE)
            except PermissionError:
                if folder != self.root:
                    raise
        return self

    def problems(self) -> list[str]:
        """Permission problems worth showing in `tether doctor` (POSIX only)."""
        if os.name != "posix" or not self.root.exists():
            return []
        found: list[str] = []
        for path in (self.root, *(self.root / name for name in SUBFOLDERS)):
            if path.is_dir() and stat.S_IMODE(path.stat().st_mode) & 0o077:
                found.append(f"{path} can be read by other users (expected {FOLDER_MODE:o})")
        for path in (self.config_file, self.index_db, self.history_db):
            if path.is_file() and stat.S_IMODE(path.stat().st_mode) & 0o077:
                found.append(f"{path} can be read by other users (expected {FILE_MODE:o})")
        return found


def write_private(path: Path, data: bytes) -> None:
    """Write a file that only the owner can read, without a moment where it is readable by others."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, FILE_MODE)
    try:
        os.fchmod(fd, FILE_MODE)
        os.write(fd, data)
    finally:
        os.close(fd)
