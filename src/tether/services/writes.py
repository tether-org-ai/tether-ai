"""Plans and changes (SDD 8, 11.3): build a plan, keep it for ten minutes, apply it as a job, list and undo changes.

Adapters and the features of Tiers 13 to 17 register a *builder* per kind of plan. A builder turns the request into a
WritePlan and writes nothing. Everything after that is the same for every kind: the guards, the snapshot, the write,
the check and the journal all live in the engine, which is the only code that changes an agent's files.
"""

import os
import re
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from tether.adapters.base import AgentAdapter, LinkFollower, SkillWriter, live_status_of
from tether.domain.identity import AGENT_NAMES, Profile
from tether.domain.operations import GuardSpec, LiveStatus, Operation, WritePlan
from tether.domain.session import SessionMeta
from tether.engine.engine import Engine
from tether.engine.executor import WriteLockBusy
from tether.engine.guards import PlanRefused
from tether.engine.journal import Journal, JournalError, new_id
from tether.engine.snapshot import SnapshotStore
from tether.index.repo import Repo
from tether.infra.logs import get_logger
from tether.services import (
    account_plans,
    handoff_plans,
    history_plans,
    import_plans,
    imports,
    mcp_plans,
    session_plans,
    skill_plans,
    sync_plans,
    transfer_plans,
    transfers,
)
from tether.services.jobs import Job, JobContext

if TYPE_CHECKING:
    from tether.services.container import Services

log = get_logger(__name__)
STALE_AFTER_S = 3600
"""A plan nobody applied is forgotten an hour after it was made (it stops being usable after ten minutes)."""


SHORTEST_ID = 6
"""The fewest characters that stand for a change's id."""


class WriteContext:
    """What a plan builder may look at: the profiles on this machine and the adapters that serve them."""

    def __init__(self, services: "Services") -> None:
        self.services = services

    def adapter(self, agent: str) -> AgentAdapter:
        loaded = self.services.registry.get(agent)
        if loaded is None:
            raise PlanRefused("UNSUPPORTED", f"{AGENT_NAMES.get(agent, agent)} is not available here.")
        return loaded.adapter

    def can(self, agent: str, capability: str) -> bool:
        return self.services.registry.can(agent, capability)

    def plans(self, agent: str, change: str) -> bool:
        return self.services.registry.plans(agent, change)

    def takes_sessions(self, agent: str) -> bool:
        return self.services.registry.takes_sessions(agent)

    def profiles(self) -> list[Profile]:
        found: list[Profile] = []
        for loaded in self.services.registry.adapters.values():
            found.extend(loaded.adapter.detect())
        return found

    def profile(self, profile_id: str) -> Profile:
        for profile in self.profiles():
            if profile.id == profile_id:
                return profile
        raise PlanRefused("NOT_FOUND", f"There is no profile {profile_id!r}.")

    def session(self, key: str) -> SessionMeta:
        """One session from the index, by its key."""
        with self.services.index() as conn:
            meta = Repo(conn).get_session(key)
        if meta is None:
            raise PlanRefused("NOT_FOUND", "There is no session with this key.")
        return meta

    def in_use(self, guard: GuardSpec) -> bool:
        return self.services.writes.live(guard).live

    def root_of(self, profile_id: str) -> Path:
        return self.profile(profile_id).root


PlanBuilder = Callable[[WriteContext, dict[str, Any]], WritePlan]


class WriteService:
    def __init__(self, services: "Services", clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self.services = services
        self.clock = clock
        self.builders: dict[str, PlanBuilder] = {}
        session_plans.register(self.builders)
        mcp_plans.register(self.builders)
        skill_plans.register(self.builders)
        sync_plans.register(self.builders)
        account_plans.register(self.builders)
        import_plans.register(self.builders)
        transfer_plans.register(self.builders)
        handoff_plans.register(self.builders)
        history_plans.register(self.builders)
        self._plans: dict[str, WritePlan] = {}
        self._lock = threading.Lock()

    # --- plans -----------------------------------------------------------------------------------

    def context(self) -> WriteContext:
        return WriteContext(self.services)

    def build(self, kind: str, params: dict[str, Any]) -> WritePlan:
        """A plan for the request, checked and kept for ten minutes. Nothing is written."""
        plan = self.draft(kind, params)
        with self._lock:
            self._forget_stale(plan.created_at)
            self._plans[plan.id] = plan
        return plan

    def draft(self, kind: str, params: dict[str, Any]) -> WritePlan:
        """The same plan for a caller that applies it itself: it is not kept."""
        builder = self.builders.get(kind)
        if builder is None:
            raise PlanRefused("UNSUPPORTED", f"Tether.ai cannot plan a {kind!r} change.")
        now = self.clock()
        plan = builder(WriteContext(self.services), params).model_copy(update={"id": new_id(now), "created_at": now})
        try:
            with self._engine() as engine:
                checked = engine.check(plan)
                plan = plan.with_warnings(*checked.notes).with_cautions(*checked.cautions)
                plan = plan.model_copy(update={"snapshot_bytes": checked.snapshot_bytes})
        except PlanRefused as refused:
            if refused.code != "LIVE_TARGET":
                raise
            plan = plan.with_cautions(f"{str(refused).rstrip('.')}. Close it before you apply this.")
        return plan

    def plan(self, plan_id: str) -> WritePlan:
        with self._lock:
            found = self._plans.get(plan_id)
        if found is None:
            raise PlanRefused("NOT_FOUND", "There is no plan with this id. Plans are forgotten after a while.")
        if found.expired(self.clock()):
            raise PlanRefused("PLAN_EXPIRED", "This plan is older than 10 minutes. Build it again.")
        return found

    def _forget_stale(self, now: datetime) -> None:
        for plan_id in [i for i, p in self._plans.items() if (now - p.created_at).total_seconds() > STALE_AFTER_S]:
            del self._plans[plan_id]

    # --- apply and undo --------------------------------------------------------------------------

    def apply(self, plan_id: str) -> Job:
        """Check the plan now, so a refusal answers the request, then write it on the queue of one."""
        plan = self.plan(plan_id)
        with self._engine() as engine:
            engine.check(plan)

        def run(_context: JobContext) -> dict[str, Any]:
            operation = self.apply_now(plan)
            return {"operation_id": operation.id, "status": operation.status}

        return self.services.jobs.submit("apply", run, write=True)

    def check(self, plan: WritePlan) -> None:
        """Run the guards now. Raises PlanRefused."""
        with self._engine() as engine:
            engine.check(plan)

    def apply_now(self, plan: WritePlan, *, refresh: bool = True) -> Operation:
        """Write the plan in this thread (the job and the CLI both end up here). Without `refresh`, the caller brings
        the index up to date after the last of several plans."""
        with self._engine() as engine:
            try:
                operation = engine.apply(plan)
            except WriteLockBusy as busy:
                raise PlanRefused("WRITE_LOCK_BUSY", str(busy)) from None
        with self._lock:
            self._plans.pop(plan.id, None)
        self._remember_import(plan, operation)
        self._remember_transfer(operation)
        if refresh:
            self.refresh(plan.guards)
        return operation

    def undo_now(self, op_id: str, *, force: bool = False, refresh: bool = True) -> Operation:
        with self._engine() as engine:
            self._refuse_shared_since(engine, op_id)
            try:
                operation = engine.undo(op_id, force=force)
            except WriteLockBusy as busy:
                raise PlanRefused("WRITE_LOCK_BUSY", str(busy)) from None
        with self.services.history() as conn:
            imports.forget(conn, op_id)
            transfers.forget(conn, op_id)
        if refresh:
            self.refresh(operation.plan.guards)
        return operation

    def _refuse_shared_since(self, engine: Engine, op_id: str) -> None:
        """Undoing the change that made a shared history moves out of it everything added since. A profile that came to
        share it later would lose its history to the others, so that one has to be taken out first."""
        try:
            operation = engine.journal.get(op_id)
        except JournalError:
            return  # the engine says what is wrong with the id
        gather = operation.plan.gather
        if gather is None or operation.status != "applied":
            return
        context = WriteContext(self.services)
        own = {guard.profile_id for guard in operation.plan.guards}
        folder = gather.folder.resolve()
        later: list[str] = []
        for profile in context.profiles():
            adapter = context.adapter(profile.agent)
            links = adapter.linked_folders(profile) if isinstance(adapter, LinkFollower) else []
            if profile.id not in own and folder in (linked.resolve() for linked in links):
                later.append(self.services.settings.shown(profile.root))
        if later:
            raise PlanRefused(
                "UNSUPPORTED",
                f"{', '.join(later)} shares this history too, since a later change. Undo that change first.",
            )

    def _remember_transfer(self, operation: Operation) -> None:
        """Keep which session a transfer made, so sending the same session again updates it."""
        if operation.plan.kind != "transfer":
            return
        with self.services.history() as conn:
            transfers.record(conn, operation, self.clock())

    def _remember_import(self, plan: WritePlan, operation: Operation) -> None:
        """Keep the package an imported session came from, before the index looks at the new session."""
        key = plan.provenance.get("session_key")
        if plan.kind != "import" or key is None:
            return
        with self.services.history() as conn:
            imports.record(conn, operation, key, self.clock())

    def find_operation(self, text: str) -> str:
        """A full id from `last` (the newest change that is still applied) or from the start of an id."""
        with self._engine() as engine:
            if text.strip().lower() == "last":
                for operation in engine.journal.history(200):
                    if operation.status == "applied":
                        return operation.id
                raise PlanRefused("NOT_FOUND", "There is no change to undo.")
            if not re.fullmatch(r"[0-9A-Za-z]{6,26}", text.strip()):
                raise PlanRefused("NOT_FOUND", f"{text!r} is not a change id: use `last` or 6 or more of its letters.")
            found = engine.journal.find_ids(text.strip())
        if not found:
            raise PlanRefused("NOT_FOUND", f"No change starts with {text!r}.")
        if len(found) > 1:
            raise PlanRefused("UNSUPPORTED", f"{text!r} matches more than one change. Give more characters.")
        return found[0]

    def of_batch(self, batch_id: str) -> list[Operation]:
        """The changes that were applied together under this id and not undone, newest first."""
        with self._engine() as engine:
            return [op for op in engine.journal.of_batch(batch_id) if op.status == "applied"]

    def find_change(self, text: str) -> tuple[Operation | None, str]:
        """What a person means with an id in `tether undo`: one change, or None and the id of a batch. `last` is all
        of a batch when the last change was part of one."""
        with self._engine() as engine:
            batches = engine.journal.find_batches(text.strip()) if len(text.strip()) >= SHORTEST_ID else []
            if batches and (len(batches) > 1 or engine.journal.find_ids(text.strip())):
                raise PlanRefused("UNSUPPORTED", f"{text!r} matches more than one change. Give more characters.")
            if batches:
                return None, batches[0]
            found = engine.journal.get(self.find_operation(text))
        batch = found.plan.provenance.get("batch")
        return (None, batch) if batch and text.strip().lower() == "last" else (found, found.id)

    def check_undo(self, op_id: str, *, force: bool = False) -> Operation:
        """The operation, if it can be undone now; otherwise PlanRefused says why (and which files changed)."""
        with self._engine() as engine:
            self._refuse_shared_since(engine, op_id)
            original, _manifest = engine.check_undo(op_id, force=force)
        return original

    def undo(self, op_id: str, *, force: bool = False) -> Job:
        self.check_undo(op_id, force=force)

        def run(_context: JobContext) -> dict[str, Any]:
            operation = self.undo_now(op_id, force=force)
            return {"operation_id": operation.id, "status": operation.status}

        return self.services.jobs.submit("undo", run, write=True)

    def history(self, limit: int = 50, offset: int = 0, kind: str | None = None) -> list[tuple[Operation, bool]]:
        """Changes, newest first, each with whether it can still be undone (it is applied and its snapshot is kept)."""
        snapshots = SnapshotStore(self.services.data.snapshots)
        with self._engine() as engine:
            return [
                (op, op.status == "applied" and snapshots.folder(op.id).is_dir())
                for op in engine.journal.history(limit, offset, kind)
            ]

    def refresh(self, guards: list[GuardSpec]) -> None:
        """Bring the index up to date for the profiles a change touched, so the screens show it at once."""
        try:
            scanner = self.services.new_scanner()
            try:
                scanner.rescan({guard.profile_id for guard in guards})
            finally:
                scanner.conn.close()
        except Exception as error:
            log.warning("index_refresh_failed", error=f"{type(error).__name__}: {error}")

    def recover(self) -> list[Operation]:
        """Put right any change a crash cut off (SDD 8.6). Run at start-up."""
        with self._engine() as engine:
            return engine.recover()

    # --- the engine ------------------------------------------------------------------------------

    @contextmanager
    def _engine(self) -> Iterator[Engine]:
        with self.services.history() as conn:
            data = self.services.data
            context = WriteContext(self.services)
            roots = [
                *(profile.root for profile in context.profiles()),
                *self._skill_folders(context),
                *self._linked_folders(context),
            ]
            yield Engine(
                journal=Journal(conn),
                snapshots=SnapshotStore(data.snapshots),
                lock_path=data.root / "run" / "write.lock",
                roots=[*roots, data.root],
                files=self._config_files(context),
                live=self.live,
                verify=self._verify,
                read_only=self.services.settings.read_only,
                clock=self.clock,
            )

    def _config_files(self, context: "WriteContext") -> list[Path]:
        """The agents' own JSON and TOML config files that may sit outside their folders, such as `~/.claude.json`."""
        found: list[Path] = []
        for profile in context.profiles():
            adapter = context.adapter(profile.agent)
            found += [p for p in adapter.config_sources(profile) if p.suffix in {".json", ".jsonc", ".toml"}]
        return found

    def _linked_folders(self, context: "WriteContext") -> list[Path]:
        """Folders the agents' profiles reach through a link, such as a shared history."""
        found: list[Path] = []
        for profile in context.profiles():
            adapter = context.adapter(profile.agent)
            if isinstance(adapter, LinkFollower):
                found += adapter.linked_folders(profile)
        return found

    def _skill_folders(self, context: "WriteContext") -> list[Path]:
        """Where each agent keeps the user's own skills: OpenCode's are not in the folder of its sessions."""
        found: list[Path] = []
        for profile in context.profiles():
            adapter = context.adapter(profile.agent)
            if context.can(profile.agent, "skills.write") and isinstance(adapter, SkillWriter):
                folder = adapter.skills_dir(profile, "global", None)
                found += [folder] if folder is not None else []
        return found

    def live(self, guard: GuardSpec) -> LiveStatus:
        """Whether what the guard protects is in use now."""
        context = WriteContext(self.services)
        window = max(float(self.services.settings.safety.live_window_seconds), guard.window_seconds or 0.0)
        return live_status_of(
            context.adapter(guard.agent),
            context.profile(guard.profile_id),
            in_container=os.environ.get("TETHER_CONTAINER") == "1",
            window=window,
            ignore=self._own_recent_writes(window),
            sessions=guard.sessions,
        )

    def _own_recent_writes(self, window: float) -> set[Path]:
        """Files Tether.ai wrote a moment ago and nobody has touched since: their fresh timestamp is ours, so it does
        not mean the agent is in use. A file with a later timestamp than the end of our write was written by someone."""
        now = self.clock()
        mine: set[Path] = set()
        with self._engine() as engine:
            recent = engine.journal.since(now - timedelta(seconds=window + 5))
        for operation in recent:
            done = operation.finished_at
            if operation.status != "applied" or done is None:
                continue
            for name in operation.result.get("paths", []):
                path = Path(name)
                try:
                    if path.stat().st_mtime <= done.timestamp() + 1:
                        mine.add(path)
                except OSError:
                    continue
        return mine

    def _verify(self, plan: WritePlan) -> list[str]:
        """Read the result back through the adapters and say what does not match the plan (FR-SAFE-05)."""
        context = WriteContext(self.services)
        problems: list[str] = []
        for check in plan.verify.sessions:
            adapter = context.adapter(check.ref.agent)
            try:
                session = adapter.read_session(check.ref)
            except Exception as error:
                if check.exists:
                    problems.append(f"session {check.ref.native_id} cannot be read ({type(error).__name__})")
                continue
            if not check.exists:
                problems.append(f"session {check.ref.native_id} is still there")
                continue
            if check.messages is not None and len(session.messages) != check.messages:
                problems.append(
                    f"session {check.ref.native_id} has {len(session.messages)} messages, not {check.messages}"
                )
            if check.title is not None and session.title != check.title:
                problems.append(f"session {check.ref.native_id} is called {session.title!r}, not {check.title!r}")
            if check.block_types is not None:
                counts: dict[str, int] = {}
                for message in session.messages:
                    for block in message.blocks:
                        counts[block.type] = counts.get(block.type, 0) + 1
                if counts != check.block_types:
                    problems.append(f"session {check.ref.native_id} has other kinds of content than planned")
        for expected in plan.verify.mcp:
            adapter = context.adapter(expected.agent)
            profile = context.profile(expected.profile_id)
            try:
                found = next(
                    (
                        e
                        for e in adapter.read_mcp(profile)
                        if (e.server.name, e.scope, e.project) == (expected.name, expected.scope, expected.project)
                        and (expected.source is None or e.source == expected.source)
                    ),
                    None,
                )
            except Exception as error:
                problems.append(f"{expected.profile_id} no longer reads its MCP servers ({type(error).__name__})")
                continue
            if (found is not None) != expected.exists:
                problems.append(f"MCP server {expected.name} is {'missing' if expected.exists else 'still there'}")
            elif found is not None and expected.transport not in (None, found.server.transport):
                problems.append(f"MCP server {expected.name} reads back as {found.server.transport}")
            elif found is not None and expected.enabled not in (None, found.server.enabled):
                problems.append(f"MCP server {expected.name} reads back as {'on' if found.server.enabled else 'off'}")
        for guard in plan.verify.configs:
            adapter = context.adapter(guard.agent)
            profile = context.profile(guard.profile_id)
            try:
                adapter.list_skills(profile)
                adapter.read_mcp(profile)
            except Exception as error:
                problems.append(
                    f"{guard.profile_id} no longer reads its skills and MCP servers ({type(error).__name__})"
                )
        return problems
