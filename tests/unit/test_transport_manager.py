from __future__ import annotations

import unittest

from core.events import Event
from core.transport import QueuePolicy, TransportManager


class TransportManagerTests(unittest.IsolatedAsyncioTestCase):
    async def test_transport_dispatches_queued_event(self) -> None:
        manager = TransportManager(default_policy=QueuePolicy(capacity=2))
        received: list[str] = []
        manager.async_event_loop.register("transport.test", lambda event: received.append(event.event_type))

        await manager.route_event(Event.create(source="test", event_type="transport.test"))
        dispatched = await manager.dispatch_next(timeout=0.01)

        self.assertTrue(dispatched)
        self.assertEqual(received, ["transport.test"])
        self.assertEqual(manager.metrics.dispatched, 1)

    async def test_failed_dispatch_is_retried(self) -> None:
        manager = TransportManager(default_policy=QueuePolicy(capacity=2, retry_limit=1, dead_letter_threshold=3))

        def failing_handler(event: Event) -> None:
            raise RuntimeError(f"failed {event.event_type}")

        manager.async_event_loop.register("transport.retry", failing_handler)

        await manager.route_event(Event.create(source="test", event_type="transport.retry"))
        await manager.dispatch_next(timeout=0.01)

        self.assertEqual(manager.metrics.failed, 1)
        self.assertEqual(manager.metrics.retried, 1)
        self.assertEqual(manager.queue().size(), 1)

    async def test_failed_dispatch_routes_to_dead_letter_queue(self) -> None:
        manager = TransportManager(default_policy=QueuePolicy(capacity=2, retry_limit=0, dead_letter_threshold=1))

        def failing_handler(event: Event) -> None:
            raise RuntimeError("blocked by test")

        manager.async_event_loop.register("transport.dead", failing_handler)

        await manager.route_event(Event.create(source="test", event_type="transport.dead"))
        await manager.dispatch_next(timeout=0.01)

        records = manager.dead_letter_queue.list_records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].message.event.event_type, "transport.dead")
        self.assertEqual(manager.metrics.dead_lettered, 1)
