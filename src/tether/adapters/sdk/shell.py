"""Command lines a person can copy into a shell."""

import shlex
from collections.abc import Mapping, Sequence
from pathlib import Path


def command_line(folder: str, words: Sequence[str | None], env: Mapping[str, Path | str] | None = None) -> str:
    """`words` (the ones that are not None) as a command run in `folder`, every part quoted for a POSIX shell."""
    settings = [f"{name}={shlex.quote(str(value))}" for name, value in (env or {}).items()]
    command = " ".join([*settings, shlex.join(word for word in words if word is not None)])
    return f"cd {shlex.quote(folder)} && {command}"
