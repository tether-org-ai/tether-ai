"""Remember what each JSONL file said, so that listing sessions reads only what is new (SDD 7.2).

Agents append to these files while they run. A list of every session needs something from each file, and parsing all of
them again each time one line is written costs seconds on a computer with long sessions.
"""

import copy
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Generic, TypeVar

from tether.adapters.sdk.jsonl import JsonlRecord, is_compressed, read_jsonl

T = TypeVar("T")

CHECK_BYTES = 4096
"""How much before the end of the last scan must still be the same for the file to count as the same one, longer."""


@dataclass(frozen=True)
class _Known(Generic[T]):
    stamp: tuple[int, int, int]
    """The file's inode, size and modification time when it was read."""
    result: T
    """What the whole file said, with a last line that has no newline yet."""
    whole: T
    """What its finished lines said: where the next scan goes on from."""
    end: int
    """Where the last finished line ends."""
    before_end: bytes


class FileScans(Generic[T]):
    """Fold the records of a file into a `T`: `new` makes an empty one, `add` puts one record into it.

    `scan` gives the same as folding the whole file. A file with the same inode, size and time is not opened; one that
    only grew is read from where the last scan ended; anything else is read from the start, and so is a compressed file,
    which agents replace and never append to. What `scan` returns is shared: do not change it.
    """

    def __init__(self, new: Callable[[], T], add: Callable[[T, JsonlRecord], None]) -> None:
        self._new, self._add = new, add
        self._known: dict[Path, _Known[T]] = {}
        self._locks: dict[Path, threading.Lock] = {}

    def scan(self, path: Path) -> T:
        with self._locks.setdefault(path, threading.Lock()):  # the first scan and the watcher want the same files
            try:
                stat = path.stat()  # before reading: what is written meanwhile makes the next stamp differ
            except OSError:
                self._known.pop(path, None)
                raise
            stamp = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
            known = self._known.get(path)
            if known is not None and known.stamp == stamp:
                return known.result
            if known is not None and self._grew(path, known, stat):
                whole, end = copy.deepcopy(known.whole), known.end
            else:
                whole, end = self._new(), 0
            result = whole
            for record in read_jsonl(path, end):
                if record.raw.endswith(b"\n"):
                    self._add(whole, record)
                    end = record.offset + len(record.raw)
                else:  # the last line, still being written or left without a newline: it is read again next time
                    result = copy.deepcopy(whole)
                    self._add(result, record)
            self._known[path] = _Known(stamp, result, whole, end, _before(path, end))
            return result

    @staticmethod
    def _grew(path: Path, known: _Known[T], stat: os.stat_result) -> bool:
        if is_compressed(path):  # `end` counts what it holds, not its own bytes
            return False
        same_file = stat.st_ino == known.stamp[0] and stat.st_size >= known.stamp[1]
        return same_file and _before(path, known.end) == known.before_end


def _before(path: Path, end: int) -> bytes:
    """The bytes of the file just before `end`."""
    with path.open("rb") as handle:
        handle.seek(max(0, end - CHECK_BYTES))
        return handle.read(min(end, CHECK_BYTES))
