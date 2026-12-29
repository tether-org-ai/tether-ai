"""The engine end to end: apply, verify, roll back, and recover from a crash (SDD 8, AC-10)."""

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest

from tether.domain.operations import FileAction, LiveStatus, WritePlan
from tether.engine.engine import NO_PROCESS_CHECK, Engine, WriteFailed
from tether.engine.executor import WriteLock, WriteLockBusy
from tether.engine.files import state_of
from tether.engine.guards import PlanRefused
from tether.engine.journal import Journal
from tether.engine.snapshot import SnapshotError, SnapshotStore
from tether.infra import history_db

from .plans import NOW, create, plan_of
from .test_snapshot import tree

IDLE = LiveStatus(live=False)


class Rig:
    """An engine on a temporary data folder, with an agent folder it may write in."""

    def __init__(self, tmp_path: Path) -> None:
        self.agent = tmp_path / "agent"
        self.agent.mkdir()
        self.data = tmp_path / "data"
        self.data.mkdir()
        history_db.migrate(self.data / "history.db", "0.2.0")
        self.conn = history_db.connect(self.data / "history.db")
        self.journal = Journal(self.conn)
        self.snapshots = SnapshotStore(self.data / "snapshots")
        self.status = IDLE
        self.problems: list[str] = []
        self.seen: list[str] = []
        self.now = NOW
        self.free = 1024**4
        self.engine = Engine(
            journal=self.journal,
            snapshots=self.snapshots,
            lock_path=self.data / "run" / "write.lock",
            roots=[self.agent],
            live=lambda _guard: self.status,
            verify=self._verify,
            free=lambda _folder: self.free,
            clock=lambda: self.now,
        )

    def _verify(self, plan: WritePlan) -> list[str]:
        self.seen = [a.path.name for a in plan.actions if a.path.exists()]
        return self.problems


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    made.conn.close()


def replace(path: Path, content: bytes) -> FileAction:
    return FileAction(kind="replace", path=path, content=content, expected_hash=state_of(path))


def test_a_plan_is_applied_journaled_and_snapshotted(rig: Rig) -> None:
    existing = rig.agent / "config.toml"
    existing.write_text("before")
    plan = plan_of(replace(existing, b"after"), create(rig.agent / "new" / "a.txt", b"a"))

    done = rig.engine.apply(plan)

    assert (existing.read_text(), (rig.agent / "new" / "a.txt").read_text()) == ("after", "a")
    assert done.status == "applied"
    assert rig.journal.get(done.id) == done
    assert done.result["paths"] == [str(existing), str(rig.agent / "new" / "a.txt")]
    entries = {e.path: e.sha256_after for e in rig.snapshots.load(done.id).entries}
    assert entries[existing] == state_of(existing)
    assert rig.seen == ["config.toml", "a.txt"]  # the adapters read the result after the files were written


def test_a_running_agent_blocks_the_write_before_anything_is_touched(rig: Rig) -> None:
    rig.status = LiveStatus(live=True, reasons=["Codex is running (pid 41)"])

    with pytest.raises(PlanRefused) as caught:
        rig.engine.apply(plan_of(create(rig.agent / "a")))

    assert caught.value.code == "LIVE_TARGET"
    assert "pid 41" in str(caught.value)
    assert tree(rig.agent) == {}
    assert rig.journal.history() == []
    assert not rig.snapshots.root.exists()


def test_a_guard_failure_touches_nothing_and_is_not_journaled(rig: Rig) -> None:
    path = rig.agent / "config.toml"
    path.write_text("before")
    plan = plan_of(replace(path, b"after"), create(rig.agent / "other", b"x"))
    path.write_text("changed by the agent")

    with pytest.raises(PlanRefused) as caught:
        rig.engine.apply(plan)

    assert caught.value.code == "HASH_CONFLICT"
    assert not (rig.agent / "other").exists()
    assert rig.journal.history() == []


def test_a_note_about_the_process_check_does_not_block(rig: Rig) -> None:
    rig.status = LiveStatus(live=False, process_check=False)

    checked = rig.engine.check(plan_of(create(rig.agent / "a")))

    assert checked.notes == [NO_PROCESS_CHECK]
    assert checked.cautions == []


def test_what_an_adapter_says_may_be_in_use_is_a_caution_not_a_note(rig: Rig) -> None:
    rig.status = LiveStatus(live=False, warnings=["Codex is running, and it may write over what is written here."])

    checked = rig.engine.check(plan_of(create(rig.agent / "a")))

    assert checked.cautions == ["Codex is running, and it may write over what is written here."]
    assert checked.notes == []


def test_a_failed_check_after_the_write_restores_every_file(rig: Rig) -> None:
    existing = rig.agent / "config.toml"
    existing.write_text("before")
    before = tree(rig.agent)
    rig.problems = ["the server list no longer parses"]

    with pytest.raises(WriteFailed) as caught:
        rig.engine.apply(plan_of(replace(existing, b"after"), create(rig.agent / "new" / "a", b"a")))

    assert caught.value.code == "VERIFY_FAILED"
    assert "no longer parses" in str(caught.value)
    assert tree(rig.agent) == before
    (op,) = rig.journal.history()
    assert (op.status, op.error) == ("rolled_back", "the server list no longer parses")


def test_an_action_that_fails_halfway_restores_the_ones_before(rig: Rig) -> None:
    first = rig.agent / "a"
    first.write_text("before")
    before = tree(rig.agent)
    broken = FileAction(kind="sqlite", path=rig.agent / "no.sqlite", sql=[("INSERT INTO nope VALUES (1)", ())])

    with pytest.raises(WriteFailed) as caught:
        rig.engine.apply(plan_of(replace(first, b"after"), broken))

    assert caught.value.code == "INTERNAL_ERROR"
    assert tree(rig.agent) == before
    assert rig.journal.history()[0].status == "rolled_back"


def test_a_rollback_that_cannot_finish_marks_the_operation_failed_and_names_the_files(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig.problems = ["bad"]

    def broken(_op_id: str) -> None:
        raise SnapshotError("could not restore /agent/a")

    monkeypatch.setattr(rig.snapshots, "restore", broken)
    with pytest.raises(WriteFailed) as caught:
        rig.engine.apply(plan_of(create(rig.agent / "a")))

    assert "could not restore /agent/a" in str(caught.value)
    assert rig.journal.history()[0].status == "failed"
    assert rig.snapshots.folder(rig.journal.history()[0].id).exists()  # kept for a person to look at


def test_the_write_lock_is_held_while_the_plan_runs(rig: Rig) -> None:
    held: list[bool] = []

    def verify(_plan: WritePlan) -> list[str]:
        try:
            WriteLock(rig.data / "run" / "write.lock", wait_seconds=0.05).__enter__()
        except WriteLockBusy:
            held.append(True)
        return []

    rig.engine.verify = verify
    rig.engine.apply(plan_of(create(rig.agent / "a")))

    assert held == [True]
    with WriteLock(rig.data / "run" / "write.lock", wait_seconds=0.05):
        pass


def crash_after_actions(rig: Rig, plan: WritePlan) -> str:
    """Leave the disk as a crash would: snapshot taken, journal says applying, files changed, nothing else done."""
    from tether.engine.executor import execute

    snapshot = rig.snapshots.take("01CRASH", plan.actions, NOW)
    rig.journal.start(plan, NOW, op_id=snapshot.op_id)
    for action in plan.actions:
        execute(action)
    return snapshot.op_id


def test_an_operation_cut_off_by_a_crash_is_rolled_back_at_the_next_start(rig: Rig) -> None:
    existing = rig.agent / "config.toml"
    existing.write_text("before")
    before = tree(rig.agent)
    op_id = crash_after_actions(rig, plan_of(replace(existing, b"after"), create(rig.agent / "new" / "a", b"a")))
    assert tree(rig.agent) != before

    recovered = rig.engine.recover()

    assert [(op.id, op.status, op.error) for op in recovered] == [(op_id, "rolled_back", "interrupted")]
    assert tree(rig.agent) == before
    assert rig.engine.recover() == []


def test_a_crash_with_a_damaged_snapshot_is_failed_and_lists_the_files_to_check(rig: Rig) -> None:
    existing = rig.agent / "config.toml"
    existing.write_text("before")
    op_id = crash_after_actions(rig, plan_of(replace(existing, b"after")))
    (rig.snapshots.folder(op_id) / "manifest.json").write_text("{")

    (op,) = rig.engine.recover()

    assert op.status == "failed"
    assert str(existing) in (op.error or "")
    assert "interrupted" in (op.error or "")


def test_a_plan_built_just_before_the_engine_clock_stops_expires(rig: Rig) -> None:
    plan = plan_of(create(rig.agent / "a"))
    rig.now = NOW + timedelta(minutes=11)

    with pytest.raises(PlanRefused) as caught:
        rig.engine.apply(plan)

    assert caught.value.code == "PLAN_EXPIRED"


MB = 1024 * 1024


def test_a_plan_says_how_much_its_snapshot_copies(rig: Rig) -> None:
    folder = rig.agent / "side"
    folder.mkdir()
    (folder / "one").write_bytes(b"1" * 3_000)
    (folder / "link").symlink_to(rig.agent)
    (rig.agent / "config").write_bytes(b"c" * 500)
    delete = FileAction(kind="delete", path=folder, expected_hash=state_of(folder))
    plan = plan_of(delete, replace(rig.agent / "config", b"x" * 9_000), create(rig.agent / "new", b"y" * 9_000))

    needed = rig.engine.check(plan).snapshot_bytes

    assert needed == 3_500
    done = rig.engine.apply(plan)
    copies = rig.snapshots.folder(done.id) / "files"
    assert sum(path.stat().st_size for path in copies.iterdir()) == needed


def test_a_disk_without_room_for_the_snapshot_refuses_the_plan_before_anything_is_written(rig: Rig) -> None:
    big = rig.agent / "big"
    big.write_bytes(b"b" * 2 * MB)
    plan = plan_of(FileAction(kind="delete", path=big, expected_hash=state_of(big)))
    rig.free = 9 * MB

    for attempt in (rig.engine.check, rig.engine.apply):
        with pytest.raises(PlanRefused, match=r"needs 2\.0 MB, and .* has 9\.0 MB free") as refused:
            attempt(plan)
        assert refused.value.code == "NO_SPACE"
    assert (big.is_file(), rig.snapshots.ids(), rig.journal.history()) == (True, [], [])

    rig.free = 11 * MB
    assert rig.engine.apply(plan).status == "applied"


def test_a_full_disk_does_not_stop_a_change_that_copies_nothing(rig: Rig) -> None:
    rig.free = 0
    assert rig.engine.apply(plan_of(create(rig.agent / "new", b"n"))).status == "applied"
