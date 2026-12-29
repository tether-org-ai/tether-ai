"""Plans and the history of changes (SDD 11.3, 13.4): preview, apply as a job, list, undo.

Every client does the same four steps: build a plan (`POST /api/plans/{kind}`), look at it (`GET /api/plans/{id}`),
apply it (`POST /api/plans/{id}/apply`, which answers 202 and a job) and, later, undo it. A guard that stops the plan
answers the request itself with a 4xx and a stable `code`, before any job exists.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Body
from pydantic import BaseModel

from tether.api.deps import ServicesDep
from tether.api.errors import ApiError
from tether.api.readonly import write_router
from tether.domain.operations import Operation, WritePlan
from tether.engine.guards import PlanRefused
from tether.infra.settings import Settings

writes = write_router(tags=["plans"])
reads = APIRouter(tags=["plans"])


class PreviewOut(BaseModel):
    path: str
    change: str
    summary: str
    diff: str | None = None


class PlanOut(BaseModel):
    id: str
    kind: str
    title: str
    preview: list[PreviewOut]
    warnings: list[str]
    """Points to consider that need no action."""
    cautions: list[str] = []
    """Points that need a look before Apply: an agent that may be using the files, or a change that is blocked."""
    next_command: str | None = None
    """What to run in a shell once the plan is applied, such as the agent with the new session."""
    snapshot_bytes: int = 0
    """How much disk space the copy for undo takes."""
    expires_at: datetime


class JobStarted(BaseModel):
    job_id: str


class UndoIn(BaseModel):
    force: bool = False
    """Undo although some files changed since; they are put back as they were."""


class OperationOut(BaseModel):
    id: str
    kind: str
    title: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    undo_of: str | None
    undoable: bool
    error: str | None
    paths: list[str]
    batch: str | None = None
    """The changes made together for several sessions share this id."""


class OperationList(BaseModel):
    operations: list[OperationOut]


@contextmanager
def answered(settings: Settings) -> Iterator[None]:
    """Turn a guard's refusal into the problem document that answers the request."""
    try:
        yield
    except PlanRefused as refused:
        files = [{"path": settings.shown(path)} for path in refused.paths]
        raise ApiError(refused.code, str(refused), errors=files or None) from refused


def plan_out(plan: WritePlan, settings: Settings) -> PlanOut:
    return PlanOut(
        id=plan.id,
        kind=plan.kind,
        title=plan.title,
        preview=[
            PreviewOut(path=settings.shown(item.path), change=item.change, summary=item.summary, diff=item.diff)
            for item in plan.preview
        ],
        warnings=plan.warnings,
        cautions=plan.cautions,
        next_command=settings.shown_text(plan.next_command) if plan.next_command else None,
        snapshot_bytes=plan.snapshot_bytes,
        expires_at=plan.expires_at,
    )


def operation_out(operation: Operation, undoable: bool, settings: Settings) -> OperationOut:
    return OperationOut(
        id=operation.id,
        kind=operation.plan.kind,
        title=operation.plan.title,
        status=operation.status,
        started_at=operation.started_at,
        finished_at=operation.finished_at,
        undo_of=operation.undo_of,
        undoable=undoable,
        error=operation.error,
        paths=[settings.shown(item.path) for item in operation.plan.preview],
        batch=operation.plan.provenance.get("batch"),
    )


@writes.post("/plans/{kind}")
def build_plan(kind: str, services: ServicesDep, params: Annotated[dict[str, Any] | None, Body()] = None) -> PlanOut:
    with answered(services.settings):
        return plan_out(services.writes.build(kind, params or {}), services.settings)


@writes.get("/plans/{plan_id}")
def get_plan(plan_id: str, services: ServicesDep) -> PlanOut:
    with answered(services.settings):
        return plan_out(services.writes.plan(plan_id), services.settings)


@writes.post("/plans/{plan_id}/apply", status_code=202)
def apply_plan(plan_id: str, services: ServicesDep) -> JobStarted:
    with answered(services.settings):
        return JobStarted(job_id=services.writes.apply(plan_id).id)


@reads.get("/operations")
def operations(services: ServicesDep, limit: int = 50, offset: int = 0, kind: str | None = None) -> OperationList:
    history = services.writes.history(max(1, min(limit, 200)), max(0, offset), kind)
    return OperationList(operations=[operation_out(op, undoable, services.settings) for op, undoable in history])


@writes.post("/operations/{operation_id}/undo", status_code=202)
def undo_operation(operation_id: str, services: ServicesDep, body: UndoIn | None = None) -> JobStarted:
    with answered(services.settings):
        return JobStarted(job_id=services.writes.undo(operation_id, force=bool(body and body.force)).id)
