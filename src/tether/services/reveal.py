"""Show one secret of one MCP server in clear (FR-MCP-03).

The index only ever holds masked values, so a reveal goes back to the agent's own config file through its adapter and
returns the one value asked for. Nothing here logs the value.
"""

from typing import Literal

from tether.adapters.registry import Registry

RevealField = Literal["env", "headers", "args", "url"]


class RevealError(LookupError):
    """The server, or the field asked for, is not there any more."""


def reveal(registry: Registry, entry: dict[str, object], field: RevealField, name: str) -> str:
    """`entry` is the server's index row. `name` is the variable or header name, or the argument's position."""
    loaded = registry.get(str(entry["agent"]))
    if loaded is None:
        raise RevealError("The agent's adapter is not loaded.")
    profile = next((p for p in loaded.adapter.detect() if p.id == entry["profile_id"]), None)
    if profile is None:
        raise RevealError("The profile is no longer there.")
    server = next(
        (
            e.server
            for e in loaded.adapter.read_mcp(profile)
            if e.server.name == entry["name"]
            and e.scope == entry["scope"]
            and str(e.source) == entry["source"]
            and (str(e.project) if e.project else None) == entry["project"]
        ),
        None,
    )
    if server is None:
        raise RevealError("The server is no longer in its config file.")
    if field == "url":
        if server.url is None:
            raise RevealError("This server has no URL.")
        return server.url
    if field == "args":
        try:
            return server.args[int(name)]
        except (ValueError, IndexError):
            raise RevealError("There is no such argument.") from None
    values = server.env if field == "env" else server.headers
    if name not in values:
        raise RevealError(f"There is no {field} entry with that name.")
    return values[name].get_secret_value()
