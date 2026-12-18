"""Helpers for the live-agent check (FR-SAFE-03, ADR-16): is a process running, and does a pid file name one."""

import json
import os
import subprocess
import sys
from pathlib import Path


def pid_alive(pid: int) -> bool:
    if sys.platform == "win32":  # signal 0 is Ctrl+C there; Windows is not supported before R4
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # the process exists and belongs to someone else
    except OSError:
        return False
    return True


def read_pid(path: Path) -> int | None:
    """The pid in a pid or lock file: a bare number, or JSON with a "pid" field. None when it says none."""
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    try:
        value = json.loads(text)
    except ValueError:
        return None
    pid = value.get("pid") if isinstance(value, dict) else value
    return pid if isinstance(pid, int) and not isinstance(pid, bool) and pid > 0 else None


def processes_named(name: str) -> list[int] | None:
    """The pids of running processes whose executable is `name`, or None when the process list cannot be read."""
    try:
        listing = subprocess.run(  # noqa: S603 - a fixed command, looked up on PATH
            ["ps", "-eo", "pid=,comm="],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    found: list[int] = []
    for line in listing.splitlines():
        pid, _, command = line.strip().partition(" ")
        if pid.isdigit() and Path(command.strip()).name == name:
            found.append(int(pid))
    return found
