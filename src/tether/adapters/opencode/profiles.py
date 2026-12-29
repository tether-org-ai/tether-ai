"""Find OpenCode's data folder and who is signed in (docs/formats/opencode.md).

A profile is one data folder: `~/.local/share/opencode`, or the one `XDG_DATA_HOME` names. The CLI and the desktop app
share it. OpenCode keeps several logins per provider and marks the one in use; a login has a label and no address, so
the profile is named by the labels in use, unless an OpenCode account gives its e-mail.
"""

import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from tether.adapters.opencode import database
from tether.adapters.sdk.text import short_path
from tether.domain.identity import AccountInfo, Profile

AGENT = "opencode"


def data_folders(home: Path, env: Mapping[str, str], extra: Iterable[Path] = ()) -> list[Path]:
    """The folder of this user's OpenCode and those of the settings, once each, where they exist."""
    base = Path(env["XDG_DATA_HOME"]).expanduser() if env.get("XDG_DATA_HOME") else home / ".local" / "share"
    found: dict[Path, Path] = {}
    for folder in (base / "opencode", *(p.expanduser() for p in extra)):
        if folder.is_dir():
            found.setdefault(folder.resolve(), folder)
    return list(found.values())


@dataclass(frozen=True)
class Folders:
    """The folders that belong with a data folder."""

    home: Path
    config: Path
    state: Path


def folders_of(root: Path, home: Path, env: Mapping[str, str]) -> Folders:
    """Where the OpenCode with this data folder keeps its settings and its state. For a data folder in another home
    (`<home>/.local/share/opencode`) they are in that home."""
    other = root.parents[2] if root.parts[-3:] == (".local", "share", "opencode") else home
    if other != home:
        return Folders(other, other / ".config" / "opencode", other / ".local" / "state" / "opencode")

    def base(name: str, usual: Path) -> Path:
        return (Path(env[name]).expanduser() if env.get(name) else usual) / "opencode"

    return Folders(home, base("XDG_CONFIG_HOME", home / ".config"), base("XDG_STATE_HOME", home / ".local" / "state"))


def _account_address(db: sqlite3.Connection) -> str | None:
    row = db.execute("SELECT a.email FROM account a JOIN account_state s ON s.active_account_id = a.id").fetchone()
    return str(row["email"]) if row else None


def _labels(db: sqlite3.Connection) -> list[str]:
    """The labels of the logins in use. "default" is what OpenCode calls one nobody named: its provider says more."""
    rows = db.execute("SELECT integration_id, label FROM credential WHERE active = 1 ORDER BY time_created, id")
    names = [r["integration_id"] if r["label"].strip().lower() in ("", "default") else r["label"] for r in rows]
    return list(dict.fromkeys(name for name in names if name))


def account_of(root: Path) -> AccountInfo | None:
    path = root / database.NAME
    if not path.is_file():
        return None

    def look(db: sqlite3.Connection) -> tuple[str | None, list[str]]:
        return _account_address(db), _labels(db)

    try:
        email, labels = database.read(path, look)
    except sqlite3.Error:  # another version's tables: the sessions may still read
        return None
    return AccountInfo(email=email, display_name=", ".join(labels) or email) if email or labels else None


def find_profiles(home: Path, env: Mapping[str, str], extra: Iterable[Path] = ()) -> list[Profile]:
    return [
        Profile(
            id=f"{AGENT}:{short_path(root, home)}", agent=AGENT, kind="config-dir", root=root, account=account_of(root)
        )
        for root in data_folders(home, env, extra)
    ]
