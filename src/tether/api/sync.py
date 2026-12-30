"""Sync groups (SDD 10.3, 11.3): the groups of one kind with their drift, and saving or removing one in `config.toml`.

Fixing drift is a plan like any other change (`POST /api/plans/skill_sync` or `mcp_sync`). Saving a group changes no
agent file, so only read-only mode stops it."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ValidationError

from tether.api.deps import ServicesDep
from tether.api.errors import ApiError
from tether.api.readonly import not_read_only
from tether.domain.identity import AGENT_NAMES
from tether.domain.sync import CellState, SyncGroup, SyncKind
from tether.infra import sync_store
from tether.services import sync_plans
from tether.services.container import Services
from tether.services.writes import WriteContext

router = APIRouter(tags=["sync"])
changes = APIRouter(tags=["sync"], dependencies=[Depends(not_read_only)])


class PlaceOut(BaseModel):
    profile_id: str
    agent: str
    agent_name: str
    path: str
    items: list[str]
    """What it can give as the source of a group."""


class SyncCellOut(BaseModel):
    state: CellState
    reason: str | None


class SyncRowOut(BaseModel):
    item: str
    cells: dict[str, SyncCellOut]
    """By profile id."""


class GroupOut(BaseModel):
    name: str
    source: str
    profiles: list[str]
    items: list[str]
    off: int
    """How many cells a fix would change."""
    rows: list[SyncRowOut]


class SyncOut(BaseModel):
    places: list[PlaceOut]
    groups: list[GroupOut]


class GroupIn(BaseModel):
    items: list[str]
    profiles: list[str]
    source: str


def _groups(services: Services, kind: SyncKind) -> list[SyncGroup]:
    try:
        return [group for group in sync_store.load(services.data.config_file) if group.kind == kind]
    except sync_store.SyncConfigError as error:
        raise ApiError("INVALID_REQUEST", str(error)) from error


def _group_out(found: sync_plans.GroupDrift) -> GroupOut:
    return GroupOut(
        name=found.group.name,
        source=found.group.source,
        profiles=found.group.profiles,
        items=found.group.items,
        off=found.off,
        rows=[
            SyncRowOut(item=item, cells={ref: SyncCellOut(state=c.state, reason=c.reason) for ref, c in row.items()})
            for item, row in found.rows.items()
        ],
    )


@router.get("/sync")
def sync_groups(kind: Literal["skills", "mcp"], services: ServicesDep) -> SyncOut:
    context = WriteContext(services)
    groups = _groups(services, kind)
    return SyncOut(
        places=[
            PlaceOut(
                profile_id=place.profile_id,
                agent=place.agent,
                agent_name=AGENT_NAMES.get(place.agent, place.agent),
                path=services.settings.shown(place.root),
                items=place.items,
            )
            for place in sync_plans.candidates(context, kind)
        ],
        groups=[_group_out(sync_plans.drift(context, group)) for group in groups],
    )


@changes.put("/sync/{kind}/{name}")
def save_group(kind: Literal["skills", "mcp"], name: str, body: GroupIn, services: ServicesDep) -> GroupOut:
    try:
        group = SyncGroup(kind=kind, name=name, items=body.items, profiles=body.profiles, source=body.source)
    except ValidationError as error:
        said = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'group'}: {e['msg']}" for e in error.errors())
        raise ApiError("INVALID_REQUEST", said) from error
    _groups(services, kind)  # a broken file is said before anything is read from the agents
    found = sync_plans.drift(WriteContext(services), group)
    for row in found.rows.values():
        if row[group.source].state == "impossible":
            raise ApiError("INVALID_REQUEST", row[group.source].reason or "The source cannot give it.")
    sync_store.save(services.data.config_file, group)
    return _group_out(found)


@changes.delete("/sync/{kind}/{name}", status_code=204)
def remove_group(kind: Literal["skills", "mcp"], name: str, services: ServicesDep) -> None:
    _groups(services, kind)
    if not sync_store.remove(services.data.config_file, kind, name):
        raise ApiError("NOT_FOUND", f"There is no group called {name!r}.")
