"""Skills and MCP servers (SDD 4.2, sections 10.1 and 10.2)."""

import hashlib
import hmac
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr

from tether.domain.base import Model
from tether.domain.identity import AgentId

MASK = "••••"


def mask_secret(value: str) -> str:
    """How a secret is shown: dots plus the last 4 characters, or only dots when the value is short (FR-MCP-03)."""
    return f"{MASK}{value[-4:]}" if len(value) > 8 else MASK


class Skill(Model):
    """A skill folder (SKILL.md and its files) as found in one agent."""

    agent: AgentId
    profile_id: str
    scope: Literal["global", "project"]
    project: Path | None = None
    name: str
    description: str | None = None
    path: Path
    content_hash: str
    frontmatter: dict[str, Any] = Field(default_factory=dict)


def skill_content_hash(files: Iterable[tuple[str, bytes]]) -> str:
    """sha256 over the skill's files, sorted by relative path: equal hashes mean identical skills."""
    digest = hashlib.sha256()
    for relpath, data in sorted(files):
        digest.update(relpath.encode() + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest()


class McpServer(Model):
    """One MCP server definition, in a neutral shape. Secret values stay SecretStr and never print."""

    name: str
    transport: Literal["stdio", "http", "sse"]
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env: dict[str, SecretStr] = Field(default_factory=dict)
    url: str | None = None
    headers: dict[str, SecretStr] = Field(default_factory=dict)
    enabled: bool = True
    extra: dict[str, Any] = Field(default_factory=dict)
    """Agent-specific keys, kept so a rewrite does not lose them."""


def mcp_spec_hash(server: McpServer, key: bytes) -> str:
    """Keyed hash of a server's full definition, secrets included, to tell "same" from "differs" across agents.

    It is an HMAC with a per-install key so the hash can't be used to guess a secret value.
    """
    spec = server.model_dump(mode="python", exclude={"name"})
    spec["env"] = {k: v.get_secret_value() for k, v in server.env.items()}
    spec["headers"] = {k: v.get_secret_value() for k, v in server.headers.items()}
    canonical = json.dumps(spec, sort_keys=True, separators=(",", ":"), default=str)
    return hmac.new(key, canonical.encode(), hashlib.sha256).hexdigest()


class McpEntry(Model):
    """A server as found in one config file of one agent."""

    agent: AgentId
    profile_id: str
    scope: Literal["user", "project", "local"]
    source: Path
    project: Path | None = None
    """The project folder for project and local scope entries."""
    server: McpServer
    spec_hash: str
