from __future__ import annotations

import unittest

from core.observability import HealthMonitor, HealthStatus


class HealthMonitorTests(unittest.TestCase):
    def test_health_transitions_and_snapshot(self) -> None:
        monitor = HealthMonitor()

        monitor.register_subsystem("event_bus")
        monitor.mark_healthy("event_bus")
        monitor.heartbeat("event_bus")

        snapshot = monitor.snapshot()

        self.assertEqual(snapshot.status, HealthStatus.HEALTHY)
        self.assertEqual(snapshot.subsystems[0].name, "event_bus")
        self.assertIsNotNone(snapshot.subsystems[0].last_heartbeat_at)

    def test_error_state_affects_snapshot(self) -> None:
        monitor = HealthMonitor()

        monitor.mark_error("execution_manager", error="boom")

        self.assertEqual(monitor.snapshot().status, HealthStatus.ERROR)
