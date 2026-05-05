from __future__ import annotations

import unittest

from core.events import Event
from core.observability import TraceKind, TraceRecorder


class TraceRecorderTests(unittest.TestCase):
    def test_records_event_and_reasoning_traces(self) -> None:
        recorder = TraceRecorder()
        event = Event.create(source="test", event_type="trace.test", tags=("unit",))

        recorder.record_event(event)
        recorder.record_reasoning_trace({"trace_id": "r1", "goal": {"goal_type": "x"}})

        self.assertEqual(len(recorder.entries(kind=TraceKind.EVENT)), 1)
        self.assertEqual(len(recorder.entries(kind=TraceKind.REASONING)), 1)
        self.assertEqual(recorder.entries(kind=TraceKind.EVENT)[0].correlation_id, event.correlation_id)
