"""Shared machinery for writing MCP servers into an agent's config files (FR-MCP-04 to 08).

An adapter says where each scope lives (`Place`) and how a server looks in its file. This module turns a list of
changes into one FileAction per file: changes to the same file are applied one after the other on its text, and each
change goes through the surgical writers, so nothing else in the file moves.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from tether.adapters.sdk.surgical import json_get, json_remove, json_set, toml_set_table
from tether.domain.extensions import McpServer
from tether.domain.operations import FileAction
from tether.infra.fingerprint import ABSENT, state_of


class UnsupportedChange(ValueError):
    """This agent cannot do that to a server, and says why in words a person can read."""


@dataclass(frozen=True)
class McpChange:
    """Set a server (create or replace) or, with `server=None`, delete it."""

    scope: Literal["user", "project", "local"]
    project: Path | None
    name: str
    server: McpServer | None
    source: Path | None = None
    """The file the server is in now, for a change to one that is there. None when it is copied in."""


@dataclass(frozen=True)
class Place:
    """Where a scope's servers live: a file, its format, and the keys down to the `mcpServers` object."""

    path: Path
    kind: Literal["json", "jsonc", "toml"]
    prefix: tuple[str, ...]
    native: Callable[[McpServer], dict[str, Any]] | None = None
    """How a server looks here, when that is not the same in every file of the agent."""


def secret_values(values: dict[str, Any]) -> dict[str, str]:
    return {k: v.get_secret_value() for k, v in values.items()}


Side = Callable[[McpChange], list[tuple[Path, list[str], Callable[[Any], Any]]]]
"""Further edits a change needs: a file, a JSON path in it, and a function from the value there to the new one."""


def plan_changes(
    changes: list[McpChange],
    place: Callable[[McpChange], Place | list[Place]],
    native: Callable[[McpServer], dict[str, Any]],
    side: Side | None = None,
) -> list[FileAction]:
    """One FileAction per file touched. Changes to one file are applied in turn on its text. `side` names extra JSON
    edits a change needs (Claude keeps the list of switched-off project servers in `.claude.json`). `place` gives
    several places for a server that has to go from more than one file."""
    texts: dict[Path, str] = {}
    start: dict[Path, str] = {}
    first: dict[Path, str] = {}

    def load(file: Path) -> str:
        if file not in texts:
            first[file] = state_of(file)
            texts[file] = start[file] = file.read_text(encoding="utf-8") if file.is_file() else ""
        return texts[file]

    for change in changes:
        places = place(change)
        for where in places if isinstance(places, list) else [places]:
            text = load(where.path)
            value = None if change.server is None else (where.native or native)(change.server)
            if where.kind == "toml":
                text = toml_set_table(text, ".".join(where.prefix), change.name, value)
            else:
                keys, comments = [*where.prefix, change.name], where.kind == "jsonc"
                if value is not None:
                    text = json_set(text if text.strip() else "{}\n", keys, value, comments=comments)
                elif text.strip():
                    text = json_remove(text, keys, comments=comments)
            texts[where.path] = text
        for file, keys, update in side(change) if side is not None else []:
            body = load(file)
            current = json_get(body, keys) if body.strip() else None
            wanted = update(current)
            if wanted != current:
                texts[file] = json_set(body if body.strip() else "{}\n", keys, wanted)
    actions: list[FileAction] = []
    for file, text in texts.items():
        if text == start[file] and (first[file] != ABSENT or not text):  # removing what is not there makes no file
            continue
        if first[file] == ABSENT:
            actions.append(FileAction(kind="create", path=file, content=text.encode()))
        else:
            actions.append(FileAction(kind="replace", path=file, content=text.encode(), expected_hash=first[file]))
    return actions
