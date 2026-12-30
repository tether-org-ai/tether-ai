"""Find the Cursor CLI's folder (docs/formats/cursor.md): `~/.grok`, or the one `GROK_HOME` names. One folder holds one
login, so each is a profile."""

from collections.abc import Iterable, Mapping
from pathlib import Path

from tether.adapters.sdk.text import short_path
from tether.domain.identity import Profile

AGENT = "cursor-cli"


def usual_folder(home: Path, env: Mapping[str, str]) -> Path:
    return Path(env["GROK_HOME"]).expanduser() if env.get("GROK_HOME") else home / ".grok"


def find_profiles(home: Path, env: Mapping[str, str], extra: Iterable[Path] = ()) -> list[Profile]:
    found: dict[Path, Path] = {}
    for folder in (usual_folder(home, env), *(p.expanduser() for p in extra)):
        if (folder / "agent-host").is_dir():
            found.setdefault(folder.resolve(), folder)
    return [
        Profile(id=f"{AGENT}:{short_path(root, home)}", agent=AGENT, kind="config-dir", root=root)
        for root in found.values()
    ]
