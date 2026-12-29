"""Send or hand over several sessions at once (FR-SES-16, SDD 8.9): one plan for each, run one after the other by one
job. A session that fails is reported and does not stop the rest.

The operations carry the batch's id in the journal, so `undo` takes all of them back, and each can still be undone
alone. Between the preview and the write only what was asked and what the preview said is kept, never a hundred
conversations: each plan is made again when its turn comes, and only when its session is still as it was."""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

from tether.domain.operations import PLAN_LIFETIME, WritePlan
from tether.engine.engine import WriteFailed
from tether.engine.guards import PlanRefused
from tether.engine.journal import new_id
from tether.infra.logs import get_logger
from tether.services.jobs import Job, JobContext
from tether.services.session_plans import keys_of

if TYPE_CHECKING:
    from tether.services.container import Services

log = get_logger(__name__)
KINDS = ("transfer", "handoff")
KEEP = 20
"""How many batches are remembered; the oldest go first."""

Report = Callable[[float, str], None]


@dataclass
class Item:
    """One session of a batch: what its plan said, then how it went."""

    session: str
    title: str
    fingerprint: str = ""
    warnings: list[str] = field(default_factory=list)
    cautions: list[str] = field(default_factory=list)
    snapshot_bytes: int = 0
    code: str | None = None
    problem: str | None = None
    """Why it cannot be done, or why it failed. The others go on."""
    operation_id: str | None = None
    next_command: str | None = None


@dataclass
class Batch:
    id: str
    kind: str
    params: dict[str, Any]
    items: list[Item]
    created_at: datetime
    applied: bool = False

    @property
    def ready(self) -> list[Item]:
        return [item for item in self.items if item.problem is None]


@dataclass(frozen=True)
class Undone:
    done: int
    failed: list[tuple[str, str]]
    """The title of each change that stays, and why."""


class BatchService:
    def __init__(self, services: "Services") -> None:
        self.services = services
        self._batches: dict[str, Batch] = {}
        self._lock = threading.Lock()

    # --- the preview -----------------------------------------------------------------------------

    def prepare(self, kind: str, params: dict[str, Any], report: Report = lambda _done, _what: None) -> Batch:
        """Plan every session and keep what the plans say. Nothing is written."""
        keys = self.check_request(kind, params)
        rest = {name: value for name, value in params.items() if name != "sessions"}
        items: list[Item] = []
        for number, key in enumerate(keys):
            report(number / len(keys), f"Looking at session {number + 1} of {len(keys)}")
            items.append(self._look(kind, key, rest))
        now = self.services.writes.clock()
        batch = Batch(new_id(now), kind, rest, items, now)
        with self._lock:
            self._batches[batch.id] = batch
            for old in list(self._batches)[:-KEEP]:
                del self._batches[old]
        return batch

    def check_request(self, kind: str, params: dict[str, Any]) -> list[str]:
        """The sessions of a request that can be a batch. PlanRefused says what is wrong with another."""
        if kind not in KINDS:
            raise PlanRefused("UNSUPPORTED", f"Tether.ai cannot make a {kind!r} change to several sessions this way.")
        if other := sorted(set(params) - {"sessions", "target"}):
            raise PlanRefused("INVALID_REQUEST", f"For several sessions, leave out {', '.join(other)}.")
        if not isinstance(params.get("target"), str) or not params["target"]:
            raise PlanRefused("INVALID_REQUEST", 'Say where they go: {"target": <profile id>}.')
        return keys_of(params)

    def get(self, batch_id: str) -> Batch:
        with self._lock:
            found = self._batches.get(batch_id)
        if found is None:
            raise PlanRefused("NOT_FOUND", "There is no preview with this id. Previews are forgotten after a while.")
        return found

    def _look(self, kind: str, key: str, params: dict[str, Any]) -> Item:
        item = Item(session=key, title=key)
        try:
            meta = self.services.writes.context().session(key)
            item.title, item.fingerprint = meta.title or meta.ref.native_id, meta.fingerprint
            plan = self.services.writes.draft(kind, {**params, "session": key})
        except Exception as error:
            _note(item, error)
        else:
            item.warnings, item.cautions = plan.warnings, plan.cautions
            item.snapshot_bytes = plan.snapshot_bytes
        return item

    # --- apply -----------------------------------------------------------------------------------

    def apply(self, batch_id: str) -> Job:
        batch = self.get(batch_id)
        self._start(batch)
        return self.services.jobs.submit("batch", lambda context: self._as_job(batch, context), write=True)

    def _as_job(self, batch: Batch, context: JobContext) -> dict[str, Any]:
        self._run(batch, context.progress)
        return {"batch_id": batch.id}

    def apply_now(self, batch_id: str, report: Report = lambda _done, _what: None) -> Batch:
        """Write the plans in this thread, one after the other (the CLI)."""
        batch = self.get(batch_id)
        self._start(batch)
        self._run(batch, report)
        return batch

    def _start(self, batch: Batch) -> None:
        if not batch.ready:
            raise PlanRefused("UNSUPPORTED", "None of these sessions can be sent, so there is nothing to apply.")
        if self.services.writes.clock() >= batch.created_at + PLAN_LIFETIME:
            raise PlanRefused("PLAN_EXPIRED", "This preview is older than 10 minutes. Make it again.")
        with self._lock:
            if batch.applied:
                raise PlanRefused("UNSUPPORTED", "This was applied already.")
            batch.applied = True

    def _run(self, batch: Batch, report: Report) -> None:
        writes, ready, written = self.services.writes, batch.ready, []
        for number, item in enumerate(ready):
            report(number / len(ready), f"Session {number + 1} of {len(ready)}: {item.title}")
            try:
                plan = self._again(batch, item)
                operation = writes.apply_now(plan, refresh=False)
            except Exception as error:
                _note(item, error)
            else:
                item.operation_id, item.next_command = operation.id, plan.next_command
                written += plan.guards
        if written:
            writes.refresh(written)

    def _again(self, batch: Batch, item: Item) -> WritePlan:
        writes = self.services.writes
        if writes.context().session(item.session).fingerprint != item.fingerprint:
            raise PlanRefused("HASH_CONFLICT", "The session went on since the preview. Send it again.")
        plan = writes.draft(batch.kind, {**batch.params, "session": item.session})
        return plan.model_copy(update={"provenance": {**plan.provenance, "batch": batch.id}})

    # --- undo ------------------------------------------------------------------------------------

    def undo(self, batch_id: str) -> Job:
        """Take back every change of a batch that is still applied. A batch is found in the journal, so this works
        after a restart too."""
        self.changes(batch_id)

        def run(context: JobContext) -> dict[str, Any]:
            undone = self.undo_now(batch_id, report=context.progress)
            return {"undone": undone.done, "failed": [{"title": t, "problem": why} for t, why in undone.failed]}

        return self.services.jobs.submit("undo", run, write=True)

    def changes(self, batch_id: str) -> list[tuple[str, str]]:
        """The id and title of every change of the batch that can be undone, the newest first."""
        found = self.services.writes.of_batch(batch_id)
        if not found:
            raise PlanRefused("NOT_FOUND", "There is nothing of this batch left to undo.")
        return [(operation.id, operation.plan.title) for operation in found]

    def undo_now(self, batch_id: str, *, force: bool = False, report: Report = lambda _done, _what: None) -> Undone:
        writes, changes = self.services.writes, self.changes(batch_id)
        done, failed, touched = 0, [], []
        for number, (op_id, title) in enumerate(changes):
            report(number / len(changes), f"Change {number + 1} of {len(changes)}: {title}")
            try:
                touched += writes.undo_now(op_id, force=force, refresh=False).plan.guards
                done += 1
            except Exception as error:
                failed.append((title, _reason(error)[1]))
        if touched:
            writes.refresh(touched)
        return Undone(done, failed)


def _reason(error: Exception) -> tuple[str, str]:
    """A stable code and what to tell the person. Only our own errors have words meant for them."""
    if isinstance(error, PlanRefused | WriteFailed):
        return error.code, str(error)
    log.error("batch_item_failed", error_type=type(error).__name__, exc_info=error)
    return "INTERNAL_ERROR", f"Something went wrong ({type(error).__name__}). The log says more."


def _note(item: Item, error: Exception) -> None:
    item.code, item.problem = _reason(error)
