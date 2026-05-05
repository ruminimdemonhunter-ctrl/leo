from __future__ import annotations

import unittest

from core.events import Event, EventBus
from core.observability import MetricsRegistry, TraceKind, TraceRecorder
from core.runtime import RuntimeManager
from core.transport import QueuePolicy, TransportManager


class ObservabilityIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_event_bus_records_dispatch_metrics_and_trace(self) -> None:
        metrics = MetricsRegistry()
        traces = TraceRecorder()
        bus = EventBus(metrics_registry=metrics, trace_recorder=traces)
        bus.register("obs.event", lambda event: None)

        bus.dispatch(Event.create(source="test", event_type="obs.event"))

        self.assertEqual(metrics.counter_value("events.dispatched"), 1.0)
        self.assertEqual(len(traces.entries(kind=TraceKind.EVENT)), 1)
        self.assertIsNotNone(metrics.latest("events.latency"))

    async def test_transport_records_queue_metrics(self) -> None:
        metrics = MetricsRegistry()
        manager = TransportManager(default_policy=QueuePolicy(capacity=2), metrics_registry=metrics)

        await manager.route_event(Event.create(source="test", event_type="obs.queue"))

        self.assertEqual(metrics.counter_value("transport.enqueued"), 1.0)
        self.assertEqual(metrics.latest("queue.depth").value, 1.0)

    async def test_runtime_health_tracks_subsystems(self) -> None:
        manager = RuntimeManager()

        await manager.async_start()
        manager.heartbeat()

        snapshot = manager.health_monitor.snapshot()

        self.assertIsNotNone(manager.health_monitor.subsystem("transport_manager"))
        self.assertGreaterEqual(len(snapshot.subsystems), 3)

        await manager.async_shutdown()
