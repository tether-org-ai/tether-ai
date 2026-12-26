"""Rollouts Codex compressed to `.jsonl.zst` are the same sessions, read and changed like any other."""

from pathlib import Path

import pytest

from tests.adapters.codex.rollouts import SESSION, Rollout, compress
from tests.adapters.codex.test_adapter import OTHER, adapter_for, age, only_profile
from tests.adapters.codex.test_thread_row import COLUMNS, database
from tether.adapters.codex import adapter as adapter_module
from tether.adapters.codex.adapter import Adapter
from tether.adapters.sdk.jsonl import DamagedFile
from tether.domain.session import SessionMeta


def a_session(root: Path, native_id: str = SESSION, **meta: str) -> Path:
    rollout = Rollout(root, native_id, **meta).user("Fix the login bug").call("c1", cmd="ls").output("c1", "a.py")
    path = rollout.reply("Fixed.").path
    age(path, 8 * 86_400)
    return path


def listed(adapter: Adapter) -> dict[str, SessionMeta]:
    return {m.ref.native_id: m for m in adapter.list_sessions(only_profile(adapter))}


def test_a_compressed_session_is_listed_and_read_like_the_plain_one(tmp_path: Path) -> None:
    path = a_session(tmp_path / ".codex")
    adapter = adapter_for(tmp_path)
    plain = listed(adapter)[SESSION]
    messages = adapter.read_session(plain.ref).messages

    compressed = compress(path)

    found = listed(adapter)[SESSION]
    same = {"ref", "title", "cwd", "created_at", "updated_at", "message_count", "models", "surfaces", "account_uuid"}
    assert found.model_dump(include=same) == plain.model_dump(include=same)
    assert not found.archived
    assert [s.path for s in found.sources] == [compressed]
    assert adapter.read_session(found.ref).messages == messages
    assert adapter.resume_command(found.ref) == f"codex resume {SESSION}"
    assert only_profile(adapter).account == adapter_for(tmp_path).detect()[0].account


def test_the_account_is_known_when_every_session_is_compressed(tmp_path: Path) -> None:
    compress(a_session(tmp_path / ".codex", creator_account_id="acc-7"))

    account = only_profile(adapter_for(tmp_path)).account

    assert account is not None
    assert account.account_uuid == "acc-7"


def test_an_archived_session_stays_archived_when_it_is_compressed(tmp_path: Path) -> None:
    compress(age_of(Rollout(tmp_path / ".codex", folder="archived_sessions").user("old").path))

    assert listed(adapter_for(tmp_path))[SESSION].archived


def age_of(path: Path) -> Path:
    age(path)
    return path


def test_the_plain_file_counts_when_both_are_there(tmp_path: Path) -> None:
    path = a_session(tmp_path / ".codex")
    compress(path, keep=True)

    (found,) = adapter_for(tmp_path).list_sessions(only_profile(adapter_for(tmp_path)))

    assert [s.path for s in found.sources] == [path]


def test_a_session_compressed_while_the_list_is_read_is_still_listed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, gone = a_session(tmp_path / ".codex"), a_session(tmp_path / ".codex", OTHER)
    adapter = adapter_for(tmp_path)
    profile = only_profile(adapter)
    compressed = compress(path)
    gone.unlink()
    monkeypatch.setattr(adapter_module, "rollouts", lambda _root: iter([(path, False), (gone, False)]))

    (found,) = adapter.list_sessions(profile)

    assert [s.path for s in found.sources] == [compressed]


@pytest.mark.parametrize("cut", ["half", "nothing left"])
def test_a_damaged_compressed_file_hides_no_other_session_and_says_so_when_read(tmp_path: Path, cut: str) -> None:
    root = tmp_path / ".codex"
    a_session(root)
    damaged = compress(a_session(root, OTHER))
    body = damaged.read_bytes()
    damaged.write_bytes(body[: len(body) // 2] if cut == "half" else b"not zstd at all")

    adapter = adapter_for(tmp_path)
    found = listed(adapter)

    assert set(found) == {SESSION, OTHER}
    assert found[SESSION].title == "Fix the login bug"
    with pytest.raises(DamagedFile, match="damaged"):
        adapter.read_session(found[OTHER].ref)


def test_delete_takes_both_files_so_the_session_does_not_come_back(tmp_path: Path) -> None:
    path = a_session(tmp_path / ".codex")
    compressed = compress(path, keep=True)
    adapter = adapter_for(tmp_path)

    actions = adapter.plan_delete(listed(adapter)[SESSION])

    assert [(a.kind, a.path) for a in actions] == [("delete", path), ("delete", compressed)]


def test_delete_finds_a_session_compressed_since_it_was_listed(tmp_path: Path) -> None:
    path = a_session(tmp_path / ".codex")
    adapter = adapter_for(tmp_path)
    meta = listed(adapter)[SESSION]
    compressed = compress(path)

    assert [(a.kind, a.path) for a in adapter.plan_delete(meta)] == [("delete", compressed)]


@pytest.mark.parametrize("listed_first", [True, False])
def test_an_edit_writes_the_plain_file_and_removes_the_compressed_one(tmp_path: Path, listed_first: bool) -> None:
    path = a_session(tmp_path / ".codex")
    adapter = adapter_for(tmp_path)
    meta, message = listed(adapter)[SESSION], adapter.read_session(listed(adapter)[SESSION].ref).messages[0].id
    (as_plain,), _ = adapter.plan_edit(meta, message, "New words", 0)
    compressed = compress(path)

    (create, delete), role = adapter.plan_edit(
        meta if listed_first else listed(adapter)[SESSION], message, "New words", 0
    )

    assert role == "user"
    assert (create.kind, create.path, create.content) == ("create", path, as_plain.content)
    assert (delete.kind, delete.path) == ("delete", compressed), "as Codex does before it adds to such a session"


def test_a_fork_of_a_compressed_session_is_a_plain_rollout(tmp_path: Path) -> None:
    root = tmp_path / ".codex"
    compress(a_session(root))
    database(root, COLUMNS)
    adapter = adapter_for(tmp_path)

    draft = adapter.plan_fork(listed(adapter)[SESSION], OTHER, set(), set(), "Copy")

    created = next(a for a in draft.actions if a.kind == "create" and a.path.name.startswith("rollout-"))
    assert created.path.name.endswith(f"{OTHER}.jsonl")
    assert created.content is not None
    assert created.content.startswith(b"{")
    (row,) = [a for a in draft.actions if a.kind == "sqlite"]
    assert row.sql is not None
    assert str(created.path) in row.sql[0][1]
