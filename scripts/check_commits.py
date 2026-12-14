#!/usr/bin/env python3
"""Check that commit messages follow Conventional Commits.

Usage:
  check_commits.py <rev-range>       check every commit in a range, e.g. origin/main..HEAD
  check_commits.py --file <path>     check one message file (git commit-msg hook)

Merge commits ("Merge ...") and git's revert commits ("Revert ...") are skipped:
release-please ignores them, and they are written by git, not by people.
"""

import re
import subprocess
import sys
from pathlib import Path

TYPES = ("feat", "fix", "perf", "refactor", "docs", "test", "build", "ci", "chore", "revert")
HEADER = re.compile(
    r"^(?P<type>" + "|".join(TYPES) + r")(\((?P<scope>[a-z0-9][a-z0-9._/-]*)\))?(?P<bang>!)?: (?P<subject>\S.*)$"
)
MAX_HEADER = 100


def problems(message: str) -> list[str]:
    lines = message.strip("\n").splitlines()
    header = lines[0] if lines else ""
    if header.startswith(("Merge ", 'Revert "')):
        return []
    found = []
    if not HEADER.match(header):
        found.append(f"header is not 'type(scope): summary' with type in {', '.join(TYPES)}")
    if len(header) > MAX_HEADER:
        found.append(f"header is {len(header)} characters (max {MAX_HEADER})")
    if len(lines) > 1 and lines[1].strip():
        found.append("second line must be blank")
    return found


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "--file":
        text = Path(argv[2]).read_text(encoding="utf-8")
        text = "\n".join(line for line in text.splitlines() if not line.startswith("#"))
        bad = problems(text)
        for p in bad:
            print(f"commit message: {p}", file=sys.stderr)
        return 1 if bad else 0
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    out = subprocess.run(  # noqa: S603 - fixed git command, the range is a revision argument
        ["git", "log", "--format=%H%x00%B%x01", argv[1]],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    failed = 0
    for record in filter(None, (r.strip() for r in out.split("\x01"))):
        sha, _, message = record.partition("\x00")
        for p in problems(message):
            failed += 1
            print(f"{sha[:10]} {message.strip().splitlines()[0]!r}: {p}", file=sys.stderr)
    print("all commit messages follow Conventional Commits" if not failed else f"{failed} problem(s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
