"""The write engine (SDD 8): guards, snapshot, apply, verify, and either a journaled result or a restored disk.

It is the only code that changes an agent's files. A guard failure stops it before anything is touched. A failure
while applying or checking restores every file from the snapshot. A crash is recovered at the next start.
"""

import contextlib
import os
import sqlite3
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from tether.domain.operations import (
    FileAction,
    GuardSpec,
    LiveStatus,
    Operation,
    PreviewItem,
    VerifySpec,
    WritePlan,
)
from tether.engine import faults
from tether.engine.executor import WriteLock, execute
from tether.engine.files import ABSENT, state_of, written_path
from tether.engine.guards import PlanRefused, check_plan
from tether.engine.journal import Journal, JournalError, new_id
from tether.engine.rows import undo_statements
from tether.engine.snapshot import (
    Manifest,
    SnapshotEntry,
    SnapshotError,
    SnapshotStore,
    changed_since,
    free_space,
    gathered,
)

NO_PROCESS_CHECK = (
    "Tether.ai cannot tell from here whether an agent is running, so it looked only at how recently the files "
    "changed and at lock files."
)


SPARE_BYTES = 8 * 1024 * 1024
"""Left free beside a snapshot, for its manifest, the journal and the files the change writes."""


def shown_size(size: int) -> str:
    """A size as a person reads it, in powers of 1024 like the web app."""
    if size < 1024:
        return f"{size} B"
    value, unit = size / 1024, 0
    while value >= 1024 and unit < 3:
        value, unit = value / 1024, unit + 1
    return f"{value:.1f} {('KB', 'MB', 'GB', 'TB')[unit]}"


class Checked(NamedTuple):
    """What the guards found for a plan they let through, for the preview."""

    notes: list[str]
    """Points to consider that need no action."""
    cautions: list[str]
    """What may be in use and needs a look first (a live-agent warning from the adapter)."""
    snapshot_bytes: int = 0
    """How much the copy for undo takes."""


class WriteFailed(RuntimeError):
    """A write failed after it started. Every file was put back, unless the operation says it is `failed`."""

    def __init__(self, code: str, message: str, operation: Operation | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.operation = operation


class _CheckFailed(RuntimeError):
    """The result did not read back as the plan expected."""


class Engine:
    def __init__(
        self,
        *,
        journal: Journal,
        snapshots: SnapshotStore,
        lock_path: Path,
        roots: Sequence[Path],
        files: Sequence[Path] = (),
        live: Callable[[GuardSpec], LiveStatus],
        verify: Callable[[WritePlan], list[str]],
        read_only: bool = False,
        free: Callable[[Path], int] = free_space,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.journal = journal
        self.snapshots = snapshots
        self.lock_path = lock_path
        self.roots = list(roots)
        self.files = list(files)
        """Single files outside the roots that a plan may write."""
        self.live = live
        self.verify = verify
        """Reads the result back through the adapters and returns what does not match the plan."""
        self.read_only = read_only
        self.free = free
        """How many bytes are free on the disk of a folder."""
        self.clock = clock

    def check(self, plan: WritePlan) -> Checked:
        """Run every guard. Raises PlanRefused; otherwise returns what the preview says about the check."""
        check_plan(plan, roots=self.roots, files=self.files, read_only=self.read_only, now=self.clock())
        notes: list[str] = []
        cautions: list[str] = []
        for guard in plan.guards:
            status = self.live(guard)
            if status.live:
                raise PlanRefused("LIVE_TARGET", f"{guard.agent} is in use: {'; '.join(status.reasons)}")
            if not status.process_check and NO_PROCESS_CHECK not in notes:
                notes.append(NO_PROCESS_CHECK)
            cautions += [w for w in status.warnings if w not in cautions]
        return Checked(notes, cautions, self._room_for(plan))

    def _room_for(self, plan: WritePlan) -> int:
        """How much the snapshot takes. Refused now when the disk has less, and not halfway through the copy."""
        needed = self.snapshots.size_for(plan.actions)
        free = self.free(self.snapshots.root) if needed else 0
        if needed and needed + SPARE_BYTES > free:
            raise PlanRefused(
                "NO_SPACE",
                f"The copy that makes undo possible needs {shown_size(needed)}, and the disk of "
                f"{self.snapshots.root.parent} has {shown_size(free)} free. Free some space, or change less at once.",
            )
        return needed

    def apply(self, plan: WritePlan, *, undo_of: str | None = None) -> Operation:
        with WriteLock(self.lock_path):
            checked = self.check(plan)  # again, now that no other writer can run
            started = self.clock()
            op_id = new_id(started)
            self.snapshots.take(op_id, plan.actions, started, plan.gather)
            try:
                faults.hit("after_snapshot")
                self.journal.start(plan, started, op_id=op_id, undo_of=undo_of)
            except BaseException:
                self.snapshots.delete(op_id)  # nothing was changed yet
                raise
            try:
                faults.hit("after_start")
                for number, action in enumerate(plan.actions, start=1):
                    execute(action)
                    faults.hit(f"after_action:{number}")
                self.snapshots.record_after(op_id)
                faults.hit("after_record")
                problems = [*_not_as_planned(plan.actions), *self.verify(plan)]
                if problems:
                    raise _CheckFailed("; ".join(problems))
                faults.hit("before_commit")
            except BaseException as error:
                raise self._roll_back(op_id, error) from error
            return self.journal.finish(
                op_id,
                "applied",
                self.clock(),
                result={
                    "paths": [str(action.path) for action in plan.actions],
                    "notes": [*checked.notes, *checked.cautions],
                },
            )

    def undo(self, op_id: str, *, force: bool = False) -> Operation:
        """Put back what an applied operation changed (FR-SAFE-06).

        Files that changed since are named and stop the undo, unless `force` says to go ahead. The undo is an
        operation of its own, with its own snapshot, so it can be undone too.
        """
        with WriteLock(self.lock_path):
            original, manifest = self.check_undo(op_id, force=force)
            plan = self._undo_plan(original, manifest)
            started = self.clock()
            undo_id = new_id(started)
            self.snapshots.take(undo_id, plan.actions, started)
            self.journal.start(plan, started, op_id=undo_id, undo_of=op_id)
            try:
                self.snapshots.restore(op_id)
                self.snapshots.record_after(undo_id)
            except BaseException as error:
                raise self._roll_back(undo_id, error) from error
            done = self.journal.finish(
                undo_id, "applied", self.clock(), result={"paths": [str(e.path) for e in manifest.entries]}
            )
            self.journal.mark_undone(op_id)
            return done

    def check_undo(self, op_id: str, *, force: bool = False) -> tuple[Operation, Manifest]:
        """Why an operation cannot be undone, as PlanRefused (files changed since, the agent in use, ...); otherwise the
        operation and its snapshot."""
        try:
            original = self.journal.get(op_id)
        except JournalError:
            raise PlanRefused("NOT_FOUND", "There is no change with this id.") from None
        if original.status != "applied":
            raise PlanRefused("UNSUPPORTED", f"Only an applied change can be undone; this one is {original.status}.")
        try:
            manifest = self.snapshots.load(op_id)
        except SnapshotError:
            raise PlanRefused(
                "NOT_FOUND", "The snapshot of this change is gone, so it can no longer be undone."
            ) from None
        changed = [e.path for e in manifest.entries if changed_since(e)]
        if changed and not force:
            raise PlanRefused("HASH_CONFLICT", "These files changed since the change was made.", changed)
        self.check(self._undo_plan(original, manifest))  # the agent must not be using the files either
        return original, manifest

    def _undo_plan(self, original: Operation, manifest: Manifest) -> WritePlan:
        """A plan that touches every path the undo will change, so that they are guarded and snapshotted."""
        entries = manifest.entries
        actions: list[FileAction] = []
        if any(entry.kind == "moved" for entry in entries):
            actions, entries = _moving_back(entries)
        if manifest.gather and (added := gathered(manifest)):
            into = manifest.gather.into
            if into.is_symlink() and not any(a.kind == "delete" and a.path == into for a in actions):
                actions.append(FileAction(kind="delete", path=into, expected_hash=state_of(into)))
                entries = [e for e in entries if e.path != into]
            actions += [FileAction(kind="move", path=source, target=target) for source, target in added]
        for entry in entries:
            if entry.kind == "sqlite":
                if statements := _undo_sql(entry):
                    actions.append(FileAction(kind="sqlite", path=entry.path, sql=statements, private=entry.private))
            elif entry.kind == "folder" or entry.made == "folder":
                actions.append(FileAction(kind="mkdir", path=entry.path))
            else:
                actions.append(
                    FileAction(kind="delete", path=entry.path, expected_hash=state_of(entry.path), log=entry.log)
                )
        return WritePlan(
            id=f"undo-{original.id}",
            kind="undo",
            title=f"Undo: {original.plan.title}",
            actions=actions,
            guards=original.plan.guards,
            verify=VerifySpec(),
            preview=[PreviewItem(path=a.path, change="change", summary="Put back as it was") for a in actions],
            warnings=original.plan.warnings,
            projects=original.plan.projects,
            created_at=self.clock(),
        )

    def recover(self) -> list[Operation]:
        """At start-up, before the API opens: put back what a cut-off write changed (SDD 8.6)."""
        recovered: list[Operation] = []
        with WriteLock(self.lock_path):
            for op in self.journal.unfinished():
                try:
                    self.snapshots.restore(op.id)
                except SnapshotError as error:
                    paths = ", ".join(str(action.path) for action in op.plan.actions)
                    message = f"interrupted; the snapshot could not be used ({error}). Check by hand: {paths}"
                    recovered.append(self.journal.finish(op.id, "failed", self.clock(), error=message))
                else:
                    recovered.append(self.journal.finish(op.id, "rolled_back", self.clock(), error="interrupted"))
        return recovered

    def _roll_back(self, op_id: str, error: BaseException) -> BaseException:
        """Restore the snapshot and say how the write ended. Returns what to raise."""
        try:
            faults.hit("in_rollback")
            self.snapshots.restore(op_id)
        except SnapshotError as failure:
            message = f"{error}; and the files could not be put back: {failure}"
            operation = self.journal.finish(op_id, "failed", self.clock(), error=message)
            return WriteFailed("INTERNAL_ERROR", message, operation)
        operation = self.journal.finish(op_id, "rolled_back", self.clock(), error=str(error))
        if isinstance(error, _CheckFailed):
            return WriteFailed("VERIFY_FAILED", str(error), operation)
        if isinstance(error, PlanRefused):
            return error
        if isinstance(error, Exception):
            return WriteFailed("INTERNAL_ERROR", f"The write failed and was rolled back: {error}", operation)
        return error


def _moving_back(entries: Sequence[SnapshotEntry]) -> tuple[list[FileAction], list[SnapshotEntry]]:
    """The first actions of undoing a move: unlink the folders that became links, make them folders again, rename the
    files back. Also returns the entries those do not cover."""
    folders = sorted((e for e in entries if e.kind == "folder"), key=lambda e: len(e.path.parts))
    actions = [
        FileAction(kind="delete", path=e.path, expected_hash=state_of(e.path)) for e in folders if e.path.is_symlink()
    ]
    actions += [FileAction(kind="mkdir", path=e.path) for e in folders]
    actions += [
        FileAction(kind="move", path=e.moved_to, target=e.path)
        for e in reversed(entries)
        if e.moved_to is not None and os.path.lexists(e.moved_to)
    ]
    return actions, [e for e in entries if e.kind not in ("folder", "moved")]


def _undo_sql(entry: SnapshotEntry) -> list[tuple[str, tuple[object, ...]]]:
    """What undoing does to a database: the statements for its rows, or one that only names the database when the
    whole of it goes back."""
    if entry.rows is not None:
        with contextlib.suppress(sqlite3.Error):
            return undo_statements(entry.path, entry.rows)
    return [("SELECT 1", ())]


def _not_as_planned(actions: Sequence[FileAction]) -> list[str]:
    """What is on disk after the actions, against what each one set out to do."""
    problems: list[str] = []
    for index, action in enumerate(actions):
        path = written_path(action)
        match action.kind:
            case "create" | "replace":
                ok = state_of(path) == action.content_hash
            case "delete":
                put_back = any(later.path == action.path and later.kind != "delete" for later in actions[index + 1 :])
                ok = put_back or state_of(action.path) == ABSENT
            case "mkdir" | "copytree":
                ok = path.is_dir()
            case "symlink":
                ok = path.is_symlink() and path.readlink() == action.target
            case "sqlite":
                ok = path.is_file()
            case "move":
                ok = action.target is not None and os.path.lexists(action.target)
            case "rmdir":  # gone, or a link now stands there or above
                later = [a.path for a in actions[index + 1 :] if a.kind == "symlink"]
                ok = path.is_symlink() or not path.exists() or any(path.is_relative_to(link) for link in later)
        if not ok:
            problems.append(f"{action.path} is not as planned")
    return problems
