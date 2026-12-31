"""The projects Antigravity lists its conversations under (docs/formats/antigravity.md, "Project linkage"): one JSON
file each, shared by the desktop app and `agy`."""

import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from typing import Any
from urllib.parse import unquote, urlsplit

from tether.adapters.sdk.guard import check_readable
from tether.domain.operations import FileAction
from tether.infra.settings import HomeMap

CLI_PROJECT = "default-cli-project"
"""Where `agy` puts every conversation it starts, whatever the folder. The app calls it "CLI Project"."""


@dataclass(frozen=True)
class Place:
    """The project of a new conversation, and what it takes to have it."""

    project: str
    actions: list[FileAction] = field(default_factory=list)


def folder(gemini: Path) -> Path:
    return gemini / "config" / "projects"


def folder_of(uri: object) -> Path | None:
    """The folder a `file://` address names, as both programs write workspaces."""
    if not isinstance(uri, str):
        return None
    parts = urlsplit(uri)
    return Path(unquote(parts.path)) if parts.scheme == "file" and parts.path else None


def folders_in(record: Path) -> list[Path]:
    """The folders of one project: a git repository, or a folder without one."""
    try:
        said = json.loads(check_readable(record).read_text(encoding="utf-8"))
        listed = said["projectResources"]["resources"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    found: list[Path] = []
    for resource in listed if isinstance(listed, list) else []:
        if isinstance(resource, dict):
            git = resource.get("gitFolder")
            path = folder_of(git.get("folderUri") if isinstance(git, dict) else resource.get("folderUri"))
            found += [path] if path is not None else []
    return found


def first_folder(gemini: Path, project: str | None) -> Path | None:
    """The first folder of the project a conversation belongs to."""
    if not project or Path(project).name != project:
        return None
    return next(iter(folders_in(folder(gemini) / f"{project}.json")), None)


def every_folder(gemini: Path) -> list[Path]:
    return list(dict.fromkeys(f for record in sorted(folder(gemini).glob("*.json")) for f in folders_in(record)))


def known(gemini: Path, cwd: str) -> str | None:
    """The project that has this folder."""
    for record in sorted(folder(gemini).glob("*.json")):
        if folders_in(record)[:1] == [Path(cwd)]:
            return record.stem
    return None


def place(gemini: Path, cwd: str, env: Mapping[str, str]) -> Place:
    """The project of the folder, made like the app makes one when it opens a folder for the first time."""
    if (found := known(gemini, cwd)) is not None:
        return Place(found)
    project = str(uuid.uuid4())
    content = {
        "id": project,
        "name": PurePath(cwd).name or cwd,
        "projectResources": {"resources": [_resource(cwd, env)]},
        "permissionGrants": {"v2Migrated": True},
        "settings": {},
        "isWorkspaceOnly": False,
    }
    into = folder(gemini)
    made = [] if into.is_dir() else [FileAction(kind="mkdir", path=into)]
    said = json.dumps(content, ensure_ascii=False, indent=2).encode()
    return Place(project, [*made, FileAction(kind="create", path=into / f"{project}.json", content=said)])


def _resource(cwd: str, env: Mapping[str, str]) -> dict[str, Any]:
    uri = Path(cwd).as_uri()
    mapped = env.get("TETHER_HOME_MAP")  # in a container the folder is under the mounted home
    git = (HomeMap.parse(mapped).to_container(Path(cwd)) if mapped else Path(cwd)) / ".git"
    try:
        if not git.exists():
            return {"folderUri": uri}
        head = (git / "refs" / "remotes" / "origin" / "HEAD").read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        head = ""
    branch = head.removeprefix("ref: refs/remotes/origin/")
    return {"gitFolder": {"folderUri": uri, **({"defaultBranch": branch} if branch and branch != head else {})}}
