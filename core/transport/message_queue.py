from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from itertools import count
from uuid import uuid4

from core.events import Event
from core.shared.enums import EventPriority
from core.transport.queue_policy import OverflowStrategy, QueuePolicy


class QueueFullError(RuntimeError):
    pass


class QueueTimeoutError(TimeoutError):
    pass


@dataclass(frozen=True, slots=True)
class QueuedMessage:
    message_id: str
    event: Event
    priority: int
    created_at: datetime
    retry_count: int = 0
    metadata: dict[str, object] = field(default_factory=dict)
    sequence: int = 0

    @classmethod
    def create(
        cls,
        *,
        event: Event,
        priority: int | EventPriority | None = None,
        retry_count: int = 0,
        metadata: dict[str, object] | None = None,
        sequence: int = 0,
        message_id: str | None = None,
    ) -> "QueuedMessage":
        return cls(
            message_id=message_id or str(uuid4()),
            event=event,
            priority=int(priority if priority is not None else event.priority),
            created_at=datetime.now(UTC),
            retry_count=retry_count,
            metadata=dict(metadata or {}),
            sequence=sequence,
        )

    def with_retry(self, *, sequence: int) -> "QueuedMessage":
        return replace(
            self,
            retry_count=self.retry_count + 1,
            sequence=sequence,
            metadata={**self.metadata, "last_retry_at": datetime.now(UTC).isoformat()},
        )


@dataclass(order=True, frozen=True, slots=True)
class _PriorityItem:
    sort_priority: int
    sequence: int
    message: QueuedMessage = field(compare=False)


class MessageQueue:
    """Bounded asyncio priority queue for event transport."""

    def __init__(self, name: str, policy: QueuePolicy | None = None) -> None:
        self.name = name
        self.policy = policy or QueuePolicy()
        self._queue: asyncio.PriorityQueue[_PriorityItem] = asyncio.PriorityQueue(maxsize=self.policy.capacity)
        self._sequence = count(1)

    @property
    def capacity(self) -> int:
        return self.policy.capacity

    def size(self) -> int:
        return self._queue.qsize()

    def is_empty(self) -> bool:
        return self._queue.empty()

    def is_full(self) -> bool:
        return self._queue.full()

    async def enqueue(
        self,
        event: Event,
        *,
        priority: int | EventPriority | None = None,
        timeout: float | None = None,
        metadata: dict[str, object] | None = None,
    ) -> QueuedMessage:
        message = QueuedMessage.create(
            event=event,
            priority=priority,
            metadata=metadata,
            sequence=next(self._sequence),
        )
        await self.enqueue_message(message, timeout=timeout)
        return message

    async def enqueue_message(self, message: QueuedMessage, *, timeout: float | None = None) -> None:
        item = self._to_item(message)

        if self._queue.full():
            await self._handle_overflow(timeout)

        put_timeout = timeout if timeout is not None else self.policy.enqueue_timeout_seconds
        try:
            if put_timeout is None:
                await self._queue.put(item)
            else:
                await asyncio.wait_for(self._queue.put(item), put_timeout)
        except asyncio.TimeoutError as error:
            raise QueueTimeoutError(f"Timed out enqueueing message on queue '{self.name}'") from error

    async def dequeue(self, *, timeout: float | None = None) -> QueuedMessage:
        dequeue_timeout = timeout if timeout is not None else self.policy.dequeue_timeout_seconds
        try:
            if dequeue_timeout is None:
                item = await self._queue.get()
            else:
                item = await asyncio.wait_for(self._queue.get(), dequeue_timeout)
        except asyncio.TimeoutError as error:
            raise QueueTimeoutError(f"Timed out dequeueing message from queue '{self.name}'") from error

        return item.message

    async def requeue(self, message: QueuedMessage, *, timeout: float | None = None) -> QueuedMessage:
        retry_message = message.with_retry(sequence=next(self._sequence))
        await self.enqueue_message(retry_message, timeout=timeout)
        return retry_message

    def task_done(self) -> None:
        self._queue.task_done()

    async def join(self) -> None:
        await self._queue.join()

    def _to_item(self, message: QueuedMessage) -> _PriorityItem:
        return _PriorityItem(sort_priority=-message.priority, sequence=message.sequence, message=message)

    async def _handle_overflow(self, timeout: float | None) -> None:
        if self.policy.overflow_strategy == OverflowStrategy.REJECT_NEW:
            raise QueueFullError(f"Queue '{self.name}' is full")

        if self.policy.overflow_strategy == OverflowStrategy.DROP_NEXT:
            try:
                self._queue.get_nowait()
                self._queue.task_done()
                return
            except asyncio.QueueEmpty:
                return

        if self.policy.overflow_strategy == OverflowStrategy.BACKPRESSURE:
            if self.policy.backpressure_strategy.value == "fail_fast":
                raise QueueFullError(f"Queue '{self.name}' is full")
            return

        raise QueueFullError(f"Queue '{self.name}' overflow strategy is unsupported")
