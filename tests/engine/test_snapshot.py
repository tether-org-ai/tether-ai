"""Snapshots: the copy taken before a write, which rollback and undo restore (SDD 8.2)."""

import errno
import json
import os
import sqlite3
import stat
from pathlib import Path

import pytest

from tether.domain.credentials import CredentialAccessError
from tether.domain.operations import FileAction
from tether.engine.files import ABSENT, state_of
from tether.engine.snapshot import SnapshotError, SnapshotStore

from .plans import NOW, create

OP = "01J0"


@pytest.fixture
def store(tmp_path: Path) -> SnapshotStore:
    return SnapshotStore(tmp_path / "data" / "snapshots")


@pytest.fixture
def agent(tmp_path: Path) -> Path:
    folder = tmp_path / "agent"
    folder.mkdir()
    return folder


def write(path: Path, content: bytes = b"before\n", mode: int = 0o644) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    path.chmod(mode)
    os.utime(path, ns=(1_000_000_000, 1_000_000_000))
    return path


def tree(folder: Path) -> dict[str, tuple[str, int]]:
    """Every path under a folder with what it holds and its mode, to compare before and after."""
    found = {}
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            found[str(path.relative_to(folder))] = (f"-> {path.readlink()}", 0)
        else:
            held = path.read_text() if path.is_file() else "folder"
            found[str(path.relative_to(folder))] = (held, stat.S_IMODE(path.stat().st_mode))
    return found


def replace(path: Path, content: bytes = b"after\n") -> FileAction:
    return FileAction(kind="replace", path=path, content=content, expected_hash=state_of(path))


def delete(path: Path) -> FileAction:
    return FileAction(kind="delete", path=path, expected_hash=state_of(path))


def test_a_snapshot_is_private_and_can_be_read_back(store: SnapshotStore, agent: Path) -> None:
    path = write(agent / "config.toml", mode=0o644)

    taken = store.take(OP, [replace(path)], NOW)

    (entry,) = taken.entries
    assert (entry.path, entry.kind, entry.mode, entry.sha256_before) == (path, "file", 0o644, state_of(path))
    assert store.load(OP) == taken
    blob = store.folder(OP) / str(entry.blob)
    assert blob.read_bytes() == b"before\n"
    assert stat.S_IMODE(blob.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.folder(OP).stat().st_mode) == 0o700
    assert stat.S_IMODE((store.folder(OP) / "manifest.json").stat().st_mode) == 0o600
    assert store.size(OP) > len(b"before\n")


def test_restore_puts_back_the_bytes_mode_and_time_of_a_replaced_file(store: SnapshotStore, agent: Path) -> None:
    path = write(agent / "config.toml", mode=0o640)
    store.take(OP, [replace(path)], NOW)
    path.write_bytes(b"after\n")
    path.chmod(0o600)

    store.restore(OP)

    assert path.read_bytes() == b"before\n"
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
    assert path.stat().st_mtime_ns == 1_000_000_000


def test_restore_removes_what_the_write_created_with_the_folders_it_needed(store: SnapshotStore, agent: Path) -> None:
    path = agent / "sessions" / "2026" / "rollout.jsonl"

    taken = store.take(OP, [create(path)], NOW)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"new\n")
    store.restore(OP)

    assert [(e.path, e.kind) for e in taken.entries] == [
        (agent / "sessions", "missing"),
        (agent / "sessions" / "2026", "missing"),
        (path, "missing"),
    ]
    assert tree(agent) == {}


def test_a_folder_the_write_made_is_kept_when_something_else_is_in_it_now(store: SnapshotStore, agent: Path) -> None:
    path = agent / "day" / "ours.jsonl"
    store.take(OP, [create(path)], NOW)
    path.parent.mkdir()
    path.write_bytes(b"ours\n")
    (agent / "day" / "theirs.jsonl").write_bytes(b"theirs\n")

    store.restore(OP)

    assert list(tree(agent)) == ["day", "day/theirs.jsonl"]


def test_a_deleted_folder_comes_back_as_it_was(store: SnapshotStore, agent: Path) -> None:
    write(agent / "skill" / "SKILL.md", b"a skill\n")
    write(agent / "skill" / "scripts" / "run.sh", b"#!/bin/sh\n", mode=0o755)
    (agent / "skill" / "empty").mkdir()
    (agent / "skill" / "latest").symlink_to("scripts/run.sh")
    before = tree(agent)

    store.take(OP, [delete(agent / "skill")], NOW)
    for path in sorted((agent / "skill").rglob("*"), reverse=True):
        path.rmdir() if path.is_dir() and not path.is_symlink() else path.unlink()
    (agent / "skill").rmdir()
    store.restore(OP)

    assert tree(agent) == before


def test_a_folder_replaced_by_a_copy_comes_back_without_what_the_copy_brought(
    store: SnapshotStore, agent: Path
) -> None:
    write(agent / "skill" / "SKILL.md", b"old\n")
    before = tree(agent)

    store.take(OP, [delete(agent / "skill"), FileAction(kind="copytree", path=agent / "skill", target=agent)], NOW)
    for path in sorted((agent / "skill").rglob("*"), reverse=True):
        path.rmdir() if path.is_dir() and not path.is_symlink() else path.unlink()
    write(agent / "skill" / "SKILL.md", b"new\n")
    write(agent / "skill" / "scripts" / "run.sh", b"echo\n")
    store.restore(OP)

    assert tree(agent) == before


def test_a_write_through_a_link_keeps_the_link(store: SnapshotStore, agent: Path, tmp_path: Path) -> None:
    real = write(tmp_path / "dotfiles" / "claude.json")
    link = agent / ".claude.json"
    link.symlink_to(real)

    taken = store.take(OP, [replace(link)], NOW)
    real.write_bytes(b"after\n")
    store.restore(OP)

    assert [e.path for e in taken.entries] == [real]
    assert link.is_symlink()
    assert link.read_bytes() == b"before\n"


def test_deleting_a_link_keeps_only_the_link(store: SnapshotStore, agent: Path, tmp_path: Path) -> None:
    real = write(tmp_path / "shared-skill" / "SKILL.md").parent
    link = agent / "skill"
    link.symlink_to(real)

    taken = store.take(OP, [delete(link)], NOW)
    link.unlink()
    store.restore(OP)

    assert [(e.path, e.kind) for e in taken.entries] == [(link, "symlink")]
    assert link.resolve() == real


def test_a_database_is_copied_and_restored_through_sqlite(store: SnapshotStore, agent: Path) -> None:
    path = agent / "state.sqlite"
    running = sqlite3.connect(path, isolation_level=None)
    running.execute("PRAGMA journal_mode=WAL")
    running.execute("CREATE TABLE threads (id TEXT)")
    running.execute("INSERT INTO threads VALUES ('one')")

    taken = store.take(OP, [FileAction(kind="sqlite", path=path, sql=[("DELETE FROM threads", ())])], NOW)
    running.execute("DELETE FROM threads")
    store.restore(OP)

    assert taken.entries[0].kind == "sqlite"
    assert running.execute("SELECT id FROM threads").fetchall() == [("one",)]
    running.close()


def test_the_state_after_the_write_is_recorded_for_undo(store: SnapshotStore, agent: Path) -> None:
    changed, removed = write(agent / "a"), write(agent / "b")
    store.take(OP, [replace(changed), delete(removed), create(agent / "made" / "c")], NOW)
    changed.write_bytes(b"after\n")
    removed.unlink()
    write(agent / "made" / "c", b"new\n")

    after = {entry.path.name: entry.sha256_after for entry in store.record_after(OP).entries}

    assert after == {"a": state_of(changed), "b": ABSENT, "made": None, "c": state_of(agent / "made" / "c")}
    assert store.load(OP).entries[1].sha256_after == ABSENT


@pytest.mark.parametrize("name", ["auth.json", ".credentials.json", "server.pem"])
def test_a_credential_file_is_never_copied(store: SnapshotStore, agent: Path, name: str) -> None:
    secret = write(agent / name, b"not-a-real-token\n")
    (agent / "innocent").symlink_to(secret)
    write(agent / "folder" / name)
    actions = [
        FileAction(kind="replace", path=secret, content=b"x", expected_hash="0"),
        FileAction(kind="replace", path=agent / "innocent", content=b"x", expected_hash="0"),
        FileAction(kind="delete", path=agent / "folder", expected_hash="0"),
        FileAction(kind="copytree", path=agent / "copy", target=agent / "folder"),
    ]

    for action in actions:
        with pytest.raises(CredentialAccessError):
            store.take(OP, [create(agent / "first"), action], NOW)
        assert not store.folder(OP).exists()


def test_a_damaged_snapshot_restores_nothing(store: SnapshotStore, agent: Path) -> None:
    first, second = write(agent / "a"), write(agent / "b", b"second\n")
    taken = store.take(OP, [replace(first), replace(second)], NOW)
    first.write_bytes(b"after\n")
    second.write_bytes(b"after\n")
    (store.folder(OP) / str(taken.entries[1].blob)).write_bytes(b"damaged")

    with pytest.raises(SnapshotError, match=str(second)):
        store.restore(OP)

    assert first.read_bytes() == b"after\n"


def test_a_missing_or_unreadable_snapshot_is_an_error(store: SnapshotStore, agent: Path) -> None:
    with pytest.raises(SnapshotError):
        store.load("nope")
    store.take(OP, [create(agent / "a")], NOW)
    (store.folder(OP) / "manifest.json").write_text(json.dumps({"format": 99}))
    with pytest.raises(SnapshotError):
        store.load(OP)

    store.delete(OP)

    assert not store.folder(OP).exists()


def test_a_file_the_write_never_made_needs_nothing_put_back_even_where_nothing_can_be_removed(
    store: SnapshotStore, agent: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On a read-only mount even an unlink of a file that is not there fails; that is not a file left behind."""
    store.take(OP, [create(agent / "sessions" / "a.json")], NOW)

    def read_only(self: Path, missing_ok: bool = False) -> None:
        raise OSError(errno.EROFS, "Read-only file system", str(self))

    monkeypatch.setattr(Path, "unlink", read_only)
    store.restore(OP)
