"""The folders of this computer, one level at a time, so a person can browse to the one a shared session belongs to
(FR-SHR-05). Only names of folders are read, never files or what is in them.

In a container only the home folder is mounted: the list stays inside it and shows the host's paths, which are the ones
the agents use."""

import os
from pathlib import Path

from pydantic import BaseModel

from tether.infra.settings import Settings


class FolderRefused(Exception):
    """The folder cannot be listed; the message says why."""


class NotAbsolute(FolderRefused):
    pass


class Folder(BaseModel):
    name: str
    path: str


class FolderListing(BaseModel):
    path: str
    """The folder itself, as the agents on this computer name it."""
    parent: str | None
    """The folder above it, or none at the top of what can be browsed."""
    folders: list[Folder]
    """The folders directly in it by name, without the hidden ones."""


def _inside(path: Path, top: Path) -> bool:
    """Whether the path, links followed, is `top` or in it."""
    try:
        return path.resolve().is_relative_to(top.resolve())
    except (OSError, RuntimeError):
        return False


def listing(settings: Settings, wanted: str | None = None) -> FolderListing:
    """What is in `wanted`, or in the home folder."""
    home_map = settings.home_map
    if wanted is None:
        path = settings.agents_home
    else:
        if not Path(wanted).is_absolute():
            raise NotAbsolute("Give the whole path of the folder, from the top.")
        path = Path(os.path.normpath(wanted))
        if home_map is not None:
            if not path.is_relative_to(home_map.host):
                raise FolderRefused("Only folders in your home folder can be shown when Tether.ai runs in a container.")
            path = home_map.to_container(path)
    top = home_map.container if home_map is not None else None
    if top is not None and not _inside(path, top):
        raise FolderRefused("This folder is outside your home folder.")
    try:
        with os.scandir(path) as entries:
            names = [
                entry.name
                for entry in entries
                if not entry.name.startswith(".")
                and _is_folder(entry)
                and (top is None or not entry.is_symlink() or _inside(path / entry.name, top))
            ]
    except OSError as error:
        raise FolderRefused(f"This folder cannot be opened: {error.strerror or 'unknown error'}.") from error
    at_top = path == top or path.parent == path
    return FolderListing(
        path=settings.shown(path),
        parent=None if at_top else settings.shown(path.parent),
        folders=[
            Folder(name=name, path=settings.shown(path / name)) for name in sorted(names, key=lambda n: (n.lower(), n))
        ],
    )


def _is_folder(entry: "os.DirEntry[str]") -> bool:
    try:
        return entry.is_dir()
    except OSError:
        return False
