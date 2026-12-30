import json
import sqlite3
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from watchfiles import Change

from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.opencode.adapter import Adapter as OpenCodeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.identity import Profile
from tether.index.db import open_index
from tether.services.events import INDEX_CHANGED, WATCHER_RECOVERED, EventBus
from tether.services.scanner import Scanner
from tether.services.watcher import Target, Watcher, route, targets_of

FIXTURE = "claude/2.1.339"
SID = "11111111-2222-3333-4444-555555555555"


def profile(pid: str, kind: str, root: Path) -> Profile:
    return Profile(id=pid, agent="claude", kind=kind, root=root)  # type: ignore[arg-type]


def changed(*paths: Path) -> set[tuple[Any, str]]:
    return {(Change.modified, str(p)) for p in paths}


def test_a_change_is_routed_to_the_profile_whose_folder_holds_it(tmp_path: Path) -> None:
    one, two = tmp_path / "one", tmp_path / "two"
    targets = [
        Target(profile("a", "config-dir", one), "claude", (one,)),
        Target(profile("b", "config-dir", two), "claude", (two,)),
    ]
    assert route(changed(one / "projects" / "x.jsonl"), targets) == {"a"}
    assert route(changed(one / "x", two / "y"), targets) == {"a", "b"}
    assert route(changed(tmp_path / "elsewhere"), targets) == set()


def test_a_single_watched_file_is_owned_by_exactly_that_file(tmp_path: Path) -> None:
    state = tmp_path / ".claude.json"
    target = Target(profile("a", "config-dir", tmp_path / ".claude"), "claude", (state,))
    assert route(changed(state), [target]) == {"a"}
    assert route(changed(tmp_path / ".claude.json.lock"), [target]) == set()


def test_a_desktop_pointer_change_also_rescans_the_transcript_store_profile(tmp_path: Path) -> None:
    store, desktop = tmp_path / ".claude", tmp_path / "desktop"
    targets = [
        Target(profile("claude:~/.claude", "config-dir", store), "claude", (store,)),
        Target(profile("claude:desktop/a/o", "desktop-account", desktop), "claude", (desktop,)),
    ]
    assert route(changed(desktop / "local_x.json"), targets) == {"claude:~/.claude", "claude:desktop/a/o"}
    assert route(changed(store / "projects" / "t.jsonl"), targets) == {"claude:~/.claude"}


@pytest.fixture
def world(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[tuple[Watcher, EventBus, Path, Scanner]]:
    home = fixture_home(FIXTURE)
    adapter = ClaudeAdapter(home=home, env={}, platform="linux")
    registry = Registry(adapters={"claude": LoadedAdapter("claude", adapter, set(adapter.capabilities))})
    conn = open_index(tmp_path / "index.db")
    scanner = Scanner(conn, registry)
    scanner.scan_all()
    bus = EventBus()
    yield Watcher(scanner, bus, debounce_ms=50), bus, home, scanner
    conn.close()


def test_targets_cover_the_profile_folders_and_the_account_file(world: tuple[Watcher, EventBus, Path, Scanner]) -> None:
    _, _, home, scanner = world
    found = targets_of(scanner.registry.adapters.values())
    assert {t.profile.kind for t in found} == {"config-dir", "desktop-account"}
    cli = next(t for t in found if t.profile.kind == "config-dir")
    assert home / ".claude" in cli.paths
    assert home / ".claude.json" in cli.paths


def test_a_changed_transcript_is_rescanned_alone_and_announced(world: tuple[Watcher, EventBus, Path, Scanner]) -> None:
    watcher, bus, home, scanner = world
    targets = targets_of(scanner.registry.adapters.values())
    transcript = next((home / ".claude" / "projects").glob("*/*.jsonl"))
    with transcript.open("a") as handle:
        record = {"type": "user", "uuid": "late", "message": {"role": "user", "content": "watched text"}}
        handle.write(json.dumps(record) + "\n")
    with bus.subscribe() as events:
        report = watcher.handle(changed(transcript), targets)
        assert report is not None
        assert (report.changed, report.new, report.removed) == (1, 0, 0)
        event = events.get(0.5)
    assert event is not None
    assert event.type == INDEX_CHANGED
    assert event.data["changed"] == 1
    assert event.data["profiles"] == ["claude:~/.claude"]
    hits = scanner.conn.execute("SELECT count(*) FROM messages_fts WHERE text = 'watched text'").fetchone()[0]
    assert hits == 1


def test_a_change_that_alters_nothing_publishes_nothing(world: tuple[Watcher, EventBus, Path, Scanner]) -> None:
    watcher, bus, home, scanner = world
    targets = targets_of(scanner.registry.adapters.values())
    with bus.subscribe() as events:
        assert watcher.handle(changed(home / ".claude" / "projects"), targets) is not None
        assert events.get(0.05) is None
        assert watcher.handle(changed(home / "unrelated.txt"), targets) is None


def test_the_loop_handles_each_batch_the_watch_function_yields(world: tuple[Watcher, EventBus, Path, Scanner]) -> None:
    watcher, bus, home, _ = world
    transcript = next((home / ".claude" / "projects").glob("*/*.jsonl"))
    seen: dict[str, Any] = {}

    def fake_watch(*roots: str, **options: Any) -> Iterator[set[tuple[Any, str]]]:
        seen["roots"], seen["options"] = roots, options
        transcript.write_text(
            transcript.read_text()
            + json.dumps({"type": "user", "uuid": "z", "message": {"role": "user", "content": "x"}})
            + "\n"
        )
        yield set()  # a quiet tick
        yield changed(transcript)

    watcher.watch_fn = fake_watch
    with bus.subscribe() as events:
        watcher.run(threading.Event())
        assert events.get(0.5) is not None
    assert str(home / ".claude") in seen["roots"]
    assert seen["options"]["yield_on_timeout"] is True


def test_a_file_that_appears_or_is_replaced_is_watched_anew(world: tuple[Watcher, EventBus, Path, Scanner]) -> None:
    watcher, _, home, _ = world
    account = home / ".claude.json"
    text = account.read_text()
    account.unlink()
    watched: list[bool] = []
    handled: list[set[str]] = []

    def write_anew() -> None:
        beside = home / "claude.json.new"
        beside.write_text(text)
        beside.replace(account)

    def nothing() -> None:
        pass

    steps = [write_anew, write_anew, nothing]

    def fake_watch(*roots: str, **options: Any) -> Iterator[set[tuple[Any, str]]]:
        watched.append(str(account) in roots)
        steps[len(watched) - 1]()
        yield set()

    real = watcher.handle

    def handle(changes: Any, targets: Any, scanner: Any = None) -> Any:
        handled.append({path for _, path in changes})
        return real(changes, targets, scanner)

    watcher.watch_fn = fake_watch
    watcher.handle = handle  # type: ignore[method-assign]
    watcher.run(threading.Event())

    assert watched == [False, True, True]
    assert handled == [{str(account)}, {str(account)}], "what changed before it was watched is read too"


def test_only_the_database_of_a_folder_with_much_else_is_watched(fixture_home: Callable[..., Path]) -> None:
    home = fixture_home("opencode/2.5.1")
    adapter = OpenCodeAdapter(home=home, env={})

    (target,) = targets_of([LoadedAdapter("opencode", adapter, set(adapter.capabilities))])

    root = home / ".local" / "share" / "opencode"
    assert target.owns(root / "opencode.db-wal"), "though it is not there now"
    assert target.owns(home / ".config" / "opencode" / "skills" / "one" / "SKILL.md")
    assert not target.owns(root / "log" / "opencode.log")


def test_a_real_file_change_reaches_the_index_through_the_watcher(isolated_home: Path, tmp_path: Path) -> None:
    transcript = isolated_home / ".claude" / "projects" / "-p" / f"{SID}.jsonl"
    transcript.parent.mkdir(parents=True)
    first = {"type": "user", "message": {"role": "user", "content": "first"}, "timestamp": "2026-12-01T10:00:00Z"}
    transcript.write_text(json.dumps(first) + "\n")
    adapter = ClaudeAdapter(home=isolated_home, env={}, platform="linux")
    registry = Registry(adapters={"claude": LoadedAdapter("claude", adapter, set(adapter.capabilities))})
    conn = open_index(tmp_path / "index.db")
    try:
        scanner = Scanner(conn, registry)
        scanner.scan_all()
        bus = EventBus()
        watcher = Watcher(
            scanner,
            bus,
            debounce_ms=50,
            scanner_factory=lambda: Scanner(open_index(tmp_path / "index.db"), registry),
        )
        with bus.subscribe() as events:
            watcher.start()
            event = None
            try:
                # The watcher starts watching a moment after start() returns, and a write before that is missed
                # (the server scans once, then watches). Keep writing until one is seen.
                for attempt in range(40):
                    later = {
                        "type": "user",
                        "message": {"role": "user", "content": "second"},
                        "timestamp": f"2026-12-01T10:{attempt:02d}:00Z",
                    }
                    with transcript.open("a") as handle:
                        handle.write(json.dumps(later) + "\n")
                    event = events.get(0.5)
                    if event is not None:
                        break
            finally:
                watcher.stop()
        assert event is not None, "the watcher saw no change within 20 seconds"
        assert event.type == INDEX_CHANGED
        assert conn.execute("SELECT count(*) FROM messages_fts WHERE text = 'second'").fetchone()[0] >= 1
    finally:
        conn.close()


def test_text_that_was_put_off_is_read_on_a_later_tick_and_announced(
    world: tuple[Watcher, EventBus, Path, Scanner], monkeypatch: pytest.MonkeyPatch
) -> None:
    watcher, bus, home, scanner = world
    due: list[set[str]] = [set(), {"claude:~/.claude"}]
    monkeypatch.setattr(scanner, "due", lambda: due.pop(0) if due else set())
    transcript = next((home / ".claude" / "projects").glob("*/*.jsonl"))
    with transcript.open("a") as handle:
        handle.write(json.dumps({"type": "user", "uuid": "q", "message": {"role": "user", "content": "late"}}) + "\n")

    def quiet(*roots: str, **options: Any) -> Iterator[set[tuple[Any, str]]]:
        yield set()
        assert scanner.conn.execute("SELECT count(*) FROM messages_fts WHERE text = 'late'").fetchone()[0] == 0
        yield set()

    watcher.watch_fn = quiet
    with bus.subscribe() as events:
        watcher.run(threading.Event())
        event = events.get(0.5)
    assert event is not None
    assert (event.type, event.data["changed"]) == (INDEX_CHANGED, 1)
    assert scanner.conn.execute("SELECT count(*) FROM messages_fts WHERE text = 'late'").fetchone()[0] == 1


def test_a_failing_watch_falls_back_to_full_scans_and_says_so(world: tuple[Watcher, EventBus, Path, Scanner]) -> None:
    watcher, bus, home, _scanner = world
    transcript = next((home / ".claude" / "projects").glob("*/*.jsonl"))
    with transcript.open("a") as handle:
        handle.write(json.dumps({"type": "user", "uuid": "q", "message": {"role": "user", "content": "late"}}) + "\n")

    def broken(*roots: str, **options: Any) -> Iterator[set[tuple[Any, str]]]:
        raise OSError("inotify watch limit reached")
        yield set()  # pragma: no cover - makes this a generator

    db_path = _scanner.conn.execute("PRAGMA database_list").fetchone()[2]
    watcher.scanner_factory = lambda: Scanner(open_index(Path(db_path)), _scanner.registry)
    watcher.watch_fn = broken
    watcher.fallback_interval = 0.05
    stop = threading.Event()
    with bus.subscribe() as events:
        runner = threading.Thread(target=watcher.run, args=(stop,))
        runner.start()
        try:
            first, second = events.get(5), events.get(5)
        finally:
            stop.set()
            runner.join(5)
    assert first is not None
    assert first.type == "watcher.degraded"
    assert second is not None
    assert second.type == INDEX_CHANGED
    assert second.data["changed"] == 1


def test_a_failed_watch_is_tried_again_and_says_so_when_it_works(
    world: tuple[Watcher, EventBus, Path, Scanner],
) -> None:
    """One transient error must not leave file watching off until the app restarts."""
    watcher, bus, home, scanner = world
    transcript = next((home / ".claude" / "projects").glob("*/*.jsonl"))
    attempts: list[int] = []

    def flaky(*roots: str, **options: Any) -> Iterator[set[tuple[Any, str]]]:
        attempts.append(1)
        if len(attempts) == 1:
            raise sqlite3.DatabaseError("database disk image is malformed")
        yield set()  # a quiet tick: watching works
        with transcript.open("a") as handle:
            handle.write(json.dumps({"type": "user", "uuid": "r", "message": {"role": "user", "content": "x"}}) + "\n")
        yield changed(transcript)

    db_path = scanner.conn.execute("PRAGMA database_list").fetchone()[2]
    opened: list[Scanner] = []

    def factory() -> Scanner:
        opened.append(Scanner(open_index(Path(db_path)), scanner.registry))
        return opened[-1]

    watcher.scanner_factory = factory
    watcher.watch_fn = flaky
    watcher.fallback_interval = 0.02
    watcher.retry_interval = 0.1
    stop = threading.Event()
    with bus.subscribe() as events:
        runner = threading.Thread(target=watcher.run, args=(stop,))
        runner.start()
        try:
            seen: list[str] = []
            while WATCHER_RECOVERED not in seen:
                event = events.get(5)
                assert event is not None, seen
                seen.append(event.type)
            changes = events.get(5)
        finally:
            stop.set()
            runner.join(5)
    assert seen[0] == "watcher.degraded"
    assert not watcher.degraded
    assert len(opened) == 2  # the second attempt has a connection of its own
    assert changes is not None
    assert changes.type == INDEX_CHANGED


def test_a_scanner_that_cannot_be_opened_is_tried_again(world: tuple[Watcher, EventBus, Path, Scanner]) -> None:
    watcher, bus, _home, scanner = world
    calls: list[int] = []

    def factory() -> Scanner:
        calls.append(1)
        if len(calls) == 1:
            raise sqlite3.OperationalError("database is locked")
        return scanner

    def quiet(*roots: str, **options: Any) -> Iterator[set[tuple[Any, str]]]:
        yield set()

    watcher.scanner_factory = factory
    watcher.watch_fn = quiet
    watcher.retry_interval = 0.05
    with bus.subscribe() as events:
        watcher.run(threading.Event())
        types = [e.type for e in iter(lambda: events.get(0.05), None)]
    assert types == ["watcher.degraded", "watcher.recovered"]
    assert len(calls) == 2


def test_a_watcher_that_meets_a_damaged_index_asks_for_a_repair_and_goes_on_watching(
    world: tuple[Watcher, EventBus, Path, Scanner],
) -> None:
    watcher, _, _, scanner = world
    stop = threading.Event()
    asked: list[Exception] = []
    watched: list[int] = []

    def watch(*_: Any, **__: Any) -> Iterator[set[Any]]:
        watched.append(1)
        if len(watched) == 1:
            raise sqlite3.DatabaseError("database disk image is malformed")
        stop.set()
        yield set()

    def repair(error: Exception) -> bool:
        asked.append(error)
        return True

    again = Watcher(scanner, watcher.bus, watch_fn=watch, repair=repair, fallback_interval=60, retry_interval=60)
    again.run(stop)

    assert [str(e) for e in asked] == ["database disk image is malformed"]
    assert len(watched) == 2
    assert not again.degraded
