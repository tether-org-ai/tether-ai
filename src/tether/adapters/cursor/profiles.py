"""Find the desktop app's folders and who is signed in (docs/formats/cursor.md).

A profile is one user data folder: the usual one, or one the app was started with by `--user-data-dir`, which the
settings name. One folder holds one login.
"""

import sqlite3
from collections.abc import Iterable, Mapping
from pathlib import Path

from tether.adapters.cursor import database
from tether.adapters.sdk.text import short_path
from tether.domain.identity import AccountInfo, Profile

AGENT = "cursor"


def usual_folders(home: Path, env: Mapping[str, str]) -> list[Path]:
    """Where the app keeps its data on Linux and on macOS."""
    config = Path(env["XDG_CONFIG_HOME"]).expanduser() if env.get("XDG_CONFIG_HOME") else home / ".config"
    return [config / "Cursor", home / "Library" / "Application Support" / "Cursor"]


def account_of(root: Path) -> AccountInfo | None:
    try:
        found = database.account_values(database.file_of(root))
    except sqlite3.Error:
        return None
    email = found.get("cursorAuth/cachedEmail")
    if not email:
        return None
    plan = found.get("cursorAuth/stripeMembershipType")
    return AccountInfo(email=email, display_name=email, org_name=plan)


def find_profiles(home: Path, env: Mapping[str, str], extra: Iterable[Path] = ()) -> list[Profile]:
    found: dict[Path, Path] = {}
    for folder in (*usual_folders(home, env), *(p.expanduser() for p in extra)):
        if database.file_of(folder).is_file():
            found.setdefault(folder.resolve(), folder)
    return [
        Profile(
            id=f"{AGENT}:{short_path(root, home)}", agent=AGENT, kind="config-dir", root=root, account=account_of(root)
        )
        for root in found.values()
    ]
