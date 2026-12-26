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
    r"(?i)\b([\w.-]*(?:key|token|secret|passw(?:or)?d|passwd|pwd|bearer|credential)[\w.-]*)[\"']?\s*[=:]\s*[\"']?"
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
        name, value = match.group(1), match.group(2)
        stripped = value.rstrip("}]>:")
        if name.lower().endswith("tokens") and stripped.isdigit():
            continue  # `"total_tokens": 12973}}` is a count in a record
        if stripped != value and len(stripped) < 8:
            continue  # `token: string]:` is a type in a note, not a value
        found[value] = None
        if stripped != value:
            found[stripped] = None  # the value without a closing bracket after it, so hiding it covers both
    for match in _TOKEN_LIKE.finditer(text):
        token = match.group(0)
        if (
            not _HEX.fullmatch(token.replace("-", "").replace("_", ""))
            and not _is_identifier(token)
            and looks_secret(token)
        ):
            found[token] = None
    return list(found)


_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_STRUCTURAL = re.compile(rf"{_UUID}|[0-9a-f]{{2}}-[0-9a-f]{{32}}-[0-9a-f]{{16}}-[0-9a-f]{{2}}")
"""A UUID, or a W3C trace parent: the ids the agents' records link their messages with."""
_ID_PREFIXES = (
    *("msg", "resp", "retained", "at", "call", "toolu", "req", "rs", "fc", "item", "thread", "run"),
    *("ctc", "ctco"),
)
_PREFIXED_ID = re.compile(rf"(?:{'|'.join(_ID_PREFIXES)})_(?:{_UUID}|[0-9a-f]{{32,}})|exec-{_UUID}")
"""`msg_` or `retained_` and then a UUID or a hash, as Codex and the API write their ids. A Codex tool call is `ctc_`,
its output `ctco_`, and the command it ran `exec-` and a UUID."""
_PLAIN_SEGMENT = re.compile(r"[a-z]+[0-9]{0,2}|[0-9]{1,13}")
_CAMEL_NAME = re.compile(r"[a-z]+(?:[A-Z][a-z]+|[0-9]{1,2}[a-z](?=[A-Z]))+")
_CAMEL_WORD = re.compile(r"[A-Z][a-z]{2,}")


def _is_identifier(token: str) -> bool:
    """A name or id the agents write rather than a random token: a UUID or trace parent, an id with a prefix they use
    (`msg_01…`), a name made only of lower-case words and short numbers (a tool, a folder, a flag), or a field such as
    `cacheCreationInputTokens` made only of capitalised words. A random token has none of these shapes except by
    chance, and a value written after a secret-like name is found by its name, whatever it looks like."""
    if _STRUCTURAL.fullmatch(token) or _PREFIXED_ID.fullmatch(token):
        return True
    segments = [part for part in re.split(r"[-_]+", token) if part]
    if len(segments) > 1 and all(_PLAIN_SEGMENT.fullmatch(part) for part in segments):
        return any(len(part) >= 3 and part.isalpha() for part in segments)
    return bool(_CAMEL_NAME.fullmatch(token)) and len(_CAMEL_WORD.findall(token)) >= 3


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


SkillScope = Literal["global", "project", "plugin", "system"]


class Skill(Model):
    """A skill folder (SKILL.md and its files) as found in one agent. One that a plugin brings (`plugin`) or that the
    agent has built in (`system`) is view-only."""

    agent: AgentId
    profile_id: str
    scope: SkillScope
    project: Path | None = None
    name: str
    description: str | None = None
    path: Path
    content_hash: str
    frontmatter: dict[str, Any] = Field(default_factory=dict)
    plugin: str | None = None
    place: Path | None = None
    """For a plugin's skill: the plugin, and the folder that its column stands for."""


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
    """A server as found in one config file of one agent, or in a file of one of its plugins."""

    agent: AgentId
    profile_id: str
    scope: Literal["user", "project", "local", "plugin"]
    source: Path
    project: Path | None = None
    """The project folder for project and local scope entries, and for a plugin installed in one project."""
    plugin: str | None = None
    """The plugin that brings the server (scope `plugin`). Its next update replaces its files, so they are only read."""
    place: Path | None = None
    """The folder this plugin and others are in, which is one column of the matrix. Any other server's is its source."""
    server: McpServer
    spec_hash: str
