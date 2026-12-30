"""A sync group keeps chosen skills, or chosen MCP servers, the same in several places (SDD 10.3)."""

from typing import Literal, Self

from pydantic import Field, field_validator, model_validator

from tether.domain.base import Model

SyncKind = Literal["skills", "mcp"]
CellState = Literal["source", "same", "differs", "missing", "impossible"]

ITEMS_KEY: dict[SyncKind, str] = {"skills": "skills", "mcp": "servers"}
"""What a group's items are called in `config.toml`."""


class SyncGroup(Model):
    kind: SyncKind
    name: str
    items: list[str] = Field(min_length=1)
    """Skill names or MCP server names, as the screens show them."""
    profiles: list[str] = Field(min_length=2)
    """Profile ids, such as `claude:~/.claude`."""
    source: str
    """The profile that holds the truth: the others are made like it, never the other way round."""

    @field_validator("name")
    @classmethod
    def _a_name(cls, value: str) -> str:
        name = value.strip()
        if not name or len(name) > 64 or not name.isprintable() or "/" in name or name in (".", ".."):
            raise ValueError("a group needs a name of 1 to 64 printable characters, without “/”")
        return name

    @field_validator("items", "profiles")
    @classmethod
    def _each_once(cls, value: list[str]) -> list[str]:
        if any(not entry.strip() for entry in value):
            raise ValueError("an entry is empty")
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def _places(self) -> Self:
        if len(self.profiles) < 2:
            raise ValueError("a group needs two places or more")
        if self.source not in self.profiles:
            raise ValueError("the source must be one of the group's profiles")
        return self
