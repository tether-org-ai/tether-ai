"""A fingerprint of what is at a path, shared by adapters (which put it in a plan) and the engine (which checks it)."""

import hashlib
from collections.abc import Iterator
from pathlib import Path

ABSENT = "absent"
"""The fingerprint of a path with nothing at it."""


def walk(folder: Path) -> Iterator[Path]:
    """Everything under a folder, each folder before what is in it. Links are listed, never followed."""
    for path in sorted(folder.iterdir()):
        yield path
        if path.is_dir() and not path.is_symlink():
            yield from walk(path)


def file_hash(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def state_of(path: Path) -> str:
    """A fingerprint of what is at a path: a file's bytes, a link's target, a folder's whole tree, or nothing."""
    if path.is_symlink():
        return hashlib.sha256(f"link\0{path.readlink()}".encode()).hexdigest()
    if path.is_dir():
        tree = "".join(
            f"{inner.relative_to(path)}\0{'folder' if inner.is_dir() and not inner.is_symlink() else state_of(inner)}\n"
            for inner in walk(path)
        )
        return hashlib.sha256(f"tree\0{tree}".encode()).hexdigest()
    return file_hash(path) if path.is_file() else ABSENT
