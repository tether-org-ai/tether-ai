import threading

from tether.services.events import INDEX_CHANGED, Event, EventBus


def test_every_subscriber_gets_every_event_in_order() -> None:
    bus = EventBus()
    with bus.subscribe() as one, bus.subscribe() as two:
        bus.publish(Event(INDEX_CHANGED, {"n": 1}))
        bus.publish(Event("other", {"n": 2}))
        for subscription in (one, two):
            first, second = subscription.get(0.1), subscription.get(0.1)
            assert first is not None
            assert second is not None
            assert (first.type, first.data) == (INDEX_CHANGED, {"n": 1})
            assert second.type == "other"
            assert subscription.get(0.01) is None


def test_a_closed_subscription_receives_nothing_more() -> None:
    bus = EventBus()
    subscription = bus.subscribe()
    subscription.close()
    bus.publish(Event(INDEX_CHANGED))
    assert subscription.get(0.01) is None


def test_a_slow_subscriber_drops_events_instead_of_blocking_the_publisher() -> None:
    bus = EventBus()
    with bus.subscribe(maxsize=2) as slow:
        for i in range(5):
            bus.publish(Event(INDEX_CHANGED, {"i": i}))
        assert slow.dropped == 3
        first = slow.get(0.1)
        assert first is not None
        assert first.data == {"i": 0}


def test_publishing_from_another_thread_reaches_a_waiting_reader() -> None:
    bus = EventBus()
    with bus.subscribe() as subscription:
        threading.Timer(0.05, lambda: bus.publish(Event(INDEX_CHANGED))).start()
        event = subscription.get(2)
        assert event is not None
        assert event.type == INDEX_CHANGED
