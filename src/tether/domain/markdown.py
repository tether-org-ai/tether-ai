"""Small pieces of Markdown."""

import re


def fence(text: str, language: str = "") -> str:
    """A code fence longer than any run of backticks inside `text`, so the content cannot close it."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    ticks = "`" * max(3, longest + 1)
    return f"{ticks}{language}\n{text.rstrip(chr(10))}\n{ticks}"
