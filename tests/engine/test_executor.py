"""The executor: each kind of action, written so a crash never leaves half a file (SDD 8.3)."""

import os
import sqlite3
import stat
from pathlib import Path

import pytest

from tether.domain.operations import FileAction
from tether.engine.executor import WriteLock, WriteLockBusy, execute
from tether.engine.files import state_of
from tether.engine.guards import PlanRefused


@pytest.fixture
def root(tmp_path: Path) -> Path:
    folder = tmp_path / "agent"
    folder.mkdir()
    return folder


def test_create_writes_a_new_private_file_and_the_folders_it_needs(root: Path) -> None:
    path = root / "sessions" / "2026" / "rollout.jsonl"

    execute(FileAction(kind="create", path=path, content=b"one\n"))

    assert path.read_bytes() == b"one\n"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert [p.name for p in path.parent.iterdir()] == ["rollout.jsonl"]  # no temporary file left


def test_replace_keeps_the_mode_and_a_link(root: Path, tmp_path: Path) -> None:
    real = tmp_path / "dotfiles" / "config.toml"
    real.parent.mkdir()
    real.write_text("before")
    real.chmod(0o640)
    link = root / "config.toml"
    link.symlink_to(real)

    execute(FileAction(kind="replace", path=link, content=b"after", expected_hash="-"))

    assert link.is_symlink()
    assert real.read_bytes() == b"after"
    assert stat.S_IMODE(real.stat().st_mode) == 0o640


def test_a_write_that_fails_leaves_the_original_and_no_temporary_file(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = root / "config.toml"
    path.write_text("original")

    def broken(_fd: int) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "fsync", broken)
    with pytest.raises(OSError, match="disk full"):
        execute(FileAction(kind="replace", path=path, content=b"new", expected_hash="-"))

    assert path.read_text() == "original"
    assert [p.name for p in root.iterdir()] == ["config.toml"]


def test_delete_removes_a_file_a_folder_and_only_the_link_of_a_link(root: Path, tmp_path: Path) -> None:
    (root / "a").write_text("x")
    (root / "folder" / "inner").mkdir(parents=True)
    (root / "folder" / "inner" / "b").write_text("y")
    shared = tmp_path / "shared"
    shared.mkdir()
    (root / "link").symlink_to(shared)

    for name in ("a", "folder", "link"):
        execute(FileAction(kind="delete", path=root / name, expected_hash="-"))

    assert list(root.iterdir()) == []
    assert shared.is_dir()


def test_mkdir_and_symlink(root: Path) -> None:
    execute(FileAction(kind="mkdir", path=root / "a" / "b"))
    execute(FileAction(kind="mkdir", path=root / "a" / "b"))
    execute(FileAction(kind="symlink", path=root / "a" / "link", target=root / "a" / "b"))

    assert (root / "a" / "link").resolve() == root / "a" / "b"


def test_copytree_arrives_whole_or_not_at_all(root: Path, tmp_path: Path) -> None:
    source = tmp_path / "skill"
    (source / "scripts").mkdir(parents=True)
    (source / "SKILL.md").write_text("a skill")
    (source / "scripts" / "run.sh").write_text("#!/bin/sh")
    (source / "latest").symlink_to("scripts/run.sh")
    before = state_of(source)

    execute(FileAction(kind="copytree", path=root / "skills" / "copy", target=source))

    assert state_of(root / "skills" / "copy") == before
    assert [p.name for p in (root / "skills").iterdir()] == ["copy"]


def test_sql_runs_in_one_transaction(root: Path) -> None:
    path = root / "state.sqlite"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()
    good = ("INSERT INTO t VALUES (?)", (1,))

    with pytest.raises(sqlite3.Error):
        execute(FileAction(kind="sqlite", path=path, sql=[good, ("INSERT INTO nope VALUES (1)", ())]))
    assert sqlite3.connect(path).execute("SELECT count(*) FROM t").fetchone() == (0,)

    execute(FileAction(kind="sqlite", path=path, sql=[good]))
    assert sqlite3.connect(path).execute("SELECT count(*) FROM t").fetchone() == (1,)


def test_a_database_in_use_counts_as_a_live_agent(root: Path) -> None:
    path = root / "state.sqlite"
    holder = sqlite3.connect(path, isolation_level=None)
    holder.execute("CREATE TABLE t (id INTEGER)")
    holder.execute("BEGIN IMMEDIATE")

    with pytest.raises(PlanRefused) as caught:
        execute(FileAction(kind="sqlite", path=path, sql=[("INSERT INTO t VALUES (1)", ())]), busy_seconds=0.1)

    assert caught.value.code == "LIVE_TARGET"
    holder.close()


def test_two_writers_never_run_at_once(tmp_path: Path) -> None:
    path = tmp_path / "run" / "write.lock"

    with WriteLock(path):
        with pytest.raises(WriteLockBusy):
            WriteLock(path, wait_seconds=0.1).__enter__()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with WriteLock(path, wait_seconds=0.1):
        pass
