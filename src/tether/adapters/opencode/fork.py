"""A fork of an OpenCode session: the same messages under new ids, minus what the person removed (FR-SES-09, FR-SES-10).

A tool call and its output are parts of one message here, so they always go together. The original is only read.
"""

import json
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from tether.adapters.opencode.importer import new_ids, renamed
from tether.adapters.opencode.messages import MessageRow, blocks_of
from tether.adapters.opencode.writing import NewMessage
from tether.adapters.sdk.forking import (
    PLACEHOLDER,
    UnknownSelection,
    erase,
    estimate_tokens,
    longest_first,
    words_of,
)
from tether.domain.paths import PathRewrite
from tether.domain.uir import ToolResultBlock

_SAID = ("user", "assistant")


@dataclass(frozen=True)
class Forked:
    messages: list[NewMessage]
    ids: list[str]
    words: list[str]
    """Every text that was taken out, longest first."""
    removed_messages: int
    trimmed_outputs: int
    tokens_before: int
    tokens_after: int


def _size(data: Any) -> int:
    return len(json.dumps(data, ensure_ascii=False))


def _shortened(part: Any, trim: Collection[str]) -> tuple[Any, set[str]]:
    """A tool call without what it gave back, and the texts that went. Its `metadata` is what OpenCode shows of the
    output, so that goes as well."""
    if not isinstance(part, dict) or part.get("type") != "tool" or part.get("id") not in trim:
        return part, set()
    state = part.get("state")
    state = state if isinstance(state, dict) else {}
    kept = {k: v for k, v in state.items() if k in ("status", "input")}
    if state.get("status") == "error":
        error = state.get("error")
        kept["error"] = {**(error if isinstance(error, dict) else {}), "message": PLACEHOLDER}
    else:
        kept |= {"content": [{"type": "text", "text": PLACEHOLDER}], "metadata": {}}
    gone = {k: v for k, v in state.items() if k not in ("status", "input")}
    return {**part, "state": kept}, words_of(gone)


def fork_messages(
    rows: list[MessageRow], remove: set[str], trim: set[str], rewrite: PathRewrite | None = None
) -> Forked:
    turns = {row.id: turn for row in rows if (turn := blocks_of(row)) is not None}
    outputs = {b.call_id for _, blocks in turns.values() for b in blocks if isinstance(b, ToolResultBlock)}
    if unknown := sorted((remove - set(turns)) | (trim - outputs)):
        raise UnknownSelection(unknown)

    gone = longest_first({w for r in rows if r.id in remove for w in words_of(r.data)})
    cut: set[str] = set()
    kept: list[tuple[str, NewMessage]] = []
    trimmed = before = after = 0
    for row in rows:
        if row.data is None:
            continue
        size = _size(row.data) if row.id in turns else 0
        before += size
        if row.id in remove or (row.type == "idle" and (not kept or kept[-1][1].type == "idle")):
            continue  # with all of a turn removed, how it ended goes too
        data = row.data
        if row.type not in _SAID and gone:  # a summary or a note may repeat what was removed
            data = erase(data, gone)
        content = data.get("content")
        if trim and isinstance(content, list):
            parts = [_shortened(part, trim) for part in content]
            data = {**data, "content": [part for part, _ in parts]}
            cut |= {w for _, words in parts for w in words}
            trimmed += sum(1 for old, (new, _) in zip(content, parts, strict=True) if new is not old)
        after += _size(data) if size else 0
        kept.append((row.id, NewMessage(row.type, row.created, data if rewrite is None else rewrite(data))))

    messages = [message for _, message in kept]
    ids = new_ids(messages)
    names = dict(zip((old for old, _ in kept), ids, strict=True))
    following: str | None = None
    for row in reversed(rows):  # what named a message that is gone names the next one
        following = names.get(row.id, following)
        if following is not None:
            names.setdefault(row.id, following)
    return Forked(
        [NewMessage(m.type, m.created, renamed(m.data, names)) for m in messages],
        ids,
        longest_first({*gone, *cut}),
        len(remove),
        trimmed,
        estimate_tokens(before),
        estimate_tokens(after),
    )
