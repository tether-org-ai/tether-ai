"""What a fork (FR-SES-09, FR-SES-10) shares between agents: the placeholder left where an output was removed, a token
estimate, and the draft an adapter returns. Adapters build the new file; the engine writes it."""

import contextlib
import json
import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from typing import Any

from tether.domain.operations import FileAction
from tether.domain.paths import PathRewrite

PLACEHOLDER = "[Output removed with Tether.ai to make this session smaller.]"


ERASED = "[Removed with Tether.ai]"
"""What stands where a record that is not a message repeated words the person removed."""

COPY_LENGTH = 16
"""Removed words this long are erased wherever they occur; shorter ones ("OK") only where they are the whole text."""

_TEXT_KEYS = frozenset(
    {
        "aggregated_output",
        "content",
        "formatted_output",
        "last_agent_message",
        "message",
        "output",
        "prompt",
        "rendered",
        "stderr",
        "stdout",
        "text",
    }
)
_FIXED_KEYS = frozenset(
    {
        "call_id",
        "cwd",
        "encrypted_content",
        "gitBranch",
        "id",
        "name",
        "parentUuid",
        "phase",
        "role",
        "sessionId",
        "signature",
        "status",
        "thread_id",
        "timestamp",
        "toolUseID",
        "toolUseId",
        "tool_use_id",
        "type",
        "uuid",
    }
)


def words_of(value: Any) -> set[str]:
    """Every text in a removed piece of a conversation. A tool's arguments kept as JSON in a string count too, since
    another record may hold them decoded. A bare path does not: records name the files and folders they work on."""
    if isinstance(value, str):
        path = value.startswith(("/", "~")) and not any(c.isspace() for c in value)
        found = {value} if value.strip() and not path else set()
        if value[:1] in ("{", "["):
            with contextlib.suppress(ValueError):
                found |= words_of(json.loads(value))
        return found
    if isinstance(value, dict):
        return {w for k, v in value.items() if k not in _FIXED_KEYS for w in words_of(v)}
    if isinstance(value, list):
        return {w for v in value for w in words_of(v)}
    return set()


def longest_first(words: Iterable[str]) -> list[str]:
    return sorted(words, key=lambda w: (-len(w), w))


def erase(value: Any, words: Collection[str], key: str = "") -> Any:
    """`value` with every copy of the removed `words` (longest first) replaced. Ids and folders are never touched: they
    may be words of a removed command, and the session needs them."""
    if isinstance(value, str):
        if key in _FIXED_KEYS:
            return value
        if key in _TEXT_KEYS and (value in words or (len(value) >= COPY_LENGTH and any(value in w for w in words))):
            return ERASED
        for word in words:
            if len(word) >= COPY_LENGTH and word in value:
                value = value.replace(word, ERASED)
        return value
    if isinstance(value, dict):
        return {k: erase(v, words, k) for k, v in value.items()}
    if isinstance(value, list):
        return [erase(v, words, key) for v in value]
    return value


def rewrite_lines(content: bytes, rewrite: PathRewrite) -> bytes:
    """A JSONL transcript with its paths in another folder. A line that names none keeps its bytes."""
    out: list[bytes] = []
    for line in content.splitlines(keepends=True):
        data = json.loads(line)
        moved = rewrite(data)
        out.append(
            line if moved == data else json.dumps(moved, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
        )
    return b"".join(out)


TITLE_START = 24
"""A title that begins with this much of a removed text was made from it, whatever follows."""


def repeats(title: str, words: Iterable[str]) -> bool:
    """Whether a title gives away removed words: an unnamed session is called by its first prompt, cut to a line."""
    start = re.sub(r"(?: \(fork\))+$", "", " ".join(title.split())).rstrip("…").rstrip()
    lines = [" ".join(w.split()) for w in words]
    return any(
        w.startswith(start) or (len(w) >= COPY_LENGTH and w in start) or start[:TITLE_START] == w[:TITLE_START]
        for w in lines
        if w
    )


def estimate_tokens(characters: int) -> int:
    """Characters divided by 4, the estimate the UI labels "estimated" (SDD 6.2)."""
    return characters // 4


@dataclass(frozen=True)
class ForkDraft:
    """The new session an adapter would write, and what pruning took out of it."""

    native_id: str
    actions: list[FileAction]
    removed_messages: int
    trimmed_outputs: int
    tokens_before: int
    tokens_after: int
    words: list[str] = field(default_factory=list)
    """Every text that was taken out, longest first: the fork's title must not bring it back."""
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ImportDraft:
    """The new session an adapter would write from a package."""

    native_id: str
    actions: list[FileAction]
    notes: list[str] = field(default_factory=list)
    stamp: str | None = None
    """What the adapter's `conversation_stamp` answers for the session while nobody has gone on with it. Only for an
    agent that has no transcript file of its own for a session; otherwise the file's hash is used."""


class ImportRefused(ValueError):
    """The adapter cannot add this session. The message says why, for a person."""


class UnknownSelection(ValueError):
    """Ids that name nothing in the session."""

    def __init__(self, ids: list[str]) -> None:
        super().__init__(f"not in this session: {', '.join(ids)}")
        self.ids = ids
