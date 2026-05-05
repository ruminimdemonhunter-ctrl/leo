from __future__ import annotations

import unittest

from core.observability import MetricKind, MetricsRegistry


class MetricsRegistryTests(unittest.TestCase):
    def test_records_counter_and_timing_metrics(self) -> None:
        registry = MetricsRegistry()

        registry.increment_counter("events.dispatched", tags=("system.test",))
        registry.increment_counter("events.dispatched", tags=("system.test",))
        registry.record_timing("events.dispatch.duration", 12.5, tags=("system.test",))

        self.assertEqual(registry.counter_value("events.dispatched"), 2.0)
        self.assertEqual(len(registry.records(kind=MetricKind.COUNTER)), 2)
        self.assertEqual(registry.latest("events.dispatch.duration").value, 12.5)

    def test_records_queue_and_subsystem_metrics(self) -> None:
        registry = MetricsRegistry()

        registry.record_queue_metric("default", depth=3, capacity=10)
        registry.record_subsystem_metric("transport_manager", status="running")

        self.assertEqual(registry.latest("queue.depth").metadata["capacity"], 10)
        self.assertEqual(registry.latest("subsystem.status").tags, ("transport_manager", "running"))
