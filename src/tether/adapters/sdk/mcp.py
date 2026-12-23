"""Build MCP entries from the server definitions of one config file (SDD 10.2)."""

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import SecretStr

from tether.domain.extensions import McpEntry, McpServer, mcp_spec_hash
from tether.domain.identity import AgentId


def secrets(raw: object) -> dict[str, SecretStr]:
    """An environment or header table with every value held as a secret."""
    return {str(k): SecretStr(str(v)) for k, v in raw.items()} if isinstance(raw, dict) else {}


def entries(
    agent: AgentId,
    profile_id: str,
    scope: Literal["user", "project", "local", "plugin"],
    source: Path,
    servers: object,
    key: bytes,
    parse: Callable[[str, object], McpServer | None],
    *,
    project: Path | None = None,
    plugin: str | None = None,
    place: Path | None = None,
) -> list[McpEntry]:
    """One entry per definition in `servers` that `parse` recognises as a server."""
    found: list[McpEntry] = []
    for name, raw in servers.items() if isinstance(servers, dict) else []:
        server = parse(str(name), raw)
        if server is not None:
            found.append(
                McpEntry(
                    agent=agent,
                    profile_id=profile_id,
                    scope=scope,
                    source=source,
                    project=project,
                    plugin=plugin,
                    place=place,
                    server=server,
                    spec_hash=mcp_spec_hash(server, key),
                )
            )
    return found
