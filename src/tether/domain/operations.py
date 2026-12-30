"""Write plans and operations (SDD 4.3 and 8).

An adapter describes a change as a `WritePlan`; only the engine carries it out. A plan is plain data, so it can be
shown, stored and checked again just before it is applied.
"""

import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import ConfigDict, Field, model_validator

from tether.domain.base import Model
from tether.domain.identity import AgentId, SessionRef

PLAN_LIFETIME = timedelta(minutes=10)

ActionKind = Literal["create", "replace", "delete", "mkdir", "symlink", "copytree", "sqlite", "move", "rmdir"]
OperationStatus = Literal["applying", "applied", "failed", "rolled_back", "undone"]

_NEEDS_CONTENT = ("create", "replace")
_NEEDS_EXPECTED_HASH = ("replace", "delete")  # nothing is overwritten or removed without saying what was there
_NEEDS_TARGET = ("symlink", "copytree", "move")


class FileAction(Model):
    """One atomic step for the engine."""

    model_config = ConfigDict(ser_json_bytes="base64", val_json_bytes="base64")

    kind: ActionKind
    path: Path
    content: bytes | None = None
    """The file's new bytes (create and replace)."""
    content_hash: str | None = None
    """SHA-256 of `content`, filled in from it. It is all the journal keeps of a file."""
    expected_hash: str | None = None
    """SHA-256 the file had when the plan was built (replace and delete)."""
    target: Path | None = None
    """What a symlink points at, the folder a copytree copies, or where a move puts `path` (ADR-21)."""
    sql: list[tuple[str, tuple[Any, ...]]] | None = None
    """Statements for one SQLite database, run in one transaction."""
    log: bool = False
    """The agent adds lines to the end of this file. Undo keeps what was added since the change."""
    private: bool = False
    """The database also holds credentials: the snapshot keeps the rows the statements change and never a copy of the
    file (ADR-19)."""

    @model_validator(mode="before")
    @classmethod
    def _hash_the_content(cls, data: Any) -> Any:
        if isinstance(data, dict) and isinstance(data.get("content"), bytes) and not data.get("content_hash"):
            return {**data, "content_hash": hashlib.sha256(data["content"]).hexdigest()}
        return data

    @model_validator(mode="after")
    def _has_what_its_kind_needs(self) -> Self:
        missing = [
            name
            for name, needed in (
                ("content", self.kind in _NEEDS_CONTENT and self.content_hash is None),
                ("expected_hash", self.kind in _NEEDS_EXPECTED_HASH and self.expected_hash is None),
                ("target", self.kind in _NEEDS_TARGET and self.target is None),
                ("sql", self.kind == "sqlite" and not self.sql),
            )
            if needed
        ]
        if missing:
            raise ValueError(f"a {self.kind} action needs {', '.join(missing)}")
        if self.content is not None and hashlib.sha256(self.content).hexdigest() != self.content_hash:
            raise ValueError("content_hash is not the hash of content")
        for path in (self.path, None if self.kind == "symlink" else self.target):  # a link may be relative
            if path is not None and not path.is_absolute():
                raise ValueError(f"{path} is not an absolute path")
        return self


class GuardSpec(Model):
    """A profile that must not be in use while the plan is applied (FR-SAFE-03)."""

    agent: AgentId
    profile_id: str
    sessions: list[str] | None = None
    """The sessions of the profile the plan changes. None: any use of the profile stops it, as for settings, MCP servers
    and skills. A list: only a transcript of these sessions that changed a moment ago stops it, and a running agent is
    a note on the plan; an empty list is a plan that only makes new ones."""
    window_seconds: float | None = None
    """A longer wait than the usual `live_window_seconds`, for a plan that replaces a session wholesale. The larger of
    the two counts."""


class LiveStatus(Model):
    """Whether an agent is in use on a profile, and why (FR-SAFE-03)."""

    live: bool
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    """Something that may be in use but is not proof: shown as a caution in the preview, and the user decides."""
    process_check: bool = True
    """False when running processes could not be looked at (inside a container, ADR-16)."""


class SessionCheck(Model):
    """What reading a session back must show after the write."""

    ref: SessionRef
    exists: bool = True
    messages: int | None = None
    block_types: dict[str, int] | None = None
    title: str | None = None


class McpCheck(Model):
    """A server that must be there (or gone) when the profile's config is read back."""

    agent: AgentId
    profile_id: str
    scope: Literal["user", "project", "local"]
    project: Path | None = None
    name: str
    exists: bool = True
    transport: str | None = None
    enabled: bool | None = None
    source: Path | None = None
    """The file that was changed, when another one the agent reads may have a server of this name."""


class VerifySpec(Model):
    """What the adapters re-read after apply (FR-SAFE-05). File hashes are always checked."""

    sessions: list[SessionCheck] = Field(default_factory=list)
    mcp: list[McpCheck] = Field(default_factory=list)
    configs: list[GuardSpec] = Field(default_factory=list)
    """Profiles whose MCP servers and skills must still parse."""


class Gather(Model):
    """A folder the change leaves in use, such as a shared history: what is added to it later is in no snapshot, and
    undo moves it out (SDD 10.4)."""

    folder: Path
    into: Path
    """Where an added file goes, at the same place inside."""
    follow: dict[str, Path] = Field(default_factory=dict)
    """Folders inside `folder` whose added files go elsewhere: the output of a session goes where the session came
    from."""
    keep: list[str] = Field(default_factory=list)
    """What was in the folder before the change, as paths inside it. It stays."""


class PreviewItem(Model):
    """What the plan does to one file, for a person to read before confirming."""

    path: Path
    change: Literal["create", "change", "delete"]
    summary: str
    diff: str | None = None


class WritePlan(Model):
    id: str
    kind: str
    title: str
    actions: list[FileAction]
    guards: list[GuardSpec]
    verify: VerifySpec
    preview: list[PreviewItem]
    warnings: list[str] = Field(default_factory=list)
    """Points to consider in the preview: what is carried over, what is left out, what stays as it is."""
    cautions: list[str] = Field(default_factory=list)
    """The few points that need a look before Apply: an agent that may be using the files, a change that is blocked."""
    next_command: str | None = None
    """The shell command that goes on from here once the plan is applied, for the person to copy."""
    snapshot_bytes: int = 0
    """How much disk space the copy for undo takes, as the guards found it."""
    gather: Gather | None = None
    """What undo does with files added after the change to a folder the change leaves in use."""
    projects: list[Path] = Field(default_factory=list)
    """Project folders the plan may write in, besides profile roots and the data folder."""
    provenance: dict[str, str] = Field(default_factory=dict)
    """Facts that belong with the change once it is applied and that the agent's files cannot hold, such as the
    package an imported session came from. The journal keeps them; they never hold file content."""
    created_at: datetime

    @property
    def expires_at(self) -> datetime:
        return self.created_at + PLAN_LIFETIME

    def expired(self, now: datetime) -> bool:
        return now >= self.expires_at

    def with_warnings(self, *warnings: str) -> "WritePlan":
        """The plan with more warnings, each once: a newer agent version warns and blocks nothing (ADR-15)."""
        added = [w for w in dict.fromkeys(warnings) if w not in self.warnings]
        return self.model_copy(update={"warnings": [*self.warnings, *added]})

    def with_cautions(self, *cautions: str) -> "WritePlan":
        """The plan with more cautions, each once."""
        added = [c for c in dict.fromkeys(cautions) if c not in self.cautions]
        return self.model_copy(update={"cautions": [*self.cautions, *added]})

    def without_content(self) -> "WritePlan":
        """The plan as the journal keeps it, without anything that could be a secret (FR-SAFE-09).

        Files are kept as hashes, SQL as statements without their parameters, and previews without their diffs.
        """
        return self.model_copy(
            update={
                "actions": [
                    action.model_copy(
                        update={"content": None, "sql": action.sql and [(text, ()) for text, _ in action.sql]}
                    )
                    for action in self.actions
                ],
                "preview": [item.model_copy(update={"diff": None}) for item in self.preview],
            }
        )


class Operation(Model):
    """One applied (or attempted) plan, as the history shows it."""

    id: str
    plan: WritePlan
    status: OperationStatus
    snapshot_id: str | None = None
    started_at: datetime
    finished_at: datetime | None = None
    result: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    undo_of: str | None = None
