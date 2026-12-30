"""The files of an Antigravity or `agy` conversation, for the plans that add, change or delete one (docs/formats/
antigravity.md). The summaries database is never written: the engine of both programs rebuilds it from the
conversations."""

import json
import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from tether.adapters.sdk import antigravity_transcript as transcript
from tether.adapters.sdk.antigravity_history import Record, edited_file
from tether.adapters.sdk.antigravity_steps import Row
from tether.adapters.sdk.guard import check_readable
from tether.adapters.sdk.sqlite import Statement, quoted
from tether.domain.operations import FileAction
from tether.infra.fingerprint import file_hash, state_of

TITLE = re.compile(r'(?:^|\s)title:\s*("(?:[^"\\\n]|\\.)*")')
"""The title field of an annotation, a protobuf message in text form. Group 1 is its quoted value."""


def annotation_file(app: Path, native_id: str) -> Path:
    return app / "annotations" / f"{native_id}.pbtxt"


def pb_text(text: str) -> str:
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
        return [*actions, FileAction(kind="create", path=path, content=f"title:{pb_text(title)}\n".encode())]
    said = check_readable(path).read_bytes().decode("utf-8")
    found = TITLE.search(said)
    new = said[: found.start(1)] + pb_text(title) + said[found.end(1) :] if found else f"title:{pb_text(title)} {said}"
    return [FileAction(kind="replace", path=path, content=new.encode(), expected_hash=file_hash(path))]


def new(
    app: Path, native_id: str, database: bytes, transcripts: Mapping[str, bytes], title: str | None
) -> list[FileAction]:
    """The files of a new conversation. The program makes its other files when it opens it."""
    files = {
        app / "conversations" / f"{native_id}.db": database,
        **{transcript.logs_of(app, native_id) / name: said for name, said in transcripts.items()},
        **({annotation_file(app, native_id): f"title:{pb_text(title)}\n".encode()} if title else {}),
    }
    folders = [f for f in (transcript.logs_of(app, native_id) if transcripts else None, app / "annotations") if f]
    made = [FileAction(kind="create", path=path, content=content) for path, content in files.items()]
    return [made[0], *(FileAction(kind="mkdir", path=f) for f in folders if not f.is_dir()), *made[1:]]


def _hex(value: object) -> str:
    """A value inside a statement: a plan keeps parameters as JSON, which has no bytes."""
    return "NULL" if value is None else f"X'{value.hex()}'" if isinstance(value, bytes) else str(int(str(value)))


def _insert(row: Row) -> Statement:
    names, values = ", ".join(quoted(n) for n in row), ", ".join(_hex(v) for v in row.values())
    return f"INSERT INTO steps ({names}) VALUES ({values})", ()  # noqa: S608 - fixed names, numbers and hex digits


def edit(
    app: Path, native_id: str, database: Path, index: int, row: Row, line: Callable[[Record], Record]
) -> list[FileAction]:
    """One step changed, in the database and in every transcript that has it: the program also keeps them in parts."""
    changed = f"UPDATE steps SET step_payload = {_hex(row['step_payload'])} WHERE idx = ?"  # noqa: S608 - hex digits
    actions = [FileAction(kind="sqlite", path=database, sql=[(changed, (index,))])]
    for path in sorted(transcript.logs_of(app, native_id).rglob("*.jsonl")):
        content = edited_file(path, index, line)
        if content is not None:
            actions.append(FileAction(kind="replace", path=path, content=content, expected_hash=file_hash(path)))
    return actions


def rewritten(
    app: Path, native_id: str, database: Path, rows: Sequence[Row], about: bytes, transcripts: Mapping[str, bytes]
) -> list[FileAction]:
    """The conversation with other steps. What the program noted about the old ones goes."""
    logs = transcript.logs_of(app, native_id)
    statements: list[Statement] = [
        (f"DELETE FROM {table}", ())  # noqa: S608 - fixed names
        for table in ("steps", "gen_metadata", "executor_metadata", "parent_references", "battle_mode_infos")
    ]
    statements += [_insert(row) for row in rows]
    statements.append((f"UPDATE trajectory_metadata_blob SET data = {_hex(about)}", ()))  # noqa: S608 - hex digits
    actions = [FileAction(kind="sqlite", path=database, sql=statements)]
    for name, content in transcripts.items():
        path = logs / name
        if path.is_file():
            actions.append(FileAction(kind="replace", path=path, content=content, expected_hash=file_hash(path)))
        else:
            actions.append(FileAction(kind="create", path=path, content=content))
    parts = logs / "chunks"
    if parts.is_dir():
        actions.append(FileAction(kind="delete", path=parts, expected_hash=state_of(parts)))
    return actions
