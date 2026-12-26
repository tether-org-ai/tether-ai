"""One data folder, one system kernel at a time (SDD 14.1).

SQLite keeps two programs from writing over each other with locks and shared memory, and both belong to the kernel.
Docker Desktop on macOS and Windows runs containers in a virtual machine with a kernel of its own, so a copy started
with `uvx` and one in Docker that share `~/.tether` do not see each other's locks, and damage the databases.

Each server therefore keeps a small file in `run/`, named after its kernel and written again every few seconds. A copy
on another kernel that sees the file change does not start. Clocks are not compared: a virtual machine's can be off.
Two copies on the same kernel (a command next to the server, a container on Linux) are fine: there the locks work.
"""

import contextlib
import hashlib
import json
import os
import platform
import sys
import time
import uuid
from pathlib import Path

from tether.infra.datadir import write_private

BEAT_S = 2.0
WATCH_S = 7.0
"""How long a file left by another kernel is watched before it counts as left over from a crash: a few beats, because a
shared folder can show a change late."""
LOOK_S = 0.25
PATTERN = "server-*.json"
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")


class DataFolderInUse(Exception):
    """Another copy, on another kernel, is running on this data folder; the message says what to do."""


def kernel_id() -> str:
    """The same for every program on this kernel, containers included, and different in a virtual machine."""
    try:
        return BOOT_ID.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        return f"{sys.platform}-{uuid.getnode():x}"


def _where() -> str:
    if os.environ.get("TETHER_CONTAINER") == "1":
        return "in Docker"
    return {"darwin": "on macOS", "linux": "on Linux"}.get(sys.platform, f"on {platform.system()}")


def _file(run: Path, kernel: str) -> Path:
    return run / f"server-{hashlib.sha256(kernel.encode()).hexdigest()[:12]}.json"


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


class Presence:
    """This server's file: `beat` it every `BEAT_S`, and `leave` when the server stops."""

    def __init__(self, run: Path, *, kernel: str | None = None, where: str | None = None) -> None:
        self._path = _file(run, kernel or kernel_id())
        self._where = where or _where()
        self._id = uuid.uuid4().hex
        self._beats = 0

    def beat(self) -> None:
        self._beats += 1
        body = {"id": self._id, "beat": self._beats, "where": self._where}
        # Replaced, not rewritten: a reader on the other side of a shared folder never sees half a file.
        fresh = self._path.with_suffix(f".{self._id}.tmp")
        write_private(fresh, json.dumps(body).encode())
        fresh.replace(self._path)

    def leave(self) -> None:
        self._path.unlink(missing_ok=True)


def check(run: Path, *, kernel: str | None = None) -> None:
    """Raise `DataFolderInUse` when a server on another kernel runs on this data folder. Costs nothing when none has
    been here; a file one left when it crashed is watched for `WATCH_S`, then deleted."""
    mine = _file(run, kernel or kernel_id())
    seen = {path: _read(path) for path in run.glob(PATTERN) if path != mine}
    deadline = time.monotonic() + WATCH_S
    while seen and time.monotonic() < deadline:
        time.sleep(LOOK_S)
        for path, before in list(seen.items()):
            now = _read(path)
            if now is None:
                del seen[path]  # it has just stopped
            elif now != before:
                raise DataFolderInUse(_refusal(now, run.parent))
    for path in seen:
        path.unlink(missing_ok=True)


def _refusal(body: bytes, folder: Path) -> str:
    where = ""
    with contextlib.suppress(ValueError, AttributeError):
        where = f" ({json.loads(body).get('where')})"
    return (
        f"Another copy of Tether.ai{where} is running on the data folder {folder}. One of the two is in a virtual "
        "machine, as with Docker on a Mac, where they cannot see each other's locks and would damage the databases. "
        "Stop the other copy, or give this one a data folder of its own with TETHER_HOME."
    )
