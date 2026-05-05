from __future__ import annotations

import unittest

from core.events import Event
from core.shared.enums import EventPriority
from core.transport import MessageQueue, QueueFullError, QueuePolicy, QueueTimeoutError


class MessageQueueTests(unittest.IsolatedAsyncioTestCase):
    async def test_queue_overflow_rejects_new_message(self) -> None:
        queue = MessageQueue("test", QueuePolicy(capacity=1))
        await queue.enqueue(Event.create(source="test", event_type="one"))

        with self.assertRaises(QueueFullError):
            await queue.enqueue(Event.create(source="test", event_type="two"))

    async def test_priority_ordering_is_deterministic(self) -> None:
        queue = MessageQueue("test", QueuePolicy(capacity=3))
        low = Event.create(source="test", event_type="low", priority=EventPriority.LOW)
        high = Event.create(source="test", event_type="high", priority=EventPriority.HIGH)
        normal = Event.create(source="test", event_type="normal", priority=EventPriority.NORMAL)

        await queue.enqueue(low)
        await queue.enqueue(high)
        await queue.enqueue(normal)

        self.assertEqual((await queue.dequeue(timeout=0.01)).event.event_type, "high")
        self.assertEqual((await queue.dequeue(timeout=0.01)).event.event_type, "normal")
        self.assertEqual((await queue.dequeue(timeout=0.01)).event.event_type, "low")

    async def test_dequeue_timeout(self) -> None:
        queue = MessageQueue("test", QueuePolicy(capacity=1))

        with self.assertRaises(QueueTimeoutError):
            await queue.dequeue(timeout=0.01)
