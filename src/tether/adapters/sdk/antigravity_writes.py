"""Delete and rename for Antigravity and `agy` (docs/formats/antigravity.md). The summaries database is never written:
the engine of both programs rebuilds it from the conversations."""

import json
import re
from collections.abc import Sequence
from pathlib import Path

from tether.adapters.sdk.guard import check_readable
from tether.domain.operations import FileAction
from tether.infra.fingerprint import file_hash, state_of

TITLE = re.compile(r'(?:^|\s)title:\s*("(?:[^"\\\n]|\\.)*")')
"""The title field of an annotation, a protobuf message in text form. Group 1 is its quoted value."""


def annotation_file(app: Path, native_id: str) -> Path:
    return app / "annotations" / f"{native_id}.pbtxt"


def quoted(text: str) -> str:
    """A string as the text form of protobuf writes it."""
    return json.dumps(text, ensure_ascii=False)


def delete(app: Path, natives: Sequence[str]) -> list[FileAction]:
    """Everything that makes up these conversations: the database with its log, the `brain/` folder with the
    transcript, the annotation and the lock. SQLite's `-shm` scratch file stays: it changes when somebody only reads
    the database, and means nothing without it."""
    actions: list[FileAction] = []
    for native in natives:
        database = app / "conversations" / f"{native}.db"
        for path in (
            database,
            database.with_name(f"{database.name}-wal"),
            app / "brain" / native,
            annotation_file(app, native),
            app / "presence" / f"{native}.lock",
        ):
            if path.exists():
                actions.append(FileAction(kind="delete", path=check_readable(path), expected_hash=state_of(path)))
    return actions


def rename(app: Path, native_id: str, title: str) -> list[FileAction]:
    """The annotation, where both programs keep the name a person gave. Its other bytes stay."""
    path = annotation_file(app, native_id)
    if not path.is_file():
        actions = [] if path.parent.is_dir() else [FileAction(kind="mkdir", path=path.parent)]
        return [*actions, FileAction(kind="create", path=path, content=f"title:{quoted(title)}\n".encode())]
    said = check_readable(path).read_bytes().decode("utf-8")
    found = TITLE.search(said)
    new = said[: found.start(1)] + quoted(title) + said[found.end(1) :] if found else f"title:{quoted(title)} {said}"
    return [FileAction(kind="replace", path=path, content=new.encode(), expected_hash=file_hash(path))]
