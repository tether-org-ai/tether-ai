"""The steps of an Antigravity conversation as its database keeps them, and a new database
(docs/formats/antigravity.md).

A step is a row with two protobuf messages: its header (`metadata`) and its content (`step_payload`), which holds a copy
of the header. The header names the conversation and the step's place in it.
"""

import json
import sqlite3
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from tether.adapters.sdk import protobuf
from tether.adapters.sdk.forking import ImportRefused
from tether.adapters.sdk.protobuf import Field
from tether.adapters.sdk.sqlite import insert_row, read_tables

Row = dict[str, Any]

USER, REPLY, SYSTEM, RESULT = 14, 15, 101, 132
SUMMARY = 23
"""What the program puts in the place of older steps when a conversation gets long. It names the steps it covers."""
BODY = {USER: 19, REPLY: 20, SYSTEM: 114, RESULT: 140}
"""The field of a step's content that holds what it says."""
_FROM = {USER: 4, REPLY: 2, SYSTEM: 5, RESULT: 2}
_HEADER, _CREATED, _CALL, _DONE, _PLACE = 5, 1, 4, 8, 20
_ASKED, _THOUGHT, _CALL_THOUGHT = 7, 14, 7
_FINISHED = 3
PAGE = 32768
CONVERSATION = 4
"""The kind of trajectory both programs write for a conversation."""

COLUMNS = (
    "idx",
    "step_type",
    "status",
    "has_subtrajectory",
    "metadata",
    "error_details",
    "permissions",
    "task_details",
    "render_info",
    "step_payload",
    "step_format",
)
_SCHEMA = """
CREATE TABLE `trajectory_meta` (`trajectory_id` text,`cascade_id` text,`trajectory_type` integer,`source` integer,PRIMARY KEY (`trajectory_id`));
CREATE TABLE `steps` (`idx` integer,`step_type` integer NOT NULL DEFAULT 0,`status` integer NOT NULL DEFAULT 0,`has_subtrajectory` numeric NOT NULL DEFAULT false,`metadata` blob,`error_details` blob,`permissions` blob,`task_details` blob,`render_info` blob,`step_payload` blob,`step_format` integer NOT NULL DEFAULT 0,PRIMARY KEY (`idx`));
CREATE INDEX `idx_steps_status` ON `steps`(`status`);
CREATE INDEX `idx_steps_step_type` ON `steps`(`step_type`);
CREATE TABLE `gen_metadata` (`idx` integer,`data` blob,`size` integer NOT NULL DEFAULT 0,PRIMARY KEY (`idx`));
CREATE TABLE `executor_metadata` (`idx` integer,`data` blob,PRIMARY KEY (`idx`));
CREATE TABLE `parent_references` (`idx` integer,`data` blob,PRIMARY KEY (`idx`));
CREATE TABLE `trajectory_metadata_blob` (`id` text DEFAULT "main",`data` blob,PRIMARY KEY (`id`));
CREATE TABLE `battle_mode_infos` (`idx` integer,`data` blob,PRIMARY KEY (`idx`));
"""  # noqa: E501 - as the program itself writes it


def read(database: Path) -> tuple[str, list[Row]]:
    """The conversation's inner id and its steps. Raises ImportRefused for a database of another shape."""

    def work(db: sqlite3.Connection) -> tuple[str, list[Row]]:
        if {r["name"] for r in db.execute("PRAGMA table_info(steps)")} != set(COLUMNS):
            raise ImportRefused(
                "This conversation is in a version of Antigravity's format that Tether.ai can't change."
            )
        found = db.execute("SELECT trajectory_id FROM trajectory_meta").fetchone()
        query = f"SELECT {', '.join(COLUMNS)} FROM steps ORDER BY idx"  # noqa: S608 - fixed names
        return str(found["trajectory_id"]) if found else "", [dict(r) for r in db.execute(query)]

    return read_tables(database, {"steps": None, "trajectory_meta": ("trajectory_id",)}, work)


def message(*given: tuple[int, int | bytes | str | None]) -> bytes:
    """A message of these fields, without those that are None."""
    return protobuf.encode((n, v.encode() if isinstance(v, str) else v) for n, v in given if v is not None)


def stamp(ms: int) -> bytes:
    """A protobuf timestamp."""
    return message((1, ms // 1000), (2, ms % 1000 * 1_000_000 or None))


def call_field(call_id: str, name: str, given: Mapping[str, Any]) -> bytes:
    return message((1, call_id), (2, name), (3, json.dumps(given, ensure_ascii=False)))


def _place(trajectory: str, native: str, index: int) -> bytes:
    return message((1, trajectory), (2, index or None), (4, native))


def step(kind: int, body: bytes, at: int, call: bytes | None = None) -> Row:
    """A new, finished step. `placed` gives it its place in a conversation."""
    header = message((_CREATED, stamp(at)), (3, _FROM[kind]), (_CALL, call), (_DONE, stamp(at)), (_PLACE, b""))
    payload = message((1, kind), (4, _FINISHED), (_HEADER, header), (BODY[kind], body))
    return {
        **dict.fromkeys(COLUMNS),
        "step_type": kind,
        "status": _FINISHED,
        "has_subtrajectory": 0,
        "metadata": header,
        "step_payload": payload,
        "step_format": 0,
    }


def content(row: Row) -> list[Field]:
    return protobuf.fields(row["step_payload"] or b"")


def body(row: Row) -> list[Field]:
    """What the step says, empty for a kind Tether.ai does not know."""
    number = BODY.get(row["step_type"])
    return [] if number is None else protobuf.sub(content(row), number)


def with_body(row: Row, said: list[Field]) -> Row:
    changed = protobuf.replaced(content(row), BODY[row["step_type"]], protobuf.encode(said))
    return {**row, "step_payload": protobuf.encode(changed)}


def shortened(row: Row, text: str) -> Row:
    """The result of a call with other words: a plain tool result, whatever kind of step it was."""
    asked = protobuf.sub(protobuf.fields(row["metadata"] or b""), _CALL)
    try:
        given = json.loads(protobuf.text(asked, 3))
    except ValueError:
        given = {}
    said = message((1, RESULT), (4, _FINISHED), (_HEADER, row["metadata"]), (BODY[RESULT], result(given, text)))
    return {**row, "step_type": RESULT, "step_payload": said, "render_info": None, "task_details": None}


def without_thoughts(row: Row) -> Row:
    """The step without its locked thoughts: the model's own, which only it can read, beside a reply and beside each
    call. The program goes on without them."""

    def bare(call: bytes) -> bytes:
        return protobuf.encode(f for f in protobuf.fields(call) if f[0] != _CALL_THOUGHT)

    def calls(found: list[Field], number: int) -> list[Field]:
        return [(n, bare(v) if n == number and isinstance(v, bytes) else v) for n, v in found]

    header = protobuf.encode(calls(protobuf.fields(row["metadata"] or b""), _CALL))
    row = {**row, "metadata": header}
    if row["step_type"] != REPLY:
        return row  # `placed` puts the header into the content as well
    return with_body(row, [f for f in calls(body(row), _ASKED) if f[0] != _THOUGHT])


def result(given: Mapping[str, Any], text: str) -> bytes:
    """What a tool gave back, with its arguments as the screen shows them."""
    shown = [(1, message((1, k), (2, v if isinstance(v, str) else json.dumps(v)))) for k, v in given.items()]
    return message(*shown, (2, message((1, text))))


def placed(rows: Sequence[Row], trajectory: str, native: str, now: int) -> list[Row]:
    """The steps as those of this conversation, numbered in their order. The last one is from now: both programs, and
    Tether.ai, sort a conversation by it."""
    out = []
    for index, row in enumerate(rows):
        header = protobuf.fields(row["metadata"] or b"")
        header = protobuf.replaced(header, _PLACE, _place(trajectory, native, index))
        if index == len(rows) - 1:
            header = protobuf.replaced(header, _CREATED, stamp(now))
        packed = protobuf.encode(header)
        payload = protobuf.encode(protobuf.replaced(content(row), _HEADER, packed))
        out.append({**row, "idx": index, "metadata": packed, "step_payload": payload})
    return out


def about(native: str, cwd: str | None, project: str, created: int) -> bytes:
    """Where the conversation belongs: its folder and its project."""
    uri = Path(cwd).as_uri() if cwd else None
    folder = message((1, uri)) if uri else None
    return message((1, folder), (2, stamp(created)), (6, native), (7, uri), (18, project))


def database(native: str, trajectory: str, source: int, rows: Sequence[Row], about_it: bytes) -> bytes:
    """A conversation's database, built in memory."""
    db = sqlite3.connect(":memory:")
    try:
        db.execute(f"PRAGMA page_size = {PAGE}")
        db.execute("PRAGMA auto_vacuum = 2")
        db.executescript(_SCHEMA)
        db.execute("PRAGMA user_version = 1")
        db.execute("INSERT INTO trajectory_meta VALUES (?, ?, ?, ?)", (trajectory, native, CONVERSATION, source))
        db.execute("INSERT INTO trajectory_metadata_blob VALUES ('main', ?)", (about_it,))
        for row in rows:
            db.execute(*insert_row("steps", row))
        db.commit()
        return db.serialize()
    finally:
        db.close()
