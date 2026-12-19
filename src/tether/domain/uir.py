"""UIR 1.0: Tether.ai's neutral session format (SDD section 6).

Every agent's session is read into a UIRSession, and every write is built
from one. Native records ride along (UIRMessage.native, UIRSession.passthrough)
so a session written back to the same agent loses nothing.
"""

from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Final, Literal

from pydantic import Field

from tether.domain.base import Model
from tether.domain.identity import AccountInfo, AgentId, Surface

UIR_VERSION: Final = "1.0"


class RawRecord(Model):
    """A native record kept verbatim (a JSONL line, a database row as a dict, ...)."""

    format: str  # e.g. "claude-jsonl", "codex-rollout", "opencode-row"
    data: dict[str, Any]
    line: int | None = None
    """Its line in the agent's file, when it has one: the order the records are written back in."""


class Usage(Model):
    input_tokens: int | None = None
    output_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    estimated: bool = False  # characters / 4 when the agent recorded nothing


class TextBlock(Model):
    type: Literal["text"] = "text"
    text: str


class ToolCallBlock(Model):
    type: Literal["tool_call"] = "tool_call"
    call_id: str
    name: str
    input: dict[str, Any] = Field(default_factory=dict)


class ThinkingBlock(Model):
    type: Literal["thinking"] = "thinking"
    text: str
    signed: bool = False  # provider-locked (it can't move to another agent)


class ImageBlock(Model):
    type: Literal["image"] = "image"
    media_type: str
    path: str | None = None
    data_b64: str | None = None


class ToolResultBlock(Model):
    type: Literal["tool_result"] = "tool_result"
    call_id: str
    output: str | list["ResultContent"]
    is_error: bool = False


ResultContent = Annotated[TextBlock | ImageBlock, Field(discriminator="type")]
Block = Annotated[
    TextBlock | ToolCallBlock | ToolResultBlock | ThinkingBlock | ImageBlock,
    Field(discriminator="type"),
]


class UIRMessage(Model):
    id: str
    parent_id: str | None = None  # a tree: forks and retries keep their branches
    role: Literal["user", "assistant", "system", "tool"]
    timestamp: datetime | None = None
    model: str | None = None
    surface: Surface | None = None  # where this message was written (FR-SES-18)
    blocks: list[Block] = Field(default_factory=list)
    usage: Usage | None = None
    native: RawRecord | None = None


class UIRSource(Model):
    agent: AgentId
    agent_version: str | None = None
    native_id: str
    paths: list[Path] = Field(default_factory=list)


class DroppedItem(Model):
    message_id: str
    block_type: str
    reason: Literal["provider_only", "unmapped_tool", "unsupported_media", "pruned"]
    action: Literal["removed", "converted_to_text"]


class UIRSession(Model):
    uir_version: Literal["1.0"] = UIR_VERSION
    id: str  # the session key
    source: UIRSource
    title: str | None = None
    cwd: str | None = None
    account: AccountInfo | None = None
    created_at: datetime
    updated_at: datetime
    messages: list[UIRMessage] = Field(default_factory=list)
    passthrough: list[RawRecord] = Field(default_factory=list)
    dropped: list[DroppedItem] = Field(default_factory=list)
