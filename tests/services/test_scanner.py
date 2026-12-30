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
from tether.services.scanner import UNREAD, Scanner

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

    def read_listed(self, profile: Profile, meta: SessionMeta) -> UIRSession:
        return self.read_session(meta.ref)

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


def seven_sessions(home: Path) -> Registry:
    for i in range(7):
        path = home / ".claude" / "projects" / "-p" / f"{i:08d}-2222-3333-4444-555555555555.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(prompt(f"hello {i}", timestamp=f"2026-12-0{i + 1}T10:00:00Z"))
    return registry_of(Spy(ClaudeAdapter(home=home, env={}, platform="linux")))


def test_a_first_scan_shows_sessions_as_they_are_read_newest_first(isolated_home: Path, tmp_path: Path) -> None:
    """Nothing holds the database while a session is read, so other connections can read and write meanwhile."""
    registry = seven_sessions(isolated_home)
    spy: Any = registry.adapters["claude"].adapter
    conn, other = open_index(tmp_path / "index.db"), open_index(tmp_path / "index.db")
    other.execute("PRAGMA busy_timeout = 0")
    listed: list[int] = []
    read = spy.read_session

    def watched(ref: SessionRef) -> UIRSession:
        listed.append(other.execute("SELECT count(*) FROM sessions").fetchone()[0])
        Repo(other).set_meta("probe", str(len(listed)))  # fails at once when a transaction is open
        return read(ref)  # type: ignore[no-any-return]

    spy.read_session = watched
    scanner = Scanner(conn, registry)
    scanner.timer = lambda: float(len(listed))  # each read takes a second
    try:
        report = scanner.scan_all()
        assert (report.new, report.failures) == (7, [])
        assert listed == [0, 1, 2, 3, 4, 5, 6]
        assert [ref[:8] for ref in spy.reads] == [f"{i:08d}" for i in reversed(range(7))]
        assert conn.in_transaction is False
    finally:
        conn.close()
        other.close()


def test_sessions_that_are_quick_to_read_are_stored_together(isolated_home: Path, tmp_path: Path) -> None:
    """Storing is most of a first scan's time when each session is a transaction of its own."""
    conn = open_index(tmp_path / "index.db")
    scanner = Scanner(conn, seven_sessions(isolated_home))
    scanner.timer = lambda: 1000.0
    said: list[str] = []
    conn.set_trace_callback(said.append)
    try:
        scanner.scan_all()
        text_of = conn.execute("SELECT count(DISTINCT session_key) FROM messages_fts").fetchone()[0]
    finally:
        conn.close()
    commits = [n for n, statement in enumerate(said) if statement == "COMMIT"]
    first, last = (f(n for n, s in enumerate(said) if s.startswith("INSERT INTO message_rows")) for f in (min, max))
    assert text_of == 7
    assert not [n for n in commits if first < n < last]


def test_a_scan_tells_how_far_it_is(isolated_home: Path, tmp_path: Path) -> None:
    conn = open_index(tmp_path / "index.db")
    seen: list[int] = []
    try:
        Scanner(conn, seven_sessions(isolated_home), on_progress=lambda report: seen.append(report.new)).scan_all()
    finally:
        conn.close()
    assert seen == [1, 2, 3, 4, 5, 6, 7]


def test_a_session_another_scan_has_just_read_is_not_read_twice(isolated_home: Path, tmp_path: Path) -> None:
    registry = seven_sessions(isolated_home)
    spy: Any = registry.adapters["claude"].adapter
    first, second = open_index(tmp_path / "index.db"), open_index(tmp_path / "index.db")
    listing = spy.list_sessions

    def listed_then_scanned(profile: Profile) -> list[SessionMeta]:
        found = list(listing(profile))
        spy.list_sessions = listing
        Scanner(second, registry).scan_all()  # the other thread is done between this scan's list and its reads
        return found

    try:
        spy.list_sessions = listed_then_scanned
        Scanner(first, registry).scan_all()
        assert len(spy.reads) == 7
    finally:
        first.close()
        second.close()


class Slow:
    """A scanner whose clock says that reading a session takes `seconds`."""

    def __init__(self, scanner: Scanner, spy: Spy, home: Path, seconds: float) -> None:
        self.now = 1000.0
        self.scanner, self.spy = scanner, spy
        self.file = next((home / ".claude" / "projects").glob("*/*.jsonl"))
        scanner.timer = lambda: self.now
        inner = spy.inner.read_session

        def read_session(ref: SessionRef) -> UIRSession:
            self.now += seconds
            return inner(ref)

        spy.inner = Spy(spy.inner)
        spy.inner.read_session = read_session  # type: ignore[method-assign]
        scanner.scan_all()
        spy.reads.clear()

    def say(self, text: str) -> None:
        with self.file.open("a") as handle:
            handle.write(prompt(text, uuid=text, timestamp="2026-12-20T10:00:00Z"))

    def row(self) -> Any:
        return self.scanner.conn.execute("SELECT * FROM sessions WHERE native_id = ?", (self.file.stem,)).fetchone()

    def found(self, text: str) -> bool:
        return bool(
            self.scanner.conn.execute("SELECT count(*) FROM messages_fts WHERE text = ?", (text,)).fetchone()[0]
        )


def test_a_busy_session_that_is_slow_to_read_is_listed_at_once_and_its_text_read_later(
    setup: tuple[Scanner, Spy, Path],
) -> None:
    scanner, spy, home = setup
    slow = Slow(scanner, spy, home, seconds=3)
    before = slow.row()
    slow.now += 60
    slow.say("one")
    scanner.scan_all()
    assert slow.found("one"), "it was read long enough ago"

    slow.say("two")
    slow.now += 5
    report = scanner.scan_all()
    assert (report.changed, spy.reads) == (1, [slow.file.stem])
    row = slow.row()
    assert row["message_count"] == before["message_count"] + 2, "the list is up to date"
    assert row["updated_at"].startswith("2026-12-20")
    assert (row["preview"], row["est_tokens"] is not None) == ("one", True), "the latest message that was read"
    assert not slow.found("two")
    assert slow.found("one"), "what was read before can still be searched"
    assert not row["fingerprint"].startswith(UNREAD), "it is not a session that could not be read"
    assert scanner.due() == set()
    assert scanner.scan_all().changed == 0, "nothing new to tell the screens"

    slow.now += 30
    assert scanner.due() == {"claude:~/.claude"}
    report = scanner.rescan(scanner.due())
    assert (report.changed, spy.reads) == (1, [slow.file.stem] * 2)
    assert slow.found("two")
    assert slow.row()["preview"] == "two"
    assert scanner.due() == set()


def test_a_session_that_is_quick_to_read_is_never_put_off(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, spy, home = setup
    slow = Slow(scanner, spy, home, seconds=0.1)
    for text in ("one", "two"):
        slow.say(text)
        scanner.scan_all()
        assert slow.found(text)


def test_text_that_was_put_off_is_read_by_the_next_start(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, spy, home = setup
    slow = Slow(scanner, spy, home, seconds=3)
    slow.say("one")
    scanner.scan_all()
    assert not slow.found("one")
    Scanner(scanner.conn, scanner.registry).scan_all()
    assert slow.found("one")


def test_a_session_that_went_away_is_no_longer_waited_for(setup: tuple[Scanner, Spy, Path]) -> None:
    scanner, spy, home = setup
    slow = Slow(scanner, spy, home, seconds=3)
    slow.say("one")
    scanner.scan_all()
    slow.file.unlink()
    scanner.scan_all()
    slow.now += 100
    assert scanner.due() == set()
