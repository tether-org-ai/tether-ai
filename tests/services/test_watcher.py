import json
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from watchfiles import Change

from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.identity import Profile
from tether.index.db import open_index
from tether.services.events import INDEX_CHANGED, EventBus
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
    watcher, _, home, _ = world
    found = targets_of(watcher.scanner.registry.adapters.values())
    assert {t.profile.kind for t in found} == {"config-dir", "desktop-account"}
    cli = next(t for t in found if t.profile.kind == "config-dir")
    assert home / ".claude" in cli.paths
    assert home / ".claude.json" in cli.paths


def test_a_changed_transcript_is_rescanned_alone_and_announced(world: tuple[Watcher, EventBus, Path, Scanner]) -> None:
    watcher, bus, home, scanner = world
    targets = targets_of(watcher.scanner.registry.adapters.values())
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
    watcher, bus, home, _ = world
    targets = targets_of(watcher.scanner.registry.adapters.values())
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


def test_a_live_flag_is_cleared_on_a_quiet_tick_once_the_window_has_passed(
    world: tuple[Watcher, EventBus, Path, Scanner],
) -> None:
    watcher, _, _home, scanner = world
    clock = {"now": 1000.0}
    watcher.clock = lambda: clock["now"]
    profile_id = "claude:~/.claude"
    key = next(iter(scanner.repo.session_fingerprints(profile_id)))
    scanner.repo.set_live([key], True)
    scanner.conn.commit()
    watcher._last_scan[profile_id] = clock["now"]

    assert watcher.clear_stale_live_flags() is None, "inside the window nothing is rescanned"
    assert scanner.repo.live_keys(profile_id) == {key}
    clock["now"] += 10.5
    report = watcher.clear_stale_live_flags()
    assert report is not None
    assert scanner.repo.live_keys(profile_id) == set(), "the session file is old, so the flag is cleared"
    assert watcher.clear_stale_live_flags() is None, "nothing live is left to look at"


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
