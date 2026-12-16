import threading
import time
from typing import Any

import anyio
from fastapi.testclient import TestClient

from tests.api.conftest import Api
from tests.api.test_login import GOOD
from tether.api.events import event_stream, frame
from tether.services.events import INDEX_CHANGED, JOB_DONE, WARNING, WATCHER_DEGRADED, Event, EventBus


def wait_until(condition: Any, seconds: float = 5.0) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("condition not reached")


def collect(
    bus: EventBus,
    alive: Any,
    disconnected: Any = None,
    *,
    poll: float = 0.01,
    keepalive: float = 0.05,
    limit: int = 100,
) -> list[str]:
    async def never() -> bool:
        return False

    async def run() -> list[str]:
        frames: list[str] = []
        async for piece in event_stream(
            bus, alive=alive, disconnected=disconnected or never, poll=poll, keepalive=keepalive
        ):
            frames.append(piece)
            if len(frames) >= limit:
                break
        return frames

    return anyio.run(run)


def test_a_frame_is_one_event_line_and_one_json_data_line() -> None:
    text = frame(Event(INDEX_CHANGED, {"new": 2, "note": "line one\nline two"}))
    assert text == 'event: index.changed\ndata: {"new":2,"note":"line one\\nline two"}\n\n'
    assert text.count("\n") == 3, "a newline inside the data cannot break the framing"


def test_the_stream_opens_with_a_retry_hint_and_a_ready_event() -> None:
    bus = EventBus()
    frames = collect(bus, alive=lambda: False)
    assert frames[0] == "retry: 3000\n\n"
    assert frames[1].startswith("event: ready\n")


def test_events_published_while_reading_come_out_in_order() -> None:
    bus = EventBus()
    seen: list[str] = []
    alive = {"yes": True}

    def watch() -> None:
        seen.extend(collect(bus, alive=lambda: alive["yes"], limit=5))

    reader = threading.Thread(target=watch, daemon=True)
    reader.start()
    wait_until(lambda: bus.subscribers == 1)
    for event in (Event(INDEX_CHANGED, {"n": 1}), Event(JOB_DONE, {"id": "7"}), Event(WARNING, {"code": "x"})):
        bus.publish(event)
    reader.join(5)
    assert [f.split("\n")[0] for f in seen[2:5]] == ["event: index.changed", "event: job.done", "event: warning"]


def test_a_stream_that_is_idle_sends_keepalive_comments() -> None:
    frames = collect(EventBus(), alive=lambda: True, keepalive=0.03, limit=4)
    assert ": keepalive\n\n" in frames


def test_the_stream_ends_and_unsubscribes_when_the_sign_in_is_gone() -> None:
    bus = EventBus()
    state = {"alive": True}
    finished = threading.Event()

    def watch() -> None:
        collect(bus, alive=lambda: state["alive"])
        finished.set()

    threading.Thread(target=watch, daemon=True).start()
    wait_until(lambda: bus.subscribers == 1)
    state["alive"] = False
    assert finished.wait(5), "the stream did not end"
    wait_until(lambda: bus.subscribers == 0)


def test_the_stream_ends_and_unsubscribes_when_the_reader_leaves() -> None:
    bus = EventBus()
    gone = {"yes": False}

    async def disconnected() -> bool:
        return gone["yes"]

    finished = threading.Event()

    def watch() -> None:
        collect(bus, alive=lambda: True, disconnected=disconnected)
        finished.set()

    threading.Thread(target=watch, daemon=True).start()
    wait_until(lambda: bus.subscribers == 1)
    gone["yes"] = True
    bus.publish(Event(INDEX_CHANGED))  # wakes the reader, which then sees that nobody is there
    assert finished.wait(5)
    wait_until(lambda: bus.subscribers == 0)


def test_a_reader_that_fell_behind_is_told_to_refetch() -> None:
    bus = EventBus()
    subscription = bus.subscribe(maxsize=1)
    bus.publish(Event(INDEX_CHANGED, {"n": 1}))
    bus.publish(Event(INDEX_CHANGED, {"n": 2}))  # dropped: the queue holds one
    assert subscription.dropped == 1
    subscription.close()


def open_stream(api: Api, client: TestClient, results: dict[str, Any]) -> threading.Thread:
    def read() -> None:
        response = client.get("/api/events")
        results["status"] = response.status_code
        results["type"] = response.headers.get("content-type")
        results["cache"] = response.headers.get("cache-control")
        results["body"] = response.text

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    wait_until(lambda: api.services.bus.subscribers == 1)
    return thread


def other_browser(api: Api) -> TestClient:
    other = TestClient(api.client.app, base_url="http://localhost")
    assert other.post("/api/auth/login", json={"username": "yasser", "password": GOOD}).status_code == 200
    return other


def test_the_event_stream_needs_a_session(api_over_fixtures: Api) -> None:
    signed_out = TestClient(api_over_fixtures.client.app, base_url="http://localhost")
    response = signed_out.get("/api/events")
    assert response.status_code == 401
    assert api_over_fixtures.services.bus.subscribers == 0


def test_a_change_reaches_a_client_and_signing_out_closes_the_stream(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    browser = other_browser(api)
    results: dict[str, Any] = {}
    reader = open_stream(api, browser, results)
    api.services.bus.publish(Event(INDEX_CHANGED, {"new": 1, "changed": 0}))
    api.services.bus.publish(Event(WATCHER_DEGRADED, {"reason": "OSError"}))
    time.sleep(0.2)
    assert reader.is_alive(), "the stream stays open while the sign-in lasts"
    assert browser.post("/api/auth/logout").status_code == 204
    reader.join(10)
    assert not reader.is_alive(), "signing out closed the stream"
    assert results["status"] == 200
    assert results["type"].startswith("text/event-stream")
    assert "no-cache" in results["cache"]
    body = results["body"]
    assert 'event: index.changed\ndata: {"new":1,"changed":0}\n\n' in body
    assert 'event: watcher.degraded\ndata: {"reason":"OSError"}\n\n' in body
    wait_until(lambda: api.services.bus.subscribers == 0)


def test_ending_the_session_from_another_browser_closes_its_stream(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    watching = other_browser(api)
    results: dict[str, Any] = {}
    reader = open_stream(api, watching, results)
    sessions = api.client.get("/api/auth/sessions").json()
    assert len(sessions) == 2
    other = next(s for s in sessions if not s["current"])
    assert api.client.delete(f"/api/auth/sessions/{other['id']}").status_code in (200, 204)
    reader.join(10)
    assert not reader.is_alive()
    wait_until(lambda: api.services.bus.subscribers == 0)


def test_an_idle_sign_in_ends_its_stream_even_though_the_stream_is_open(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    watching = other_browser(api)
    results: dict[str, Any] = {}
    reader = open_stream(api, watching, results)
    with api.services.history() as conn:
        conn.execute("UPDATE auth_sessions SET last_seen_at = '2000-01-01T00:00:00.000000+00:00'")
    reader.join(10)
    assert not reader.is_alive(), "an open page does not keep a sign-in from going idle"
    wait_until(lambda: api.services.bus.subscribers == 0)
