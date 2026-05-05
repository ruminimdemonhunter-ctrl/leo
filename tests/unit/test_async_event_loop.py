from __future__ import annotations

import unittest

from core.events import Event
from core.runtime import AsyncEventLoop


class AsyncEventLoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_async_dispatch_runs_registered_handlers_in_order(self) -> None:
        loop = AsyncEventLoop()
        received: list[str] = []

        async def async_handler(event: Event) -> None:
            received.append(f"async:{event.event_type}")

        def sync_handler(event: Event) -> None:
            received.append(f"sync:{event.event_type}")

        loop.register("runtime.test", async_handler)
        loop.register("runtime.test", sync_handler)

        await loop.dispatch(Event.create(source="test", event_type="runtime.test"))

        self.assertEqual(received, ["async:runtime.test", "sync:runtime.test"])

    async def test_async_queue_drain_dispatches_events(self) -> None:
        loop = AsyncEventLoop()
        received: list[str] = []
        loop.register("runtime.queued", lambda event: received.append(event.event_type))

        await loop.enqueue(Event.create(source="test", event_type="runtime.queued"))
        drained = await loop.drain_once()

        self.assertTrue(drained)
        self.assertEqual(received, ["runtime.queued"])
