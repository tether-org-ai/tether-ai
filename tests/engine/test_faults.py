"""Fault injection (SDD 8.8, AC-10): kill the engine at every point; the disk ends applied or exactly as it began."""

import json
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from tether.engine import faults
from tether.engine.faults import FaultInjected

from .plans import create, plan_of
from .test_engine import Rig
from .test_engine import replace as replace_action
from .test_snapshot import tree, write

CRASH = 70  # the exit code of a simulated crash

SCRIPT = """
import json, os, sys
from pathlib import Path
from tether.domain.operations import FileAction, LiveStatus
from tether.engine.engine import Engine
from tether.engine.files import state_of
from tether.engine.journal import Journal
from tether.engine.snapshot import SnapshotStore
from tether.infra import history_db
from tests.engine.plans import NOW, create, plan_of

agent, data, problems = Path(sys.argv[1]), Path(sys.argv[2]), json.loads(sys.argv[3])
conn = history_db.connect(data / "history.db")
engine = Engine(
    journal=Journal(conn), snapshots=SnapshotStore(data / "snapshots"), lock_path=data / "run" / "write.lock",
    roots=[agent], live=lambda _g: LiveStatus(live=False), verify=lambda _p: problems, clock=lambda: NOW,
)
config, skill = agent / "config.toml", agent / "skill"
plan = plan_of(
    FileAction(kind="replace", path=config, content=b"after", expected_hash=state_of(config)),
    FileAction(kind="delete", path=skill, expected_hash=state_of(skill)),
    create(agent / "sessions" / "2026" / "a.jsonl", b"new"),
)
try:
    engine.apply(plan)
except Exception:
    sys.exit(3)
"""


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    write(made.agent / "config.toml", b"before", mode=0o640)
    write(made.agent / "skill" / "SKILL.md", b"a skill")
    write(made.agent / "skill" / "run.sh", b"#!/bin/sh", mode=0o755)
    yield made
    made.conn.close()


def run_apply(rig: Rig, fault: str | None, problems: list[str] | None = None) -> int:
    env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": "."}
    if fault:
        env |= {"TETHER_FAULT": fault, "TETHER_DEV": "1"}
    done = subprocess.run(  # noqa: S603 - this interpreter, running the script above
        [sys.executable, "-c", SCRIPT, str(rig.agent), str(rig.data), json.dumps(problems or [])],
        env=env,
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.returncode


def points_of_a_normal_apply(rig: Rig) -> list[str]:
    seen: list[str] = []
    with faults.trace_into(seen):
        rig.engine.apply(
            plan_of(
                replace_action(rig.agent / "config.toml", b"after"),
                create(rig.agent / "new" / "a", b"a"),
            )
        )
    return seen


def test_the_engine_names_every_step_it_can_be_stopped_at(rig: Rig) -> None:
    assert points_of_a_normal_apply(rig) == [
        "after_snapshot",
        "after_start",
        "after_action:1",
        "after_action:2",
        "after_record",
        "before_commit",
    ]


def test_the_hook_does_nothing_unless_dev_mode_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TETHER_FAULT", "after_start")
    monkeypatch.delenv("TETHER_DEV", raising=False)
    faults.hit("after_start")

    monkeypatch.setenv("TETHER_DEV", "1")
    with pytest.raises(FaultInjected):
        faults.hit("after_start")
    faults.hit("after_snapshot")  # another point


POINTS = [
    "after_snapshot",
    "after_start",
    "after_action:1",
    "after_action:2",
    "after_action:3",
    "after_record",
    "before_commit",
]


@pytest.mark.parametrize("point", POINTS)
def test_a_crash_at_every_point_ends_with_the_disk_as_it_began(rig: Rig, point: str) -> None:
    before = tree(rig.agent)

    assert run_apply(rig, f"{point}:exit") == CRASH
    recovered = rig.engine.recover()

    assert tree(rig.agent) == before
    assert [op.status for op in recovered] == ([] if point == "after_snapshot" else ["rolled_back"])
    assert rig.engine.recover() == []


@pytest.mark.parametrize("point", POINTS)
def test_an_error_at_every_point_ends_with_the_disk_as_it_began(rig: Rig, point: str) -> None:
    before = tree(rig.agent)

    assert run_apply(rig, f"{point}:raise") == 3

    assert tree(rig.agent) == before
    assert [op.status for op in rig.journal.history()] == ([] if point == "after_snapshot" else ["rolled_back"])


def test_a_crash_while_rolling_back_is_finished_at_the_next_start(rig: Rig) -> None:
    before = tree(rig.agent)

    assert run_apply(rig, "in_rollback:exit", problems=["the result does not parse"]) == CRASH
    (op,) = rig.engine.recover()

    assert tree(rig.agent) == before
    assert op.status == "rolled_back"


def test_a_run_with_no_fault_ends_applied(rig: Rig) -> None:
    assert run_apply(rig, None) == 0

    assert (rig.agent / "config.toml").read_text() == "after"
    assert not (rig.agent / "skill").exists()
    assert [op.status for op in rig.journal.history()] == ["applied"]
