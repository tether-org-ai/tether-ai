"""The folder a person typed for a session to belong to (FR-SES-13, FR-SHR-05). Only whether it is on this computer is
looked at, never what is in it."""

import os
from pathlib import Path

from tether.infra.settings import Settings


class FolderRefused(Exception):
    """A session cannot belong to this folder; the message says why."""


def seen_at(settings: Settings, folder: Path) -> Path | None:
    """Where this process finds a folder the agents call `folder`. In a container only the home folder is mounted, so
    one outside it cannot be seen: None."""
    if settings.home_map is None:
        return folder
    return settings.home_map.to_container(folder) if folder.is_relative_to(settings.home_map.host) else None


def typed_folder(settings: Settings, typed: str) -> str:
    """The whole path of the folder a person typed, as the agents on this computer name it, when it is there."""
    home = settings.shown(settings.agents_home)
    text = typed.strip()
    if text == "~" or text.startswith("~/"):
        text = home + text[1:]
    if not Path(text).is_absolute():
        raise FolderRefused("Type the whole path of the folder, starting with / or ~.")
    folder = Path(os.path.normpath(text))
    here = seen_at(settings, folder)
    if here is None:
        raise FolderRefused(f"Tether.ai runs in a container and sees only {home}. Type a folder in it.")
    if not os.path.isdir(here):  # noqa: PTH112  Path.is_dir raises on a folder that may not be looked into
        raise FolderRefused(f"{folder} is not a folder on this computer.")
    return str(folder)
