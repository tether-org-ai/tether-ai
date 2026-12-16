#!/usr/bin/env python3
"""Refuse a publish whose tag, pyproject.toml, uv.lock or branch disagree.

Usage:
  check_release_tag.py vX.Y.Z      run from the repository root, with origin/main fetched

Prints the version (X.Y.Z) and exits 0 when the tag is a release tag (vX.Y.Z, no release candidates in v0.1), the
pyproject.toml version and the tether-hub entry in uv.lock both equal it, and the tag's commit is on main. Otherwise
it prints the reason on stderr and exits 1. publish.yml runs it before building anything.
"""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

PACKAGE = "tether-hub"
TAG = re.compile(r"^v(\d+\.\d+\.\d+)$")


class ReleaseError(Exception):
    """The release is refused; the message says why."""


def check_release(tag: str, pyproject: Path, lock: Path, *, on_main: bool) -> str:
    """The version the tag names, or `ReleaseError` when the tag, the project files or the branch disagree."""
    found = TAG.match(tag)
    if not found:
        raise ReleaseError(f"{tag!r} is not a release tag: expected vX.Y.Z, such as v0.1.0")
    version = found.group(1)
    declared = tomllib.loads(pyproject.read_text())["project"]["version"]
    if declared != version:
        raise ReleaseError(f"{pyproject.name} says {declared}, the tag says {version}")
    locked = [p.get("version") for p in tomllib.loads(lock.read_text()).get("package", []) if p.get("name") == PACKAGE]
    if not locked:
        raise ReleaseError(f"{lock.name} has no {PACKAGE} entry")
    if locked[0] != version:
        raise ReleaseError(f"{lock.name} says {PACKAGE} {locked[0]}, the tag says {version}: run uv lock")
    if not on_main:
        raise ReleaseError(f"{tag} is not on main: a release is cut from main only")
    return version


def is_on_main(tag: str) -> bool:
    """Whether the tag's commit is an ancestor of (or equal to) origin/main. Not a release tag: False (and nothing
    that looks like an option ever reaches git)."""
    if not TAG.match(tag):
        return False
    done = subprocess.run(  # noqa: S603 - fixed git arguments, the tag passed as one argument
        ["git", "merge-base", "--is-ancestor", tag, "origin/main"],  # noqa: S607 - git from PATH, as in CI
        check=False,
        capture_output=True,
    )
    return done.returncode == 0


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    tag = argv[0]
    try:
        version = check_release(tag, Path("pyproject.toml"), Path("uv.lock"), on_main=is_on_main(tag))
    except ReleaseError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print(version)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
