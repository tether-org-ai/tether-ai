"""The `[[sync.skills]]` and `[[sync.mcp]]` entries of `config.toml`. They are read from the file every time, since
the app changes them while it runs, and a change keeps every other line and comment."""

import os
import tempfile
from pathlib import Path
from typing import Any

import tomlkit
from pydantic import ValidationError
from tomlkit import TOMLDocument
from tomlkit.exceptions import TOMLKitError
from tomlkit.items import AoT

from tether.domain.sync import ITEMS_KEY, SyncGroup, SyncKind


class SyncConfigError(ValueError):
    """`config.toml` cannot be read, or an entry in it is not a group."""


def _document(config: Path) -> TOMLDocument:
    try:
        return tomlkit.parse(config.read_text(encoding="utf-8")) if config.is_file() else tomlkit.document()
    except (OSError, UnicodeError, TOMLKitError) as error:
        raise SyncConfigError(f"config.toml cannot be read: {error}") from None


def _groups(document: TOMLDocument) -> list[SyncGroup]:
    section: Any = document.unwrap().get("sync", {})
    found: list[SyncGroup] = []
    if not isinstance(section, dict):
        raise SyncConfigError("config.toml: `sync` must hold [[sync.skills]] and [[sync.mcp]] entries")
    for kind, key in ITEMS_KEY.items():
        entries = section.get(kind, [])
        if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
            raise SyncConfigError(f"config.toml: write each group as a [[sync.{kind}]] entry")
        for entry in entries:
            fields = {"items" if name == key else name: value for name, value in entry.items()}
            try:
                found.append(SyncGroup.model_validate(fields | {"kind": kind}))
            except ValidationError as error:
                wrong = error.errors()[0]
                where = ".".join(str(part) for part in wrong["loc"]).replace("items", key)
                raise SyncConfigError(f"config.toml: a [[sync.{kind}]] entry: {where} {wrong['msg']}") from None
    return found


def load(config: Path) -> list[SyncGroup]:
    """Every group, skills first, each kind in the order of the file."""
    return _groups(_document(config))


def _table(group: SyncGroup) -> Any:
    table = tomlkit.table()
    table["name"] = group.name
    table[ITEMS_KEY[group.kind]] = group.items
    table["profiles"] = group.profiles
    table["source"] = group.source
    return table


def _index(entries: AoT, name: str) -> int | None:
    return next((i for i, entry in enumerate(entries) if str(entry.get("name", "")).strip() == name), None)


def save(config: Path, group: SyncGroup) -> None:
    """Add the group, or put it in place of the one of its kind with the same name."""
    document = _document(config)
    _groups(document)  # a file that is already wrong is left for its owner
    if "sync" not in document:
        document["sync"] = tomlkit.table(is_super_table=True)
    section: Any = document["sync"]
    if group.kind not in section:
        section[group.kind] = tomlkit.aot()
    entries: AoT = section[group.kind]
    at = _index(entries, group.name)
    if at is None:
        entries.append(_table(group))
    else:
        entries[at] = _table(group)
    _write(config, tomlkit.dumps(document))


def remove(config: Path, kind: SyncKind, name: str) -> bool:
    """Whether there was a group of this kind and name to remove. No agent file is touched."""
    document = _document(config)
    _groups(document)
    section: Any = document.get("sync")
    entries: AoT | None = section.get(kind) if section is not None else None
    at = _index(entries, name) if entries is not None else None
    if entries is None or at is None:
        return False
    del entries[at]
    if not entries:
        del section[kind]
    if not section:
        del document["sync"]
    _write(config, tomlkit.dumps(document))
    return True


def _write(config: Path, text: str) -> None:
    """Whole or not at all, with the mode the file had; a new one is the owner's alone."""
    config.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle, temporary = tempfile.mkstemp(dir=config.parent, prefix=".config-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        if config.is_file():
            Path(temporary).chmod(config.stat().st_mode & 0o777)
        Path(temporary).replace(config)
    finally:
        Path(temporary).unlink(missing_ok=True)
