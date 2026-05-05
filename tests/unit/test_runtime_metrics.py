from __future__ import annotations

import unittest

from core.events import Event
from core.observability import MetricsRegistry, RuntimeMetrics


class RuntimeMetricsTests(unittest.TestCase):
    def test_records_queue_depth_and_event_latency(self) -> None:
        registry = MetricsRegistry()
        runtime_metrics = RuntimeMetrics(registry)

        runtime_metrics.record_queue_depth("default", depth=2, capacity=5)
        runtime_metrics.record_event_latency(Event.create(source="test", event_type="latency.test"))

        self.assertEqual(registry.latest("queue.depth").value, 2.0)
        self.assertEqual(registry.latest("event.latency").tags, ("latency.test",))
