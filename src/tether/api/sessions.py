"""Session routes (SDD 11.3): the list, one session, its messages and its export."""

from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from tether.api.deps import IndexDep, ServicesDep
from tether.api.errors import ApiError
from tether.domain.identity import AGENT_NAMES
from tether.domain.uir import Block, ImageBlock, UIRMessage, UIRSession, Usage
from tether.domain.uir_rules import active_path
from tether.index import listing
from tether.index.listing import PAGE_SIZE, BadCursor, Listed, SortKey
from tether.index.query import Query as SearchQuery
from tether.services import export
from tether.services.container import Services
from tether.services.in_use import is_in_use, keys_in_use
from tether.services.reader import SessionUnreadable
from tether.services.session_plans import MOST_AT_ONCE

router = APIRouter(tags=["sessions"])
CHUNK = 256 * 1024


class SessionSummary(BaseModel):
    """One row of the session list."""

    key: str
    agent: str
    agent_name: str
    profile_id: str
    account_email: str | None
    account_name: str | None
    title: str | None
    preview: str | None
    """The latest message, from the person or the agent, on one line and at most 160 characters."""
    cwd: str | None
    created_at: datetime
    updated_at: datetime
    message_count: int
    size_bytes: int
    est_tokens: int | None
    models: list[str]
    surfaces: list[str]
    started_in: str
    archived: bool
    listed_in: list[str]
    history_profiles: list[str]
    """The profiles that share the history this session is in; empty when it is not shared."""
    live: bool
    """In use: its file changed in the last 20 seconds, looked at when this is asked for."""
    shared_by: str | None = None
    shared_at: datetime | None = None
    """Who shared the session with this person and when, when it was added from a package (FR-SHR-06)."""


class SessionPage(BaseModel):
    items: list[SessionSummary]
    next_cursor: str | None
    """Pass it back as `cursor` to get the next page; null on the last page."""
    total: int
    """How many sessions match the filters, over all pages."""


class SourceFile(BaseModel):
    role: Literal["transcript", "pointer", "index-row", "tombstone", "earlier"]
    path: Path


class SessionDetail(SessionSummary):
    resume_command: str | None
    sources: list[SourceFile]
    changes: list[str]
    """What can be done to this session in its agent: `delete`, `rename`, `edit`, `fork`. Empty for an agent that
    Tether.ai can only read."""
    read_only_why: str | None = None
    """Why nothing can be changed, when the agent says more than that it is only read."""


def summary_of(item: Listed) -> SessionSummary:
    meta = item.meta
    return SessionSummary(
        key=meta.key,
        agent=meta.ref.agent,
        agent_name=AGENT_NAMES.get(meta.ref.agent, meta.ref.agent),
        profile_id=meta.ref.profile_id,
        account_email=item.account_email,
        account_name=item.account_name,
        title=meta.title,
        preview=item.preview,
        cwd=str(meta.cwd) if meta.cwd else None,
        created_at=meta.created_at,
        updated_at=meta.updated_at,
        message_count=meta.message_count,
        size_bytes=meta.size_bytes,
        est_tokens=item.est_tokens,
        models=meta.models,
        surfaces=meta.surfaces,
        started_in=meta.started_in,
        archived=meta.archived,
        listed_in=meta.listed_in,
        history_profiles=meta.history_profiles,
        live=is_in_use(meta),
        shared_by=item.shared_by,
        shared_at=datetime.fromisoformat(item.shared_at) if item.shared_at else None,
    )


def session_filters(
    agent: Annotated[list[str] | None, Query(description="Only these agents; repeat for several")] = None,
    account: Annotated[list[str] | None, Query(description="Account e-mail, name, label or id contains")] = None,
    project: Annotated[list[str] | None, Query(description="Project folder contains")] = None,
    model: Annotated[list[str] | None, Query(description="A model used in the session contains")] = None,
    after: Annotated[date | None, Query(description="Last active on or after this day")] = None,
    before: Annotated[date | None, Query(description="Last active on or before this day")] = None,
    shared: Annotated[bool, Query(description="Only sessions added from a package someone shared")] = False,
) -> listing.Filters:
    """The filters of the session list, as the list and the values each filter offers both take them."""
    query = SearchQuery(
        agents=tuple(a.lower() for a in agent or ()),
        accounts=tuple(account or ()),
        projects=tuple(project or ()),
        after=after,
    )
    return listing.Filters(query=query, models=tuple(model or ()), before=before, shared=shared)


FiltersDep = Annotated[listing.Filters, Depends(session_filters)]


@router.get("/sessions")
def list_sessions(
    conn: IndexDep,
    filters: FiltersDep,
    archived: Annotated[bool, Query(description="Also the sessions archived in their agent")] = False,
    sort: SortKey = "updated",
    order: Literal["asc", "desc"] = "desc",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=PAGE_SIZE)] = PAGE_SIZE,
) -> SessionPage:
    try:
        page = listing.list_sessions(
            conn,
            filters.query,
            models=filters.models,
            before=filters.before,
            shared=filters.shared,
            archived=archived,
            sort=sort,
            descending=order == "desc",
            cursor=cursor,
            limit=limit,
        )
    except BadCursor as exc:
        raise ApiError("INVALID_REQUEST", str(exc)) from None
    return SessionPage(items=[summary_of(i) for i in page.items], next_cursor=page.next_cursor, total=page.total)


class FacetValue(BaseModel):
    value: str
    """What to pass as the filter."""
    count: int
    name: str | None = None
    """How to show it, when that differs from the value (an agent's id and its name)."""


class FacetsBody(BaseModel):
    """What each filter of the session list can be, with counts over the sessions the other filters leave (the
    commonest values of each)."""

    agents: list[FacetValue]
    accounts: list[FacetValue]
    projects: list[FacetValue]
    models: list[FacetValue]
    newest: datetime | None
    """When the newest session was last active, whatever period is chosen; null when no session matches."""
    shared: int
    """How many sessions were added from a package someone shared."""


@router.get("/sessions/facets")
def session_facets(conn: IndexDep, filters: FiltersDep) -> FacetsBody:
    """The values each filter offers. It takes the list's own filters: each is counted without itself."""
    found = listing.facets(conn, filters)

    def values(items: list[listing.Facet], *, names: dict[str, str] | None = None) -> list[FacetValue]:
        return [FacetValue(value=i.value, count=i.count, name=(names or {}).get(i.value) or i.name) for i in items]

    return FacetsBody(
        agents=values(found.agents, names=AGENT_NAMES),
        accounts=values(found.accounts),
        projects=values(found.projects),
        models=values(found.models),
        newest=datetime.fromisoformat(found.newest) if found.newest else None,
        shared=found.shared,
    )


class InUse(BaseModel):
    keys: list[str]


@router.get("/sessions/in-use")
def sessions_in_use(conn: IndexDep) -> InUse:
    """The sessions whose file changed in the last 20 seconds. Quick, so a screen can ask every few seconds."""
    return InUse(keys=keys_in_use(conn))


def detail_of(item: Listed, services: Services) -> SessionDetail:
    """One session with the command that resumes it and the files it lives in, for the API and for `tether show`."""
    meta = item.meta
    resume: str | None = None
    loaded = services.registry.get(meta.ref.agent)
    if loaded is not None:
        try:
            resume = loaded.adapter.resume_command(meta.ref)
        except Exception:  # an adapter that cannot say is not an error for the viewer
            resume = None
    return SessionDetail(
        **summary_of(item).model_dump(),
        resume_command=services.settings.shown_text(resume) if resume else None,
        sources=[SourceFile(role=s.role, path=Path(services.settings.shown(s.path))) for s in meta.sources],
        changes=services.registry.session_changes(meta.ref.agent),
        read_only_why=services.registry.read_only_why(meta.ref.agent),
    )


@router.get("/sessions/{key}")
def get_session(key: str, conn: IndexDep, services: ServicesDep) -> SessionDetail:
    item = listing.get_listed(conn, key)
    if item is None:
        raise ApiError("NOT_FOUND", "There is no session with this key.")
    return detail_of(item, services)


MESSAGE_PAGE = 200


class MessageOut(BaseModel):
    """One message of the active path, as the viewer draws it. The agent's own raw record is never sent."""

    id: str
    parent_id: str | None
    role: Literal["user", "assistant", "system", "tool"]
    timestamp: datetime | None
    model: str | None
    surface: str | None
    blocks: list[Block]
    usage: Usage | None
    other_branches: int
    """How many other branches leave the same parent: the viewer shows a "N other branches" marker."""


class MessagePage(BaseModel):
    items: list[MessageOut]
    total: int
    """Messages on the active path, over all pages."""
    offset: int
    next_offset: int | None
    prev_offset: int | None
    focus: str | None
    """With `around`, the id of the message the page was cut around, so the screen can scroll to it."""


def sibling_counts(session: UIRSession) -> dict[str | None, int]:
    """How many messages share each parent, over the whole tree (forks included)."""
    counts: dict[str | None, int] = {}
    for message in session.messages:
        counts[message.parent_id] = counts.get(message.parent_id, 0) + 1
    return counts


def message_out(message: UIRMessage, siblings: dict[str | None, int]) -> MessageOut:
    blocks = [b.model_copy(update={"data_b64": None}) if isinstance(b, ImageBlock) else b for b in message.blocks]
    return MessageOut(
        id=message.id,
        parent_id=message.parent_id,
        role=message.role,
        timestamp=message.timestamp,
        model=message.model,
        surface=message.surface,
        blocks=blocks,
        usage=message.usage,
        other_branches=max(0, siblings.get(message.parent_id, 1) - 1),
    )


@router.get("/sessions/{key}/messages")
def get_messages(
    key: str,
    conn: IndexDep,
    services: ServicesDep,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=MESSAGE_PAGE)] = MESSAGE_PAGE,
    around: Annotated[str | None, Query(description="Return the page that holds this message id")] = None,
) -> MessagePage:
    item = listing.get_listed(conn, key)
    if item is None:
        raise ApiError("NOT_FOUND", "There is no session with this key.")
    try:
        session = services.reader.read(item.meta)
    except SessionUnreadable as exc:
        raise ApiError("SESSION_UNREADABLE", str(exc)) from None
    path = active_path(session)
    focus: str | None = None
    if around is not None:
        index = next((i for i, m in enumerate(path) if m.id == around), None)
        if index is None:
            raise ApiError("NOT_FOUND", "That message is not on the session's active path.")
        offset, focus = index // limit * limit, around
    siblings = sibling_counts(session)
    chunk = path[offset : offset + limit]
    end = offset + len(chunk)
    return MessagePage(
        items=[message_out(m, siblings) for m in chunk],
        total=len(path),
        offset=offset,
        next_offset=end if end < len(path) else None,
        prev_offset=max(0, offset - limit) if offset > 0 else None,
        focus=focus,
    )


@router.get(
    "/sessions/{key}/export",
    response_class=Response,
    responses={200: {"content": {"text/markdown": {}, "application/json": {}}}},
)
def export_session(key: str, conn: IndexDep, services: ServicesDep, format: Literal["md", "uir"] = "md") -> Response:
    """Download a session: `md` is the readable Markdown of the active path, `uir` the whole session as UIR JSON."""
    item = listing.get_listed(conn, key)
    if item is None:
        raise ApiError("NOT_FOUND", "There is no session with this key.")
    try:
        session = services.reader.read(item.meta)
    except SessionUnreadable as exc:
        raise ApiError("SESSION_UNREADABLE", str(exc)) from None
    media = "text/markdown; charset=utf-8" if format == "md" else "application/json"
    name = export.file_name(export.titled(session, item.meta.title), key, export.EXTENSIONS[format])
    return Response(
        export.written(session, item.meta.title, format),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


class ExportIn(BaseModel):
    sessions: list[str] = Field(min_length=1, max_length=MOST_AT_ONCE)
    format: Literal["md", "uir"] = "md"


@router.post("/sessions/export", response_class=Response, responses={200: {"content": {"application/zip": {}}}})
def export_sessions(body: ExportIn, conn: IndexDep, services: ServicesDep) -> StreamingResponse:
    """Download several sessions as a zip with one file for each. Nothing is changed. A session that cannot be read is
    named in a file of the zip."""
    found = [listing.get_listed(conn, key) for key in dict.fromkeys(body.sessions)]
    metas = [item.meta for item in found if item is not None]
    if len(metas) < len(found):
        raise ApiError("NOT_FOUND", "One of these sessions is not there any more. Look at the list again.")
    archive = export.to_zip(metas, services.reader.read, body.format)
    name = export.zip_name(datetime.now().astimezone())
    return StreamingResponse(
        iter(lambda: archive.read(CHUNK), b""),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
        background=BackgroundTask(archive.close),
    )
