"""Streaming JSONL reader (Claude transcripts, Codex rollouts, Antigravity transcripts)."""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tether.adapters.sdk.guard import check_readable


@dataclass(frozen=True)
class JsonlRecord:
    offset: int  # byte offset of the line, for jumping back to it
    line_no: int
    data: dict[str, Any] | None  # None when the line is not a JSON object (a half-written last line, a stray line)
    raw: bytes


def read_jsonl(path: Path, start: int = 0) -> Iterator[JsonlRecord]:
    """Yield every line with its offset, without loading the file. Agents append to these files while they run,
    so a last line without a newline, or one that isn't complete JSON, comes back with data=None instead of raising.
    """
    check_readable(path)
    with path.open("rb") as handle:
        handle.seek(start)
        offset = start
        for line_no, raw in enumerate(handle, start=1):
            stripped = raw.strip()
            if stripped:
                try:
                    parsed = json.loads(stripped)
                except ValueError:
                    parsed = None
                yield JsonlRecord(offset, line_no, parsed if isinstance(parsed, dict) else None, raw)
            offset += len(raw)


def head_and_tail(
    path: Path, head: int = 40, tail_bytes: int = 64 * 1024
) -> tuple[list[JsonlRecord], list[JsonlRecord]]:
    """The first `head` records and the records in the last `tail_bytes`, without reading the middle.

    Listing sessions must not parse whole transcripts (SDD 5.1): titles and surfaces sit near the start, the
    newest title and the leaf near the end.
    """
    check_readable(path)
    first: list[JsonlRecord] = []
    for record in read_jsonl(path):
        first.append(record)
        if len(first) >= head:
            break
    size = path.stat().st_size
    if size <= tail_bytes:
        return first, []
    with path.open("rb") as handle:
        handle.seek(size - tail_bytes)
        handle.readline()  # skip the partial line we landed in
        start = handle.tell()
    return first, list(read_jsonl(path, start))
