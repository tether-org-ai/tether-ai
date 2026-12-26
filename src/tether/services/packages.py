"""Open a `.tether` package someone sent (SDD 9.5, FR-SHR-03).

A package is a zip from a person the user trusts, but it is still a file from outside, so it is checked before
anything is read from it: its size, the names of its entries, that it holds no links, that each file is the one the
manifest lists, and that the manifest and the session are what they say they are. Opening writes only to Tether.ai's
own inbox folder."""

import hashlib
import re
import shutil
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from pydantic import ValidationError

from tether.domain.sharing import MANIFEST, SESSION_FILE, PackageManifest
from tether.domain.uir import UIRSession

MAX_ENTRIES = 5000
PACKAGE_ID = re.compile(r"^[0-9A-HJKMNP-TV-Z]{26}$")
_MEDIA = re.compile(r"^media/[0-9a-f]{64}(\.[a-z0-9]{1,8})?$")
_RATIO = 200
"""A file that expands to more than this many times its stored size is refused (a zip bomb)."""


class PackageError(Exception):
    """A package Tether.ai will not open, or will not write. The message says why, in words for a person."""


@dataclass(frozen=True)
class Opened:
    manifest: PackageManifest
    session: UIRSession
    folder: Path


def _check_names(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    infos = archive.infolist()
    if not infos or len(infos) > MAX_ENTRIES:
        raise PackageError("This file is not a Tether.ai package: it has no entries or far too many.")
    seen: set[str] = set()
    for info in infos:
        name = info.filename
        path = PurePosixPath(name)
        if name in seen:
            raise PackageError(f"The package lists {name} twice.")
        seen.add(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name or name.startswith("/") or "\0" in name:
            raise PackageError(f"The package has an entry outside its own folder: {name!r}.")
        if info.is_dir():
            raise PackageError("The package has a folder entry, which a package never does.")
        if stat.S_ISLNK(info.external_attr >> 16):
            raise PackageError(f"The package has a link ({name}), which a package never does.")
        if info.flag_bits & 0x1:
            raise PackageError("The package is encrypted.")
        if name != MANIFEST and name != SESSION_FILE and not _MEDIA.match(name):
            raise PackageError(f"The package has a file Tether.ai does not know: {name!r}.")
    if infos[0].filename != MANIFEST:
        raise PackageError("The manifest is not the first entry of the package.")
    return infos


def _read_all(archive: zipfile.ZipFile, infos: list[zipfile.ZipInfo], max_bytes: int) -> dict[str, bytes]:
    total = sum(i.file_size for i in infos)
    if total > max_bytes:
        raise PackageError(f"The package is larger than the {max_bytes // (1024 * 1024)} MB limit once opened.")
    files: dict[str, bytes] = {}
    for info in infos:
        if info.file_size > max(1, info.compress_size) * _RATIO and info.file_size > 1024 * 1024:
            raise PackageError(f"{info.filename} expands far more than a real file would.")
        with archive.open(info) as handle:
            data = handle.read(info.file_size + 1)
        if len(data) != info.file_size:
            raise PackageError(f"{info.filename} is not the size the package says.")
        files[info.filename] = data
    return files


def open_package(path: Path, inbox: Path, *, max_mb: int) -> Opened:
    """Check the file, then unpack it to `inbox/<package id>/` and return what it holds. Refuses with `PackageError`
    and writes nothing when any check fails."""
    max_bytes = max_mb * 1024 * 1024
    try:
        size = path.stat().st_size
    except OSError as error:
        raise PackageError(f"The file cannot be read: {error.strerror or error}.") from error
    if size > max_bytes:
        raise PackageError(f"The file is larger than the {max_mb} MB limit.")
    try:
        with zipfile.ZipFile(path) as archive:
            infos = _check_names(archive)
            files = _read_all(archive, infos, max_bytes)
    except zipfile.BadZipFile as error:
        raise PackageError("This file is not a zip, so it is not a Tether.ai package.") from error
    try:
        manifest = PackageManifest.model_validate_json(files[MANIFEST])
    except ValidationError as error:
        raise PackageError("The manifest is not one this version of Tether.ai understands.") from error
    if not PACKAGE_ID.match(manifest.package_id):
        raise PackageError("The package has no usable id.")
    body = {name: data for name, data in files.items() if name != MANIFEST}
    if set(body) != set(manifest.files):
        raise PackageError("The files in the package are not the ones its manifest lists.")
    for name, data in body.items():
        if hashlib.sha256(data).hexdigest() != manifest.files[name]:
            raise PackageError(f"{name} has been changed since the package was made.")
    if SESSION_FILE not in body:
        raise PackageError("The package holds no session.")
    try:
        session = UIRSession.model_validate_json(body[SESSION_FILE])
    except ValidationError as error:
        raise PackageError("The session in the package is not one this version of Tether.ai understands.") from error
    folder = inbox / manifest.package_id
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(mode=0o700, parents=True)
    for name, data in files.items():
        target = folder / name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(0o600)
    return Opened(manifest=manifest, session=session, folder=folder)


def load(inbox: Path, package_id: str) -> Opened:
    """A package opened before, read back from the inbox."""
    if not PACKAGE_ID.match(package_id):
        raise PackageError("There is no such package.")
    folder = inbox / package_id
    try:
        manifest = PackageManifest.model_validate_json((folder / MANIFEST).read_bytes())
        session = UIRSession.model_validate_json((folder / SESSION_FILE).read_bytes())
    except (OSError, ValidationError) as error:
        raise PackageError("There is no such package.") from error
    return Opened(manifest=manifest, session=session, folder=folder)


def listing(inbox: Path) -> list[PackageManifest]:
    """The packages in the inbox, newest first."""
    found: list[PackageManifest] = []
    for folder in inbox.iterdir() if inbox.is_dir() else []:
        try:
            found.append(PackageManifest.model_validate_json((folder / MANIFEST).read_bytes()))
        except (OSError, ValidationError):
            continue
    return sorted(found, key=lambda m: m.shared_at, reverse=True)
