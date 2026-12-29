"""What deleting a Codex session takes away: its rollout, its name in the index, and its row in Codex's database."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from tests.adapters.codex.rollouts import SESSION, Rollout
from tests.adapters.codex.test_adapter import adapter_for, age, only_profile
from tether.domain.operations import FileAction

OTHER = "02b37aa7-0000-7000-8000-000000000002"


def home_with_two(tmp_path: Path) -> Path:
    root = tmp_path / ".codex"
    age(Rollout(root).user("one").path)
    age(Rollout(root, OTHER, folder="sessions/2026/12/14").user("two").path)
    lines = [
        {"id": SESSION, "thread_name": "First", "updated_at": "2026-12-13T16:00:00Z"},
        {"id": OTHER, "thread_name": "Second", "updated_at": "2026-12-14T16:00:00Z"},
    ]
    (root / "session_index.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return root


def plan_for(tmp_path: Path, native_id: str = SESSION) -> list[FileAction]:
    adapter = adapter_for(tmp_path)
    profile = only_profile(adapter)
    meta = next(m for m in adapter.list_sessions(profile) if m.ref.native_id == native_id)
    return adapter.plan_delete(meta)


def test_the_rollout_goes_and_the_other_sessions_names_stay_as_they_were(tmp_path: Path) -> None:
    root = home_with_two(tmp_path)
    index_before = (root / "session_index.jsonl").read_text().splitlines(keepends=True)

    actions = plan_for(tmp_path)

    by_path = {a.path: a for a in actions}
    assert set(by_path) == {next(root.glob(f"sessions/**/*{SESSION}.jsonl")), root / "session_index.jsonl"}
    assert by_path[next(root.glob(f"sessions/**/*{SESSION}.jsonl"))].kind == "delete"
    index = by_path[root / "session_index.jsonl"]
    assert (index.kind, index.content) == ("replace", index_before[1].encode())


def test_a_session_with_no_name_leaves_the_index_alone(tmp_path: Path) -> None:
    root = home_with_two(tmp_path)
    (root / "session_index.jsonl").unlink()

    assert [a.kind for a in plan_for(tmp_path)] == ["delete"]


def test_a_thread_row_in_codexs_database_is_removed_too(tmp_path: Path) -> None:
    root = home_with_two(tmp_path)
    with closing(sqlite3.connect(root / "state_5.sqlite")) as conn:
        conn.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, title TEXT)")
        conn.executemany("INSERT INTO threads VALUES (?, ?)", [(SESSION, "one"), (OTHER, "two")])
        conn.commit()

    actions = plan_for(tmp_path)

    (database,) = [a for a in actions if a.kind == "sqlite"]
    assert database.path == root / "state_5.sqlite"
    assert database.sql == [("DELETE FROM threads WHERE id = ?", (SESSION,))]


def test_a_database_without_the_row_or_the_table_is_left_alone(tmp_path: Path) -> None:
    root = home_with_two(tmp_path)
    with closing(sqlite3.connect(root / "state_5.sqlite")) as conn:
        conn.execute("CREATE TABLE unrelated (x TEXT)")
        conn.commit()

    assert "sqlite" not in [a.kind for a in plan_for(tmp_path)]


def rename_plan(tmp_path: Path, title: str) -> list[FileAction]:
    adapter = adapter_for(tmp_path)
    meta = next(m for m in adapter.list_sessions(only_profile(adapter)) if m.ref.native_id == SESSION)
    return adapter.plan_rename(meta, title)


def test_rename_appends_a_line_to_the_index_and_keeps_the_others(tmp_path: Path) -> None:
    root = home_with_two(tmp_path)
    before = (root / "session_index.jsonl").read_bytes()

    (action,) = rename_plan(tmp_path, "New name")

    assert (action.kind, action.path) == ("replace", root / "session_index.jsonl")
    assert action.content is not None
    assert action.content.startswith(before)
    assert json.loads(action.content[len(before) :]) | {"updated_at": ""} == {
        "id": SESSION,
        "thread_name": "New name",
        "updated_at": "",
    }


def test_rename_creates_the_index_when_there_is_none(tmp_path: Path) -> None:
    root = home_with_two(tmp_path)
    (root / "session_index.jsonl").unlink()

    (action,) = rename_plan(tmp_path, "First")

    assert (action.kind, action.path) == ("create", root / "session_index.jsonl")


def test_rename_updates_the_name_in_codexs_database_when_the_row_has_one(tmp_path: Path) -> None:
    root = home_with_two(tmp_path)
    with closing(sqlite3.connect(root / "state_5.sqlite")) as conn:
        conn.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, name TEXT)")
        conn.execute("INSERT INTO threads VALUES (?, 'old')", (SESSION,))
        conn.commit()

    actions = rename_plan(tmp_path, "New name")

    (database,) = [a for a in actions if a.kind == "sqlite"]
    assert database.sql == [("UPDATE threads SET name = ? WHERE id = ?", ("New name", SESSION))]


def test_a_rename_changes_the_fingerprint_so_the_new_name_is_indexed(tmp_path: Path) -> None:
    root = home_with_two(tmp_path)

    def seen() -> dict[str, tuple[str | None, str]]:
        adapter = adapter_for(tmp_path)
        return {m.ref.native_id: (m.title, m.fingerprint) for m in adapter.list_sessions(only_profile(adapter))}

    before = seen()
    (action,) = rename_plan(tmp_path, "New name")
    assert action.content is not None
    (root / "session_index.jsonl").write_bytes(action.content)

    after = seen()
    assert after[SESSION][0] == "New name"
    assert after[SESSION][1] != before[SESSION][1]
    assert after[OTHER] == before[OTHER]


def test_the_row_of_the_desktop_apps_own_list_is_removed_too(tmp_path: Path) -> None:
    """The desktop app lists sessions from a catalog of its own, and seldom compares it with what is on disk."""
    root = home_with_two(tmp_path)
    catalog = root / "sqlite" / "codex.db"
    catalog.parent.mkdir()
    with closing(sqlite3.connect(catalog)) as conn:
        conn.execute(
            "CREATE TABLE local_thread_catalog (host_id TEXT, thread_id TEXT, PRIMARY KEY (host_id, thread_id))"
        )
        rows = [("local", SESSION), ("local", OTHER), ("chatgpt:me", SESSION)]
        conn.executemany("INSERT INTO local_thread_catalog VALUES (?, ?)", rows)
        conn.commit()

    (action,) = [a for a in plan_for(tmp_path) if a.kind == "sqlite"]

    assert action.path == catalog
    assert action.sql == [("DELETE FROM local_thread_catalog WHERE host_id = 'local' AND thread_id = ?", (SESSION,))]


def test_the_name_index_is_marked_as_a_file_codex_adds_lines_to(tmp_path: Path) -> None:
    home_with_two(tmp_path)

    assert [(a.path.name, a.log) for a in plan_for(tmp_path) if a.kind == "replace"] == [("session_index.jsonl", True)]


def test_planning_leaves_no_file_next_to_codexs_databases(tmp_path: Path) -> None:
    root = home_with_two(tmp_path)
    with closing(sqlite3.connect(root / "state_5.sqlite")) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, title TEXT, name TEXT)")
        conn.execute("INSERT INTO threads VALUES (?, 'one', 'First')", (SESSION,))
        conn.commit()
    before = sorted(p.name for p in root.iterdir())
    adapter = adapter_for(tmp_path)
    meta = next(m for m in adapter.list_sessions(only_profile(adapter)) if m.ref.native_id == SESSION)

    assert "sqlite" in {a.kind for a in adapter.plan_delete(meta)}
    assert "sqlite" in {a.kind for a in adapter.plan_rename(meta, "New name")}

    assert sorted(p.name for p in root.iterdir()) == before


def test_two_sessions_leave_together_with_one_change_to_each_shared_file(tmp_path: Path) -> None:
    root = home_with_two(tmp_path)
    kept = json.dumps({"id": "someone-else", "thread_name": "Third"}) + "\n"
    with (root / "session_index.jsonl").open("a") as index:
        index.write(kept)
    with closing(sqlite3.connect(root / "state_5.sqlite")) as conn:
        conn.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, title TEXT)")
        conn.executemany("INSERT INTO threads VALUES (?, ?)", [(SESSION, "one"), (OTHER, "two"), ("x", "three")])
        conn.commit()
    adapter = adapter_for(tmp_path)

    actions = adapter.plan_delete(*adapter.list_sessions(only_profile(adapter)))

    assert [a.kind for a in actions] == ["delete", "delete", "replace", "sqlite"]
    assert actions[2].content == kept.encode()
    assert sorted(values for _text, values in actions[3].sql or []) == sorted([(SESSION,), (OTHER,)])
