"""Small helpers every adapter needs for listings: timestamps, titles, home-relative paths, recent writes."""

import re
import time
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

TITLE_LENGTH = 80
RECENT_SECONDS = 10.0
"""A session file written this recently counts as a live session even without a process record (SDD 5.4)."""


def parse_time(value: object) -> datetime | None:
    """An ISO 8601 timestamp as an aware datetime (UTC when it names no zone), or None."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def clean_title(text: str) -> str:
    one_line = re.sub(r"\s+", " ", text).strip()
    return one_line if len(one_line) <= TITLE_LENGTH else one_line[: TITLE_LENGTH - 1].rstrip() + "…"


def short_path(path: Path, home: Path) -> str:
    """~/.claude-work for paths under the home folder, the full path for others."""
    try:
        return "~/" + path.relative_to(home).as_posix()
    except ValueError:
        return str(path)


def file_uri_path(value: object) -> str | None:
    """The path of a `file://` address, or None for anything else, such as a folder on another machine."""
    if not isinstance(value, str):
        return None
    address = urlparse(value)
    return unquote(address.path) if address.scheme == "file" and address.path else None


def any_written_recently(paths: Iterable[Path], now: float | None = None, window: float = RECENT_SECONDS) -> bool:
    """Any of these files changed within the last few seconds: something is probably writing to it."""
    moment = time.time() if now is None else now
    return any(moment - path.stat().st_mtime < window for path in paths)
