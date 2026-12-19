"""Skills and MCP servers (SDD 4.2, sections 10.1 and 10.2)."""

import hashlib
import hmac
import json
import math
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlsplit, urlunsplit

from pydantic import Field, SecretStr

from tether.domain.base import Model
from tether.domain.identity import AgentId

MASK = "••••"


def mask_secret(value: str) -> str:
    """How a secret is shown: dots plus the last 4 characters, or only dots when the value is short (FR-MCP-03)."""
    return f"{MASK}{value[-4:]}" if len(value) > 8 else MASK


SECRET_NAME = re.compile(r"(key|token|secret|passw(or)?d|passwd|pwd|auth|cookie|bearer|credential)", re.IGNORECASE)
"""A name (an environment variable, a header, a flag, a query parameter) whose value is a secret."""
_KNOWN_SECRET_SHAPES = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|xox[abprs]-[\w-]{10,}|AKIA[0-9A-Z]{16}"
    r"|AIza[\w-]{30,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{5,})"
)
_TOKEN_LIKE = re.compile(r"[A-Za-z0-9_-]{32,}")


def _entropy(text: str) -> float:
    counts = {ch: text.count(ch) for ch in set(text)}
    return -sum(n / len(text) * math.log2(n / len(text)) for n in counts.values())


def looks_secret(value: str) -> bool:
    """A value that is a secret by its shape: a known key format, or a long random-looking token."""
    if _KNOWN_SECRET_SHAPES.search(value):
        return True
    return bool(
        _TOKEN_LIKE.fullmatch(value)
        and any(c.isdigit() for c in value)
        and any(c.isalpha() for c in value)
        and _entropy(value) >= 3.5
    )


_ASSIGNED = re.compile(
    r"(?i)\b[\w.-]*(?:key|token|secret|passw(?:or)?d|passwd|pwd|bearer|credential)[\w.-]*[\"']?\s*[=:]\s*[\"']?"
    r"([^\s\"'`,;&)]{8,})"
)
_HEX = re.compile(r"[0-9a-fA-F]{32,}")


def find_secret_values(text: str) -> list[str]:
    """The values in a piece of free text that look like secrets, in order, each once: a known key format, a long
    random-looking token, or what follows `NAME=` or `"name":` when the name is secret-like (FR-SHR-07, the rules of
    FR-MCP-03). A commit hash, a UUID and a trace id are not tokens: the agents' records are made of them."""
    found: dict[str, None] = {}
    for match in _KNOWN_SECRET_SHAPES.finditer(text):
        found[match.group(0)] = None
    for match in _ASSIGNED.finditer(text):
        found[match.group(1)] = None
    for match in _TOKEN_LIKE.finditer(text):
        token = match.group(0)
        if not _HEX.fullmatch(token.replace("-", "").replace("_", "")) and looks_secret(token):
            found[token] = None
    return list(found)


def mask_args(args: list[str]) -> list[str]:
    """Command-line arguments with secrets masked: the value after a flag such as `--token`, the value of
    `NAME=value` or `--name=value` when the name is secret-like, and anything that is a secret by its shape."""
    masked: list[str] = []
    hide_next = False
    for arg in args:
        if hide_next:
            masked.append(mask_secret(arg))
            hide_next = False
            continue
        name, sep, value = arg.partition("=")
        if sep and SECRET_NAME.search(name.lstrip("-")) and value:
            masked.append(f"{name}={mask_secret(value)}")
        elif not sep and arg.startswith("-") and SECRET_NAME.search(arg):
            masked.append(arg)
            hide_next = True
        elif looks_secret(arg):
            masked.append(mask_secret(arg))
        else:
            masked.append(_mask_shapes(arg))
    return masked


def _mask_shapes(text: str) -> str:
    return _KNOWN_SECRET_SHAPES.sub(lambda m: mask_secret(m.group(0)), text)


def mask_url(url: str | None) -> str | None:
    """A URL with a password in its address and secret-like query values masked."""
    if not url:
        return url
    try:
        parts = urlsplit(url)
        netloc = parts.netloc
        if parts.password:
            host = netloc.rsplit("@", 1)[1]
            netloc = f"{parts.username or ''}:{mask_secret(parts.password)}@{host}"
        pieces: list[str] = []
        for piece in parts.query.split("&") if parts.query else []:
            name, sep, value = piece.partition("=")
            secret = sep and value and (SECRET_NAME.search(unquote(name)) or looks_secret(unquote(value)))
            pieces.append(f"{name}={mask_secret(unquote(value))}" if secret else piece)
        query = "&".join(pieces)
        return _mask_shapes(urlunsplit((parts.scheme, netloc, parts.path, query, parts.fragment)))
    except ValueError:
        return mask_secret(url)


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
