from __future__ import annotations

import unittest

from core.events import Event
from core.runtime import RuntimeManager, RuntimeStatus, SubsystemStatus


class RuntimeTransportIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_runtime_registers_transport_manager(self) -> None:
        manager = RuntimeManager()

        await manager.async_start()

        self.assertEqual(manager.state.status, RuntimeStatus.RUNNING)
        self.assertEqual(manager.state.subsystem("transport_manager").status, SubsystemStatus.RUNNING)

        await manager.async_shutdown()

    async def test_async_event_loop_routes_through_transport_when_attached(self) -> None:
        manager = RuntimeManager()
        received: list[str] = []
        manager.async_event_loop.register("runtime.route", lambda event: received.append(event.event_type))

        await manager.async_event_loop.route(Event.create(source="test", event_type="runtime.route"))
        await manager.transport_manager.dispatch_next(timeout=0.01)

        self.assertEqual(received, ["runtime.route"])
