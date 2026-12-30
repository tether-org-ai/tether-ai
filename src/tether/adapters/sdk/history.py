"""What an adapter hands the services when profiles are to share one history (SDD 10.4)."""

from dataclasses import dataclass, field
from pathlib import Path

from tether.domain.identity import Profile
from tether.domain.operations import FileAction, Gather, SessionCheck


class HistoryRefused(ValueError):
    """These profiles cannot share a history as asked. The message says why."""


@dataclass
class Join:
    """A profile whose own history goes into the shared folder."""

    profile: Profile
    projects: Path
    moved: int = 0
    set_aside: int = 0


@dataclass
class HistoryDraft:
    shared: Path
    set_aside: Path
    """Where a file goes when the shared folder already has one of the same name. Nothing is deleted."""
    actions: list[FileAction] = field(default_factory=list)
    joins: list[Join] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cautions: list[str] = field(default_factory=list)
    gather: Gather | None = None
    """Set when the change makes the shared history: undo takes the newer sessions out of it."""
    checks: list[SessionCheck] = field(default_factory=list)
    """A session each joining profile must be able to read through its new link."""
