"""Plans that change MCP servers (SDD 8, FR-MCP-04 to 08): edit, copy, delete, switch on or off.

Each builder reads the servers it names through the adapters (the index only holds them masked), asks the adapter
for the file changes, and adds what every plan needs: guards, a preview with a diff in which every secret is masked,
and the check that reads the servers back after the write.
"""

import difflib
import json
import re
import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

from pydantic import SecretStr

from tether.adapters.base import McpWriter
from tether.adapters.sdk.mcp_write import McpChange, UnsupportedChange
from tether.domain.extensions import MASK, McpEntry, McpServer, mask_args, mask_secret, mask_url
from tether.domain.identity import AGENT_NAMES, Profile
from tether.domain.operations import FileAction, GuardSpec, McpCheck, PreviewItem, VerifySpec, WritePlan
from tether.engine.guards import PlanRefused

if TYPE_CHECKING:
    from tether.services.writes import PlanBuilder, WriteContext

NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
Scope = Literal["user", "project", "local"]


def _writer(context: "WriteContext", agent: str) -> McpWriter:
    adapter = context.adapter(agent)
    if not context.can(agent, "mcp.write"):
        raise PlanRefused("UNSUPPORTED", f"{AGENT_NAMES.get(agent, agent)} servers cannot be changed yet.")
    return cast(McpWriter, adapter)


def _keys(params: dict[str, Any]) -> list[str]:
    keys = params.get("keys")
    if not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k for k in keys):
        raise PlanRefused("INVALID_REQUEST", 'Say which servers: {"keys": [<key>, ...]}.')
    return list(dict.fromkeys(keys))


def _entry(context: "WriteContext", key: str) -> tuple[Profile, McpEntry]:
    """The server a key names, read from its config file with its secrets (the index is masked)."""
    with context.services.index() as conn:
        row = conn.execute("SELECT * FROM mcp_entries WHERE key = ?", (key,)).fetchone()
        if row is not None:
            row = _owners(context, conn, row)
    if row is None:
        raise PlanRefused("NOT_FOUND", "There is no MCP server with this key.")
    profile = context.profile(row["profile_id"])
    for entry in context.adapter(row["agent"]).read_mcp(profile):
        if (
            entry.server.name == row["name"]
            and entry.scope == row["scope"]
            and str(entry.source) == row["source"]
            and (str(entry.project) if entry.project else None) == row["project"]
        ):
            return profile, entry
    raise PlanRefused("NOT_FOUND", "The server is no longer in its config file.")


def _owners(context: "WriteContext", conn: sqlite3.Connection, row: sqlite3.Row) -> sqlite3.Row:
    """The same server as the agent its file belongs to lists it. Two agents may read one file (the Cursor CLI reads
    Claude Code's), and only the one whose file it is knows how to change it: the first of `AGENT_NAMES`."""
    same = conn.execute(
        "SELECT * FROM mcp_entries WHERE name = ? AND scope = ? AND source = ? AND project IS ?",
        (row["name"], row["scope"], row["source"], row["project"]),
    ).fetchall()
    order = list(AGENT_NAMES)
    able = [other for other in same if context.can(other["agent"], "mcp.write")]
    return min(able, key=lambda other: order.index(other["agent"]), default=row)


def _own_scope(entry: McpEntry) -> Scope:
    """The scope of a server its agent's config holds. A plugin's server is refused: it is the plugin's to change."""
    if entry.scope == "plugin":
        raise PlanRefused(
            "UNSUPPORTED",
            f"“{entry.server.name}” comes from the {entry.plugin} plugin, whose next update would undo a change made "
            "here. Switch the plugin off in its agent, or copy the server.",
        )
    return entry.scope


def _plain_name(entry: McpEntry) -> str:
    """The server's own name: Claude shows a plugin's server as `plugin:<plugin>:<name>`."""
    return entry.server.name.removeprefix(f"plugin:{entry.plugin}:") if entry.plugin else entry.server.name


def _needs_its_plugin(context: "WriteContext", entry: McpEntry) -> bool:
    """Whether a plugin's server runs from the plugin's own folder, which the next update of the plugin removes."""
    if entry.scope != "plugin":
        return False
    server = entry.server
    values = [server.command or "", *server.args, server.url or "", json.dumps(server.extra, default=str)]
    values += [v.get_secret_value() for v in [*server.env.values(), *server.headers.values()]]
    inside = ["${CLAUDE_PLUGIN_"]
    if entry.place is not None:
        inside += [str(entry.place), context.services.settings.shown(entry.place)]
    relative = any(v.startswith(("./", "../")) for v in [server.command or "", *server.args])
    return relative or any(part in value for part in inside for value in values)


def validate(server: McpServer) -> None:
    """A server the agents would accept: a command for a local one, a web address for a remote one (FR-MCP-04)."""
    if not NAME.match(server.name):
        raise PlanRefused("INVALID_REQUEST", "A server name is letters, digits, `_` and `-`, up to 64 characters.")
    if server.transport == "stdio":
        if not (server.command or "").strip():
            raise PlanRefused("INVALID_REQUEST", "A local server needs a command.")
    elif not re.match(r"^https?://[^\s/]+", server.url or ""):
        raise PlanRefused("INVALID_REQUEST", "A remote server needs an address that starts with http:// or https://.")
    for label, values in (("environment variable", server.env), ("header", server.headers)):
        if any(not name.strip() for name in values):
            raise PlanRefused("INVALID_REQUEST", f"A {label} needs a name.")


def _masked(server: McpServer | None) -> str:
    """The server as text for a diff, every secret masked."""
    if server is None:
        return ""
    shown: dict[str, Any] = {"transport": server.transport, "enabled": server.enabled}
    if server.command is not None:
        shown["command"] = server.command
    if server.args:
        shown["args"] = mask_args(server.args)
    if server.url is not None:
        shown["url"] = mask_url(server.url)
    if server.env:
        shown["env"] = {k: mask_secret(v.get_secret_value()) for k, v in sorted(server.env.items())}
    if server.headers:
        shown["headers"] = {k: mask_secret(v.get_secret_value()) for k, v in sorted(server.headers.items())}
    if server.extra:
        shown["other_keys"] = sorted(server.extra)
    return json.dumps(shown, indent=2, ensure_ascii=False) + "\n"


def diff_of(name: str, before: McpServer | None, after: McpServer | None) -> str:
    lines = difflib.unified_diff(
        _masked(before).splitlines(),
        _masked(after).splitlines(),
        f"{name} (before)",
        f"{name} (after)",
        lineterm="",
        n=2,
    )
    return "\n".join(lines)


def _secret_note(servers: list[McpServer]) -> list[str]:
    if any(s.env or s.headers for s in servers):
        return ["Secret values are written as they are. The preview hides them."]
    return []


def _checks(entry_for: list[tuple[Profile, McpChange]]) -> list[McpCheck]:
    return [
        McpCheck(
            agent=profile.agent,
            profile_id=profile.id,
            scope=change.scope,
            project=change.project,
            name=change.name,
            exists=change.server is not None,
            transport=change.server.transport if change.server else None,
            enabled=change.server.enabled if change.server else None,
            source=change.source,
        )
        for profile, change in entry_for
    ]


def _file_changes(context: "WriteContext", profile: Profile, changes: list[McpChange]) -> list[FileAction]:
    try:
        return _writer(context, profile.agent).plan_mcp(profile, changes)
    except UnsupportedChange as error:
        raise PlanRefused("UNSUPPORTED", str(error)) from error


def assemble(
    kind: str,
    title: str,
    context: "WriteContext",
    by_profile: dict[str, tuple[Profile, list[McpChange]]],
    diffs: dict[Path, list[str]],
    servers: list[McpServer],
    warnings: list[str],
) -> WritePlan:
    actions: list[FileAction] = []
    guards: list[GuardSpec] = []
    checks: list[tuple[Profile, McpChange]] = []
    for profile, changes in by_profile.values():
        actions += _file_changes(context, profile, changes)
        guards.append(GuardSpec(agent=profile.agent, profile_id=profile.id))
        checks += [(profile, c) for c in changes]
    if not actions:
        raise PlanRefused("INVALID_REQUEST", "There is nothing to change.")
    projects = sorted({c.project for _, changes in by_profile.values() for c in changes if c.project is not None})
    preview = [
        PreviewItem(
            path=a.path,
            change="create" if a.kind == "create" else "change",
            summary=title,
            diff="\n\n".join(diffs.get(a.path, [])) or None,
        )
        for a in actions
    ]
    return WritePlan.model_validate(
        {
            "id": "",
            "kind": kind,
            "title": title,
            "actions": actions,
            "guards": guards,
            "verify": VerifySpec(mcp=_checks(checks), configs=guards),
            "preview": preview,
            "warnings": [*warnings, *_secret_note(servers)],
            "projects": projects,
            "created_at": context.services.writes.clock(),
        }
    )


def _source_of(profile: Profile, context: "WriteContext", change: McpChange) -> Path:
    """The file a change lands in, for attaching its diff: the one action whose file holds this scope."""
    return _file_changes(context, profile, [change])[0].path


def _merge(original: McpServer, wanted: dict[str, Any]) -> McpServer:
    """The edited server: values still showing their mask keep the original secret, other keys of the file are kept."""
    name = wanted.get("name", original.name)
    transport = wanted.get("transport", original.transport)

    def secrets(field: str, old: dict[str, SecretStr]) -> dict[str, SecretStr]:
        given = wanted.get(field, {name_: v.get_secret_value() for name_, v in old.items()})
        if not isinstance(given, dict):
            raise PlanRefused("INVALID_REQUEST", f"`{field}` is a table of names and values.")
        kept: dict[str, SecretStr] = {}
        for key, value in given.items():
            current = old.get(str(key))
            same = current is not None and value in (MASK, mask_secret(current.get_secret_value()))
            kept[str(key)] = current if same and current is not None else SecretStr(str(value))
        return kept

    args = wanted.get("args", original.args)
    if not isinstance(args, list):
        raise PlanRefused("INVALID_REQUEST", "`args` is a list.")
    shown = mask_args(original.args)
    args = [
        original.args[i] if i < len(shown) and a == shown[i] and a != original.args[i] else str(a)
        for i, a in enumerate(args)
    ]
    return McpServer(
        name=name,
        transport=transport,
        command=wanted.get("command", original.command),
        args=args,
        env=secrets("env", original.env),
        url=wanted.get("url", original.url),
        headers=secrets("headers", original.headers),
        enabled=bool(wanted.get("enabled", original.enabled)),
        extra=original.extra,
    )


def plan_edit(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    """Change one server in the file it is in (FR-MCP-04)."""
    key = params.get("key")
    wanted = params.get("server")
    if not isinstance(key, str) or not isinstance(wanted, dict):
        raise PlanRefused("INVALID_REQUEST", 'Say which server and what it becomes: {"key": ..., "server": {...}}.')
    profile, entry = _entry(context, key)
    scope = _own_scope(entry)
    if wanted.get("transport") not in (None, "stdio", "http", "sse"):
        raise PlanRefused("INVALID_REQUEST", "The transport is stdio, http or sse.")
    server = _merge(entry.server, wanted)
    validate(server)
    writer = _writer(context, profile.agent)
    if server.transport not in writer.mcp_transports:
        raise PlanRefused("UNSUPPORTED", f"{AGENT_NAMES[profile.agent]} cannot run a {server.transport} server.")
    changes = []
    if server.name != entry.server.name:
        changes.append(McpChange(scope, entry.project, entry.server.name, None, entry.source))
    changes.append(McpChange(scope, entry.project, server.name, server, entry.source))
    diffs = {entry.source: [diff_of(server.name, entry.server, server)]}
    return assemble(
        "mcp_edit",
        f"Edit “{entry.server.name}” in {AGENT_NAMES.get(profile.agent, profile.agent)}",
        context,
        {profile.id: (profile, changes)},
        diffs,
        [server],
        [],
    )


def plan_delete(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    """Take servers out of the config files that hold them (FR-MCP-08)."""
    by_profile: dict[str, tuple[Profile, list[McpChange]]] = {}
    diffs: dict[Path, list[str]] = {}
    servers: list[McpServer] = []
    names = []
    for key in _keys(params):
        profile, entry = _entry(context, key)
        by_profile.setdefault(profile.id, (profile, []))[1].append(
            McpChange(_own_scope(entry), entry.project, entry.server.name, None, entry.source)
        )
        diffs.setdefault(entry.source, []).append(diff_of(entry.server.name, entry.server, None))
        names.append(f"{entry.server.name} ({AGENT_NAMES.get(profile.agent, profile.agent)})")
        servers.append(entry.server)
    return assemble("mcp_delete", f"Delete {', '.join(names)}", context, by_profile, diffs, [], [])


def plan_enable(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    """Switch servers on or off without deleting them (FR-MCP-08)."""
    enabled = params.get("enabled")
    if not isinstance(enabled, bool):
        raise PlanRefused("INVALID_REQUEST", "`enabled` is true or false.")
    by_profile: dict[str, tuple[Profile, list[McpChange]]] = {}
    diffs: dict[Path, list[str]] = {}
    names = []
    for key in _keys(params):
        profile, entry = _entry(context, key)
        server = entry.server.model_copy(update={"enabled": enabled})
        by_profile.setdefault(profile.id, (profile, []))[1].append(
            McpChange(_own_scope(entry), entry.project, server.name, server, entry.source)
        )
        diffs.setdefault(entry.source, []).append(diff_of(server.name, entry.server, server))
        names.append(server.name)
    verb = "Switch on" if enabled else "Switch off"
    return assemble("mcp_enable", f"{verb} {', '.join(names)}", context, by_profile, diffs, [], [])


def _in_its_own_file(writer: McpWriter, profile: Profile, removal: McpChange) -> bool:
    """Whether a server is in a file the agent's writer changes: then there is something to remove."""
    try:
        return bool(writer.plan_mcp(profile, [removal]))
    except UnsupportedChange:
        return True  # it cannot say, so it is taken to be there


def _targets(context: "WriteContext", params: dict[str, Any]) -> list[tuple[Profile, Scope, Path | None]]:
    raw = params.get("targets")
    if not isinstance(raw, list) or not raw:
        raise PlanRefused("INVALID_REQUEST", 'Say where to copy to: {"targets": [{"profile_id": ..., "scope": ...}]}.')
    found: list[tuple[Profile, Scope, Path | None]] = []
    for item in raw:
        if not isinstance(item, dict) or item.get("scope", "user") not in {"user", "project", "local"}:
            raise PlanRefused("INVALID_REQUEST", "Each target has a profile_id and a scope: user, project or local.")
        scope = cast(Scope, item.get("scope", "user"))
        project = Path(item["project"]) if item.get("project") else None
        if scope != "user" and (project is None or not project.is_absolute()):
            raise PlanRefused("INVALID_REQUEST", "A project or local target needs the project's folder.")
        found.append((context.profile(str(item.get("profile_id"))), scope, project))
    return found


def plan_copy(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    """Copy servers to other agents, converted to each target's format. A server the target cannot run is left out and
    named in the plan (FR-MCP-05, FR-MCP-06)."""
    sources = [_entry(context, key) for key in _keys(params)]
    targets = _targets(context, params)
    overwrite = params.get("overwrite") is True
    by_profile: dict[str, tuple[Profile, list[McpChange]]] = {}
    diffs: dict[Path, list[str]] = {}
    warnings: list[str] = []
    copied: list[McpServer] = []
    for target, scope, project in targets:
        writer = _writer(context, target.agent)
        existing = {(e.server.name, e.scope, e.project): e for e in context.adapter(target.agent).read_mcp(target)}
        for _, source in sources:
            server = source.server.model_copy(
                update={
                    "name": _plain_name(source),
                    "extra": source.server.extra if target.agent == source.agent else {},
                    "enabled": True,
                }
            )
            where = f"{AGENT_NAMES.get(target.agent, target.agent)}"
            if _needs_its_plugin(context, source):
                warnings.append(f"“{server.name}” runs from its plugin's own folder, so it was not copied.")
                continue
            if server.transport not in writer.mcp_transports:
                kind = "a remote server" if server.transport != "stdio" else "a local server"
                warnings.append(
                    f"“{server.name}” is {kind} ({server.transport}); {where} cannot run it, so it was not copied."
                )
                continue
            if not NAME.match(server.name):
                warnings.append(f"“{server.name}” has a name {where} would not accept, so it was not copied.")
                continue
            found = existing.get((server.name, scope, project))
            if found is not None and not _in_its_own_file(writer, target, McpChange(scope, project, server.name, None)):
                found = None  # it only reads it, from another agent's file
            if found is not None:
                if found.spec_hash == source.spec_hash:
                    warnings.append(f"“{server.name}” is already in {where}.")
                    continue
                if not overwrite:
                    warnings.append(f"“{server.name}” is already in {where} with other settings (use overwrite).")
                    continue
            change = McpChange(scope, project, server.name, server)
            by_profile.setdefault(target.id, (target, []))[1].append(change)
            copied.append(server)
            diffs.setdefault(_source_of(target, context, change), []).append(
                diff_of(server.name, found.server if found else None, server)
            )
    if not by_profile:
        raise PlanRefused("UNSUPPORTED", " ".join(warnings) or "Nothing could be copied.")
    names = ", ".join(sorted({s.name for s in copied}))
    return assemble("mcp_copy", f"Copy {names}", context, by_profile, diffs, copied, warnings)


def register(builders: "dict[str, PlanBuilder]") -> None:
    builders.update(
        {"mcp_edit": plan_edit, "mcp_delete": plan_delete, "mcp_enable": plan_enable, "mcp_copy": plan_copy}
    )
