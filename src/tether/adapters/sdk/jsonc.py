"""JSON with comments and trailing commas, as OpenCode and VS Code write their settings."""

import json
from pathlib import Path
from typing import Any

from tether.adapters.sdk.guard import check_readable


def _blank(text: str) -> str:
    """Spaces of the same length, with the line breaks where they were."""
    return "".join(c if c in "\r\n" else " " for c in text)


def plain(text: str) -> str:
    """The text as strict JSON, with every comment and trailing comma turned into spaces. Each remaining character is
    where it was, so a position found in the result is the same position in the file."""
    out: list[str] = []
    comma: int | None = None
    """Where in `out` the last comma is, while nothing but space and comments followed it."""
    i = 0
    while i < len(text):
        c = text[i]
        if c == '"':
            end = i + 1
            while end < len(text) and text[end] != '"':
                end += 2 if text[end] == "\\" else 1
            piece, comma = text[i : end + 1], None
        elif text.startswith("//", i):
            end = text.find("\n", i)
            piece = _blank(text[i:] if end < 0 else text[i:end])
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            piece = _blank(text[i:] if end < 0 else text[i : end + 2])
        else:
            piece = c
            if c == ",":
                comma = len(out)
            elif c in "}]" and comma is not None:
                out[comma], comma = " ", None
            elif not c.isspace():
                comma = None
        out.append(piece)
        i += len(piece)
    return "".join(out)


def load(path: Path) -> dict[str, Any]:
    """The object in the file. One that is missing, unreadable or half-written is an empty one."""
    try:
        check_readable(path)
        data = json.loads(plain(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}
