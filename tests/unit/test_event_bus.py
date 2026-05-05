from core.events import Event, EventBus


def test_event_bus_dispatches_registered_handler() -> None:
    bus = EventBus()
    received: list[Event] = []
    event = Event.create(source="test", event_type="test.event")

    bus.register("test.event", received.append)
    bus.dispatch(event)

    assert received == [event]


def test_event_bus_dispatches_global_handler() -> None:
    bus = EventBus()
    received: list[Event] = []
    event = Event.create(source="test", event_type="test.event")

    bus.register_global(received.append)
    bus.dispatch(event)

    assert received == [event]
