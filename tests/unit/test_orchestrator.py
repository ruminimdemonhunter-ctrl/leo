from core.events import Event
from core.orchestrator import Orchestrator


def test_orchestrator_receives_and_dispatches_event() -> None:
    orchestrator = Orchestrator()
    received: list[Event] = []
    event = Event.create(source="test", event_type="test.event")

    orchestrator.register_handler("test.event", received.append)
    orchestrator.receive_event(event)

    assert received == [event]
