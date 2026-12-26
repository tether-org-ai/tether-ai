"""A file that did not change is not parsed again, and one that grew is read from where the last scan ended."""

import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

import pytest

from tether.adapters.sdk.file_scans import FileScans
from tether.adapters.sdk.jsonl import JsonlRecord

if sys.version_info >= (3, 14):
    from compression import zstd
else:
    from backports import zstd


class Seen:
    """Scans that list each record's `n`, and every record the scans were given."""

    def __init__(self) -> None:
        self.parsed: list[Any] = []
        self.scans: FileScans[list[Any]] = FileScans(list, self.add)

    def add(self, found: list[Any], record: JsonlRecord) -> None:
        value = None if record.data is None else record.data["n"]
        self.parsed.append(value)
        found.append(value)

    def scan(self, path: Path) -> list[Any]:
        self.parsed.clear()
        return self.scans.scan(path)


def lines(*numbers: int) -> str:
    return "".join(json.dumps({"n": n}) + "\n" for n in numbers)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    path = tmp_path / "x.jsonl"
    path.write_text(lines(1, 2))
    return path


def test_an_unchanged_file_is_not_parsed_again(path: Path) -> None:
    seen = Seen()
    assert seen.scan(path) == [1, 2]
    assert seen.scan(path) == [1, 2]
    assert seen.parsed == []


def test_only_the_new_lines_of_a_file_that_grew_are_parsed(path: Path) -> None:
    seen = Seen()
    first = seen.scan(path)
    with path.open("a") as handle:
        handle.write(lines(3))
    assert seen.scan(path) == [1, 2, 3]
    assert seen.parsed == [3]
    assert first == [1, 2], "a scan that was handed out does not change"


def test_a_half_written_last_line_is_read_again_when_it_is_whole(path: Path) -> None:
    seen = Seen()
    whole = lines(3)
    with path.open("a") as handle:
        handle.write(whole[:4])
    assert seen.scan(path) == [1, 2, None]
    with path.open("a") as handle:
        handle.write(whole[4:])
    assert seen.scan(path) == [1, 2, 3]
    assert seen.parsed == [3]


def test_a_whole_last_line_without_a_newline_counts_once(path: Path) -> None:
    seen = Seen()
    path.write_text(lines(1, 2).rstrip("\n"))
    assert seen.scan(path) == [1, 2]
    with path.open("a") as handle:
        handle.write("\n" + lines(3))
    assert seen.scan(path) == [1, 2, 3]


@pytest.mark.parametrize("text", [lines(7), lines(7, 8, 9, 10)], ids=["shorter", "longer"])
def test_a_file_written_anew_is_read_from_the_start(path: Path, text: str) -> None:
    seen = Seen()
    seen.scan(path)
    path.write_text(text)  # the same file, with other content
    os.utime(path, ns=(1, 1))
    assert seen.scan(path) == [json.loads(line)["n"] for line in text.splitlines()]


def test_a_file_replaced_by_another_is_read_from_the_start(path: Path) -> None:
    seen = Seen()
    seen.scan(path)
    other = path.with_name("other")
    other.write_text(lines(5, 2, 3))  # its last lines may match: it is still another file
    other.replace(path)
    assert seen.scan(path) == [5, 2, 3]


def test_two_threads_that_want_the_same_file_parse_it_once(path: Path) -> None:
    entered, go = threading.Event(), threading.Event()
    parsed: list[int] = []

    def add(found: list[int], record: JsonlRecord) -> None:
        entered.set()
        go.wait(5)
        parsed.append(1)
        found.append(1)

    scans: FileScans[list[int]] = FileScans(list, add)
    threads = [threading.Thread(target=scans.scan, args=(path,)) for _ in range(2)]
    threads[0].start()
    assert entered.wait(5)
    threads[1].start()
    go.set()
    for thread in threads:
        thread.join(5)
    assert len(parsed) == 2


def test_a_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        Seen().scan(tmp_path / "gone")


def test_a_compressed_file_is_read_whole_and_never_taken_for_one_that_grew(tmp_path: Path) -> None:
    seen, path = Seen(), tmp_path / "x.jsonl.zst"
    path.write_bytes(zstd.compress(lines(*range(500)).encode()))
    assert seen.scan(path) == list(range(500))
    assert seen.scan(path) == list(range(500))
    assert seen.parsed == [], "nothing changed, so it is not unpacked again"

    inode = path.stat().st_ino
    path.write_bytes(zstd.compress(lines(*range(7000, 9000)).encode()))  # longer, in the same place on disk
    assert path.stat().st_ino == inode
    assert seen.scan(path) == list(range(7000, 9000))
