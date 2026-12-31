"""Find the Cursor CLI's folder (docs/formats/cursor.md): `~/.grok`, or the one `GROK_HOME` names. One folder holds one
login, so each is a profile."""

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from tether.adapters.sdk.text import short_path
from tether.domain.identity import AccountInfo, Profile

AGENT = "cursor-cli"


def host_of(root: Path) -> Path:
    """The folder of the CLI's background service, with the sessions. The desktop app's has another name."""
    return root / "agent-host"


def usual_folder(home: Path, env: Mapping[str, str]) -> Path:
    return Path(env["GROK_HOME"]).expanduser() if env.get("GROK_HOME") else home / ".grok"


def account_from_login(root: Path) -> AccountInfo | None:
    """Who the folder is signed in as, from `auth.json`. This is the one place the file is opened, and only the user's
    id and address are kept: the tokens beside them are read past. A sign-in through Cursor records no address."""
    try:
        data = json.loads((root / "auth.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for login in data.values() if isinstance(data, dict) else []:
        if not isinstance(login, dict):
            continue
        user, email = login.get("user_id"), login.get("email")
        if isinstance(user, str) and user:
            address = email if isinstance(email, str) and email else None
            return AccountInfo(account_uuid=user, email=address, display_name=address)
    return None


def find_profiles(home: Path, env: Mapping[str, str], extra: Iterable[Path] = ()) -> list[Profile]:
    found: dict[Path, Path] = {}
    for folder in (usual_folder(home, env), *(p.expanduser() for p in extra)):
        if host_of(folder).is_dir():
            found.setdefault(folder.resolve(), folder)
    return [
        Profile(
            id=f"{AGENT}:{short_path(root, home)}",
            agent=AGENT,
            kind="config-dir",
            root=root,
            account=account_from_login(root),
        )
        for root in found.values()
    ]
