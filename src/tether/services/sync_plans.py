"""Sync groups (SDD 10.3, FR-SKL-07, FR-MCP-09): what differs from each group's source.

The source wins and nothing is deleted. Every place is read through its adapter when asked, so the answer is what the
files say now. Secrets are not compared, and a place keeps the ones it has."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

from tether.adapters.base import McpWriter, SkillWriter
from tether.adapters.sdk.mcp_write import McpChange, UnsupportedChange
from tether.domain.extensions import MASK, McpEntry, McpServer, Skill, mask_args, mask_url
from tether.domain.identity import AGENT_NAMES, Profile
from tether.domain.sync import CellState, SyncGroup
from tether.services import mcp_plans, skill_plans

if TYPE_CHECKING:
    from tether.services.writes import WriteContext

_MASKED = re.compile(re.escape(MASK) + r"[^\s&=@]*")


@dataclass(frozen=True)
class Place:
    profile_id: str
    agent: str
    here: bool
    """Whether this computer has the profile."""


@dataclass(frozen=True)
class SyncCell:
    state: CellState
    reason: str | None = None


@dataclass(frozen=True)
class GroupDrift:
    group: SyncGroup
    places: list[Place]
    rows: dict[str, dict[str, SyncCell]]
    """Item, then profile id."""

    @property
    def off(self) -> int:
        """How many cells a fix would change."""
        return sum(cell.state in ("missing", "differs") for row in self.rows.values() for cell in row.values())


@dataclass(frozen=True)
class _SkillFix:
    profile: Profile
    name: str
    source: Path
    destination: Path
    unread: list[str]


@dataclass(frozen=True)
class _McpFix:
    profile: Profile
    path: Path
    change: McpChange
    before: McpServer | None


def _agent_of(profile_id: str) -> str:
    return profile_id.partition(":")[0]


def _label(profile_id: str) -> str:
    return AGENT_NAMES.get(_agent_of(profile_id), _agent_of(profile_id))


class _Places:
    """The group's profiles as this computer has them."""

    def __init__(self, context: "WriteContext", group: SyncGroup) -> None:
        known = {profile.id: profile for profile in context.profiles()}
        self.found = {ref: known.get(ref) for ref in group.profiles}
        self.listed = [Place(ref, _agent_of(ref), profile is not None) for ref, profile in self.found.items()]

    def targets(self, source: str) -> Iterator[tuple[str, Profile | None]]:
        return ((ref, profile) for ref, profile in self.found.items() if ref != source)


def _row(places: _Places, source: str, why: str | None) -> dict[str, SyncCell]:
    """The cells of one item before the targets are looked at: all impossible when the source cannot give it."""
    if why is not None:
        return dict.fromkeys(places.found, SyncCell("impossible", why))
    return {source: SyncCell("source")}


def _absent(ref: str) -> SyncCell:
    return SyncCell("impossible", f"{ref} is not on this computer.")


# --- skills ----------------------------------------------------------------------------------------


def _skills_of(context: "WriteContext", profile: Profile | None) -> list[Skill]:
    if profile is None or not context.can(profile.agent, "skills.read"):
        return []
    return context.adapter(profile.agent).list_skills(profile)


def _own_folder(context: "WriteContext", profile: Profile) -> Path | None:
    if not context.can(profile.agent, "skills.write"):
        return None
    return cast(SkillWriter, context.adapter(profile.agent)).skills_dir(profile, "global", None)


def _pick_skill(skills: list[Skill], name: str, own: Path | None) -> Skill | None:
    """The person's skill of that name, the one in the agent's own folder before one it reads from elsewhere."""
    found = [skill for skill in skills if skill.name == name and skill.scope == "global"]
    return min(found, key=lambda skill: (skill.path.parent != own, str(skill.path)), default=None)


def _skill_cell(
    context: "WriteContext", profile: Profile, theirs: list[Skill], source: Skill
) -> tuple[SyncCell, _SkillFix | None]:
    label = AGENT_NAMES.get(profile.agent, profile.agent)
    own = _own_folder(context, profile)
    here = _pick_skill(theirs, source.name, own)
    if here is not None and here.content_hash == source.content_hash:
        return SyncCell("same"), None
    if own is None:
        return SyncCell("impossible", f"{label} skills cannot be changed here."), None
    if not skill_plans.FOLDER.match(source.path.name):
        return SyncCell("impossible", f"Its folder has a name {label} would not accept."), None
    in_own = here is not None and here.path.parent == own
    destination = here.path if here is not None and in_own else own / source.path.name
    if destination.resolve() == source.path.resolve():
        return SyncCell("same"), None
    there = destination.exists() or destination.is_symlink()
    reason = None
    if here is not None and not in_own:
        reason = f"{label} reads another copy from {here.path.parent}; this one goes into its own folder."
    cell = SyncCell("missing" if here is None and not there else "differs", reason)
    writer = cast(SkillWriter, context.adapter(profile.agent))
    unread = skill_plans.unread_fields(source.path, writer)
    return cell, _SkillFix(profile, source.name, source.path, destination, unread)


def _skill_drift(context: "WriteContext", group: SyncGroup) -> tuple[GroupDrift, list[_SkillFix]]:
    places = _Places(context, group)
    listed = {ref: _skills_of(context, profile) for ref, profile in places.found.items()}
    origin = places.found[group.source]
    own = None if origin is None else _own_folder(context, origin)
    rows: dict[str, dict[str, SyncCell]] = {}
    fixes: list[_SkillFix] = []
    for name in group.items:
        source = _pick_skill(listed[group.source], name, own)
        why = None
        if origin is None:
            why = f"The source, {group.source}, is not on this computer."
        elif source is None and any(skill.name == name for skill in listed[group.source]):
            why = f"In {_label(group.source)} it comes with a plugin or is built in, so it cannot be synced."
        elif source is None:
            why = f"{_label(group.source)} does not have it."
        row = _row(places, group.source, why)
        if source is not None and why is None:
            for ref, profile in places.targets(group.source):
                if profile is None:
                    row[ref] = _absent(ref)
                    continue
                row[ref], fix = _skill_cell(context, profile, listed[ref], source)
                if fix is not None:
                    fixes.append(fix)
        rows[name] = {ref: row[ref] for ref in group.profiles}
    return GroupDrift(group, places.listed, rows), fixes


# --- MCP servers -----------------------------------------------------------------------------------


def _blind(text: str) -> str:
    return _MASKED.sub(MASK, text)


def _shown_args(server: McpServer) -> list[str]:
    return [_blind(arg) for arg in mask_args(server.args)]


def _shown_url(server: McpServer) -> str:
    return _blind(mask_url(server.url) or "")


def _shape(server: McpServer) -> tuple[object, ...]:
    """What two places must have in common. Secret values are not part of it: each place has its own."""
    named = (sorted(server.env), sorted(server.headers))
    return (server.transport, server.command, _shown_args(server), _shown_url(server), *named)


def _kept(source: McpServer, here: McpServer | None, same_agent: bool) -> McpServer:
    """The source's server as it goes to a place: with the secrets the place already has."""
    if here is None:
        return source.model_copy(update={"enabled": True, "extra": source.extra if same_agent else {}})
    mine, wanted = _shown_args(here), _shown_args(source)
    args = [
        here.args[i] if i < len(mine) and MASK in wanted[i] and mine[i] == wanted[i] else arg
        for i, arg in enumerate(source.args)
    ]
    return source.model_copy(
        update={
            "args": args,
            "url": here.url if source.url and _shown_url(here) == _shown_url(source) else source.url,
            "env": {key: here.env.get(key, value) for key, value in source.env.items()},
            "headers": {key: here.headers.get(key, value) for key, value in source.headers.items()},
            "enabled": here.enabled,
            "extra": here.extra,
        }
    )


def _servers_of(context: "WriteContext", profile: Profile | None) -> list[McpEntry]:
    if profile is None or not context.can(profile.agent, "mcp.read"):
        return []
    return context.adapter(profile.agent).read_mcp(profile)


def _own_file(context: "WriteContext", profile: Profile, name: str) -> Path | None:
    """The file this agent writes a server of that name into, asked with a change that is not applied."""
    if not context.can(profile.agent, "mcp.write") or not mcp_plans.NAME.match(name):
        return None
    probe = McpServer(name=name, transport="stdio", command="tether-sync-probe")
    try:
        actions = cast(McpWriter, context.adapter(profile.agent)).plan_mcp(
            profile, [McpChange("user", None, name, probe)]
        )
    except UnsupportedChange:
        return None
    return actions[0].path if actions else None


def _pick_server(entries: list[McpEntry], name: str, own: Path | None) -> McpEntry | None:
    found = [entry for entry in entries if entry.server.name == name and entry.scope == "user"]
    return min(found, key=lambda entry: (entry.source != own, str(entry.source)), default=None)


def _server_cell(
    context: "WriteContext", profile: Profile, theirs: list[McpEntry], source: McpEntry
) -> tuple[SyncCell, _McpFix | None]:
    label, name = AGENT_NAMES.get(profile.agent, profile.agent), source.server.name
    own = _own_file(context, profile, name)
    here = _pick_server(theirs, name, own)
    if here is not None and _shape(here.server) == _shape(source.server):
        return SyncCell("same"), None
    if not context.can(profile.agent, "mcp.write"):
        return SyncCell("impossible", f"{label} servers cannot be changed here."), None
    if not mcp_plans.NAME.match(name):
        return SyncCell("impossible", f"It has a name {label} would not accept."), None
    writer = cast(McpWriter, context.adapter(profile.agent))
    if source.server.transport not in writer.mcp_transports:
        kind = "a local server" if source.server.transport == "stdio" else "a remote server"
        return SyncCell("impossible", f"{label} cannot run it: it is {kind} ({source.server.transport})."), None
    wanted = _kept(source.server, here.server if here else None, profile.agent == source.agent)
    in_own = here.source if here is not None and here.source == own else None
    change = McpChange("user", None, name, wanted, source=in_own)
    try:
        actions = writer.plan_mcp(profile, [change])
    except UnsupportedChange as error:
        return SyncCell("impossible", str(error)), None
    if not actions:
        return SyncCell("same"), None
    before = here.server if here else None
    cell = SyncCell("missing" if here is None else "differs")
    return cell, _McpFix(profile, actions[0].path, change, before)


def _mcp_drift(context: "WriteContext", group: SyncGroup) -> tuple[GroupDrift, list[_McpFix]]:
    places = _Places(context, group)
    listed = {ref: _servers_of(context, profile) for ref, profile in places.found.items()}
    origin = places.found[group.source]
    rows: dict[str, dict[str, SyncCell]] = {}
    fixes: list[_McpFix] = []
    for name in group.items:
        own = None if origin is None else _own_file(context, origin, name)
        source = _pick_server(listed[group.source], name, own)
        why = None
        if origin is None:
            why = f"The source, {group.source}, is not on this computer."
        elif source is None and any(entry.server.name.endswith(name) for entry in listed[group.source]):
            why = f"In {_label(group.source)} it is not a server of yours (a plugin's or a project's)."
        elif source is None:
            why = f"{_label(group.source)} does not have it."
        row = _row(places, group.source, why)
        if source is not None and why is None:
            for ref, profile in places.targets(group.source):
                if profile is None:
                    row[ref] = _absent(ref)
                    continue
                row[ref], fix = _server_cell(context, profile, listed[ref], source)
                if fix is not None:
                    fixes.append(fix)
        rows[name] = {ref: row[ref] for ref in group.profiles}
    return GroupDrift(group, places.listed, rows), fixes


# --- drift -------------------------------------------------------------------------------


def drift(context: "WriteContext", group: SyncGroup) -> GroupDrift:
    """Each item in each place: same, differs, missing, or not possible with the reason."""
    found, _ = _skill_drift(context, group) if group.kind == "skills" else _mcp_drift(context, group)
    return found
