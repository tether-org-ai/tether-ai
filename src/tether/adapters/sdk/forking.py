"""What a fork (FR-SES-09, FR-SES-10) shares between agents: the placeholder left where an output was removed, a token
estimate, and the draft an adapter returns. Adapters build the new file; the engine writes it."""

from dataclasses import dataclass, field

from tether.domain.operations import FileAction

PLACEHOLDER = "[Output removed with Tether.ai to make this session smaller.]"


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
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ImportDraft:
    """The new session an adapter would write from a package."""

    native_id: str
    actions: list[FileAction]
    notes: list[str] = field(default_factory=list)


class ImportRefused(ValueError):
    """The adapter cannot add this session. The message says why, for a person."""


class UnknownSelection(ValueError):
    """Ids that name nothing in the session."""

    def __init__(self, ids: list[str]) -> None:
        super().__init__(f"not in this session: {', '.join(ids)}")
        self.ids = ids
