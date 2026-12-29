"""Send or hand over several sessions (SDD 8.9, 11.3): preview them all as a job, apply as a job, undo all as a job."""

from typing import Annotated, Any

from fastapi import Body
from pydantic import BaseModel

from tether.api.deps import ServicesDep
from tether.api.plans import JobStarted, answered
from tether.api.readonly import write_router
from tether.infra.settings import Settings
from tether.services.batches import Batch, Item
from tether.services.jobs import JobContext

router = write_router(tags=["plans"])


class BatchItemOut(BaseModel):
    session: str
    title: str
    warnings: list[str]
    cautions: list[str]
    code: str | None
    problem: str | None
    """Why this session cannot be done, or why it failed. The others go on."""
    operation_id: str | None
    """The change that was made, once it was."""
    next_command: str | None


class BatchOut(BaseModel):
    id: str
    kind: str
    applied: bool
    snapshot_bytes: int
    items: list[BatchItemOut]


def item_out(item: Item, settings: Settings) -> BatchItemOut:
    return BatchItemOut(
        session=item.session,
        title=item.title,
        warnings=item.warnings,
        cautions=item.cautions,
        code=item.code,
        problem=item.problem,
        operation_id=item.operation_id,
        next_command=settings.shown_text(item.next_command) if item.next_command else None,
    )


def batch_out(batch: Batch, settings: Settings) -> BatchOut:
    return BatchOut(
        id=batch.id,
        kind=batch.kind,
        applied=batch.applied,
        snapshot_bytes=sum(item.snapshot_bytes for item in batch.items),
        items=[item_out(item, settings) for item in batch.items],
    )


@router.post("/batches/{kind}", status_code=202)
def prepare_batch(kind: str, services: ServicesDep, params: Annotated[dict[str, Any], Body()]) -> JobStarted:
    """Plan `{"sessions": [<key>, ...], "target": <profile id>}`. The job's result has the `batch_id` to read."""
    with answered(services.settings):
        services.batches.check_request(kind, params)

    def run(context: JobContext) -> dict[str, str]:
        return {"batch_id": services.batches.prepare(kind, params, context.progress).id}

    return JobStarted(job_id=services.jobs.submit("batch-preview", run).id)


@router.get("/batches/{batch_id}")
def get_batch(batch_id: str, services: ServicesDep) -> BatchOut:
    """What each session's plan says and, once the batch was applied, how each one went."""
    with answered(services.settings):
        return batch_out(services.batches.get(batch_id), services.settings)


@router.post("/batches/{batch_id}/apply", status_code=202)
def apply_batch(batch_id: str, services: ServicesDep) -> JobStarted:
    with answered(services.settings):
        return JobStarted(job_id=services.batches.apply(batch_id).id)


@router.post("/batches/{batch_id}/undo", status_code=202)
def undo_batch(batch_id: str, services: ServicesDep) -> JobStarted:
    """Take back every change of the batch that is still there. The job's result counts them and names what stays."""
    with answered(services.settings):
        return JobStarted(job_id=services.batches.undo(batch_id).id)
