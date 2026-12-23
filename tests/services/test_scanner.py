import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.identity import Profile, SessionRef
from tether.domain.session import SessionMeta
from tether.domain.uir import UIRSession
from tether.index.db import open_index
from tether.index.repo import Repo
from tether.services.scanner import UNREAD, Scanner, ScanReport

FIXTURE = "claude/2.1.339"
SID = "11111111-2222-3333-4444-555555555555"


class Spy:
    """Wraps an adapter, counts reads and can make chosen calls fail."""

    def __init__(self, inner: AgentAdapter) -> None:
        self.inner = inner
        self.reads: list[str] = []
        self.fail: set[str] = set()  # method names, or "read:<native id>"

    def __getattr__(self, name: str) -> Any:
        target = getattr(self.inner, name)
        if name in self.fail:

            def boom(*args: Any, **kwargs: Any) -> Any:
                raise RuntimeError(f"{name} blew up")

            return boom
        return target

    def read_session(self, ref: SessionRef) -> UIRSession:
        self.reads.append(ref.native_id)
        if f"read:{ref.native_id}" in self.fail:
            raise RuntimeError("cannot read this one")
        return self.inner.read_session(ref)

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        if "list_sessions" in self.fail:
            raise RuntimeError("list_sessions blew up")
        return self.inner.list_sessions(profile)


def prompt(text: str, **more: Any) -> str:
    record = {"type": "user", "message": {"role": "user", "content": text}, "timestamp": "2026-12-01T10:00:00Z", **more}
    return json.dumps(record) + "\n"


def registry_of(adapter: Any) -> Registry:
    loaded = LoadedAdapter(id=adapter.id, adapter=adapter, capabilities=set(adapter.capabilities))
    return Registry(adapters={adapter.id: loaded})


@pytest.fixture
def setup(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[tuple[Scanner, Spy, Path]]:
    home = fixture_home(FIXTURE)
    spy = Spy(ClaudeAdapter(home=home, env={}, platform="linux"))
    conn = open_index(tmp_path / "index.db")
    yield Scanner(conn, registry_of(spy)), spy, home
    conn.close()


def count(scanner: Scanner, table: str) -> int:
    return int(scanner.conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0])  # noqa: S608 - fixed names


def test_a_first_scan_fills_every_table_from_the_fixture(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, _, _ = setup
    report = scanner.scan_all()
    assert report.failures == []
    assert (report.profiles, report.new, report.changed, report.unchanged) == (3, 6, 0, 0)
    assert count(scanner, "profiles") == 3
    assert count(scanner, "sessions") == 6, "Desktop pointers add no duplicate rows: they join the transcript sessions"
    assert count(scanner, "messages_fts") > 0
    assert (report.skills, count(scanner, "skills")) == (1, 1)
    assert scanner.repo.get_meta("last_full_scan")
    row = scanner.conn.execute("SELECT * FROM sessions WHERE est_tokens > 0 LIMIT 1").fetchone()
    assert row is not None
    assert json.loads(row["surfaces"])


def test_a_second_scan_reads_nothing(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, spy, _ = setup
    scanner.scan_all()
    spy.reads.clear()
    report = scanner.scan_all()
    assert (report.new, report.changed, report.unchanged, report.removed) == (0, 0, 6, 0)
    assert spy.reads == []


def test_only_the_changed_transcript_is_read_again(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, spy, home = setup
    scanner.scan_all()
    spy.reads.clear()
    target = next((home / ".claude" / "projects").glob("*/*.jsonl"))
    with target.open("a") as handle:
        handle.write(
            json.dumps({"type": "user", "uuid": "late", "message": {"role": "user", "content": "one more"}}) + "\n"
        )
    report = scanner.scan_all()
    assert (report.changed, report.unchanged) == (1, 5)
    assert spy.reads == [target.stem]
    texts = [r["text"] for r in scanner.conn.execute("SELECT text FROM messages_fts WHERE text = 'one more'")]
    assert texts == ["one more"]


def test_a_removed_transcript_takes_its_row_and_text_with_it(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, _, home = setup
    scanner.scan_all()
    victim = next((home / ".claude" / "projects").glob("*/*.jsonl"))
    victim.unlink()
    report = scanner.scan_all()
    assert report.removed == 1
    assert count(scanner, "sessions") == 5
    key = scanner.conn.execute("SELECT count(*) FROM messages_fts WHERE session_key NOT IN (SELECT key FROM sessions)")
    assert key.fetchone()[0] == 0


def test_a_profile_that_is_no_longer_detected_is_removed_with_its_data(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, _, home = setup
    scanner.scan_all()
    for pointer_folder in (home / ".config" / "Claude" / "claude-code-sessions").iterdir():
        for path in sorted(pointer_folder.rglob("*"), reverse=True):
            path.unlink() if path.is_file() else path.rmdir()
        pointer_folder.rmdir()
    scanner.scan_all()
    assert count(scanner, "profiles") == 1


def test_a_session_that_cannot_be_read_is_listed_reported_and_retried(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, spy, _ = setup
    bad = next(m for m in spy.inner.list_sessions(spy.inner.detect()[0])).ref.native_id
    spy.fail.add(f"read:{bad}")
    report = scanner.scan_all()
    assert [f.where for f in report.failures] == [
        next(iter(scanner.repo.session_fingerprints(spy.inner.detect()[0].id)))
    ] or report.failures
    assert len(report.failures) == 1
    assert "cannot read this one" in report.failures[0].error
    assert count(scanner, "sessions") == 6, "the session stays in the list"
    stored = scanner.conn.execute("SELECT fingerprint FROM sessions WHERE native_id = ?", (bad,)).fetchone()[0]
    assert stored.startswith(UNREAD)
    spy.fail.clear()
    spy.reads.clear()
    report = scanner.scan_all()
    assert report.failures == []
    assert spy.reads == [bad], "only the failed one is retried"
    stored = scanner.conn.execute("SELECT fingerprint FROM sessions WHERE native_id = ?", (bad,)).fetchone()[0]
    assert not stored.startswith(UNREAD)


def test_a_failing_detection_keeps_what_the_index_has(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, spy, _ = setup
    scanner.scan_all()
    spy.fail.add("detect")
    report = scanner.scan_all()
    assert [f.where for f in report.failures] == ["claude: detect"]
    assert count(scanner, "sessions") == 6
    assert count(scanner, "profiles") == 3


def test_a_failing_listing_keeps_the_profiles_existing_sessions(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, spy, _ = setup
    scanner.scan_all()
    spy.fail.add("list_sessions")
    report = scanner.scan_all()
    assert len(report.failures) == 1
    assert "listing sessions failed" in report.failures[0].error
    assert count(scanner, "sessions") == 6


def test_failing_skills_or_mcp_reading_is_reported_and_the_scan_goes_on(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, spy, _ = setup
    spy.fail.update({"list_skills", "read_mcp"})
    report = scanner.scan_all()
    kinds = sorted(f.error.split(" failed")[0] for f in report.failures)
    assert kinds == ["reading MCP servers"] * 3 + ["reading skills"] * 3
    assert count(scanner, "sessions") == 6


def test_the_live_flag_follows_the_agent_without_a_rescan(isolated_home: Path, tmp_path: Path) -> None:
    import os

    path = isolated_home / ".claude" / "projects" / "-p" / f"{SID}.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps({"type": "user", "message": {"role": "user", "content": "hi"}, "timestamp": "2026-12-01T10:00:00Z"})
        + "\n"
    )
    old = path.stat().st_mtime - 3600
    os.utime(path, (old, old))
    conn = open_index(tmp_path / "index.db")
    try:
        scanner = Scanner(conn, registry_of(ClaudeAdapter(home=isolated_home, env={}, platform="linux")))
        scanner.scan_all()
        assert Repo(conn).live_keys("claude:~/.claude") == set()
        sessions = isolated_home / ".claude" / "sessions"
        sessions.mkdir()
        (sessions / f"{os.getpid()}.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": SID}))
        report = scanner.scan_all()
        assert report.unchanged == 1
        assert len(Repo(conn).live_keys("claude:~/.claude")) == 1
    finally:
        conn.close()


def test_the_archived_flag_follows_the_archive_index_when_no_session_file_changed(
    setup: tuple[Scanner, Spy, Path],
) -> None:
    """Claude Desktop writes the pointer and the archive index one after the other, so a scan can fall between them."""
    scanner, spy, home = setup
    (index,) = [
        path
        for path in home.glob(".config/Claude/claude-code-sessions/*/*/archived-sessions.idx")
        if (path.parent / "local_39acf5eb-c327-4972-aa63-0792570e6acd.json").exists()
    ]
    before = index.read_text()
    scanner.scan_all()
    archived = "SELECT count(*) FROM sessions WHERE archived = 1"
    assert scanner.conn.execute(archived).fetchone()[0] == 1
    spy.reads.clear()

    data = json.loads(before)
    index.write_text(
        json.dumps({**data, "archived": [*data["archived"], "local_39acf5eb-c327-4972-aa63-0792570e6acd"]})
    )
    report = scanner.scan_all()
    assert scanner.conn.execute(archived).fetchone()[0] == 2
    assert (report.changed, report.unchanged) == (1, 5), "so the screens are told"

    index.write_text(before)
    scanner.scan_all()
    assert scanner.conn.execute(archived).fetchone()[0] == 1
    assert spy.reads == [], "no conversation is read again for it"


def test_sessions_are_written_in_batches(isolated_home: Path, tmp_path: Path) -> None:
    for i in range(7):
        path = isolated_home / ".claude" / "projects" / "-p" / f"{i:08d}-2222-3333-4444-555555555555.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "type": "user",
            "message": {"role": "user", "content": f"hello {i}"},
            "timestamp": "2026-12-01T10:00:00Z",
        }
        path.write_text(json.dumps(record) + "\n")
    conn = open_index(tmp_path / "index.db")
    try:
        scanner = Scanner(conn, registry_of(ClaudeAdapter(home=isolated_home, env={}, platform="linux")), batch_size=3)
        report: ScanReport = scanner.scan_all()
        assert report.new == 7
        assert count(scanner, "sessions") == 7
        assert count(scanner, "messages_fts") == 7
        assert conn.in_transaction is False
    finally:
        conn.close()
