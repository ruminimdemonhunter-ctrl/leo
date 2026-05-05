from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING
from typing import Protocol

from core.events import Event, EventBus
from core.shared.enums import EventPriority
from core.transport.dead_letter_queue import DeadLetterQueue
from core.transport.message_queue import MessageQueue, QueuedMessage, QueueTimeoutError
from core.transport.queue_policy import QueuePolicy

if TYPE_CHECKING:
    from core.observability import MetricsRegistry, RuntimeMetrics


class AsyncEventDispatcher(Protocol):
    async def dispatch(self, event: Event) -> None:
        ...


class _EventBusDispatcher:
    def __init__(self, event_bus: EventBus) -> None:
        self.event_bus = event_bus

    async def dispatch(self, event: Event) -> None:
        await self.event_bus.async_dispatch(event)

    def register(self, event_type: str, handler: object) -> None:
        self.event_bus.register(event_type, handler)  # type: ignore[arg-type]

    def register_global(self, handler: object) -> None:
        self.event_bus.register_global(handler)  # type: ignore[arg-type]


@dataclass(frozen=True, slots=True)
class TransportMetrics:
    enqueued: int = 0
    dispatched: int = 0
    failed: int = 0
    retried: int = 0
    dead_lettered: int = 0


class TransportManager:
    """Routes events through bounded queues before async event dispatch."""

    def __init__(
        self,
        *,
        event_bus: EventBus | None = None,
        async_event_loop: AsyncEventDispatcher | None = None,
        dead_letter_queue: DeadLetterQueue | None = None,
        default_policy: QueuePolicy | None = None,
        metrics_registry: "MetricsRegistry | None" = None,
        runtime_metrics: "RuntimeMetrics | None" = None,
    ) -> None:
        self.event_bus = event_bus or EventBus()
        self.async_event_loop = async_event_loop or _EventBusDispatcher(self.event_bus)
        self.dead_letter_queue = dead_letter_queue or DeadLetterQueue()
        self._metrics_registry = metrics_registry
        self._runtime_metrics = runtime_metrics
        self._queues: dict[str, MessageQueue] = {}
        self._metrics = TransportMetrics()
        self.register_queue("default", policy=default_policy or QueuePolicy())

    @property
    def metrics(self) -> TransportMetrics:
        return self._metrics

    def attach_observability(
        self,
        *,
        metrics_registry: "MetricsRegistry | None" = None,
        runtime_metrics: "RuntimeMetrics | None" = None,
    ) -> None:
        if metrics_registry is not None:
            self._metrics_registry = metrics_registry
        if runtime_metrics is not None:
            self._runtime_metrics = runtime_metrics

    def register_queue(self, name: str, *, policy: QueuePolicy | None = None) -> MessageQueue:
        if name in self._queues:
            raise ValueError(f"Transport queue already registered: {name}")

        queue = MessageQueue(name=name, policy=policy)
        self._queues[name] = queue
        self._record_queue_depth(queue)
        return queue

    def queue(self, name: str = "default") -> MessageQueue:
        try:
            return self._queues[name]
        except KeyError as error:
            raise KeyError(f"Transport queue is not registered: {name}") from error

    async def route_event(
        self,
        event: Event,
        *,
        queue_name: str = "default",
        priority: int | EventPriority | None = None,
        timeout: float | None = None,
        metadata: dict[str, object] | None = None,
    ) -> QueuedMessage:
        queue = self.queue(queue_name)
        message = await queue.enqueue(event, priority=priority, timeout=timeout, metadata=metadata)
        self._metrics = replace(self._metrics, enqueued=self._metrics.enqueued + 1)
        self._record_counter("transport.enqueued", queue.name)
        self._record_queue_depth(queue)
        return message

    async def dispatch_next(self, *, queue_name: str = "default", timeout: float | None = None) -> bool:
        queue = self.queue(queue_name)
        try:
            message = await queue.dequeue(timeout=timeout)
        except QueueTimeoutError:
            return False

        try:
            await self.async_event_loop.dispatch(message.event)
            self._metrics = replace(self._metrics, dispatched=self._metrics.dispatched + 1)
            self._record_counter("transport.dispatched", queue.name)
            if self._runtime_metrics is not None:
                self._runtime_metrics.record_event_latency(message.event)
        except Exception as error:
            await self._handle_dispatch_failure(queue, message, error)
        finally:
            queue.task_done()
            self._record_queue_depth(queue)

        return True

    async def drain(self, *, queue_name: str = "default") -> None:
        queue = self.queue(queue_name)
        while not queue.is_empty():
            await self.dispatch_next(queue_name=queue_name, timeout=0)

    async def async_shutdown(self) -> None:
        return None

    async def _handle_dispatch_failure(
        self,
        queue: MessageQueue,
        message: QueuedMessage,
        error: Exception,
    ) -> None:
        self._metrics = replace(self._metrics, failed=self._metrics.failed + 1)
        self._record_counter("transport.failed", queue.name)
        next_retry_count = message.retry_count + 1

        if queue.policy.can_retry(next_retry_count):
            await queue.requeue(message)
            self._metrics = replace(self._metrics, retried=self._metrics.retried + 1)
            self._record_counter("transport.retried", queue.name)
            if self._runtime_metrics is not None:
                self._runtime_metrics.record_retry(source="transport")
            self._record_queue_depth(queue)
            return

        self.dead_letter_queue.add(
            message,
            reason=str(error),
            metadata={"queue": queue.name, "event_type": message.event.event_type},
        )
        self._metrics = replace(self._metrics, dead_lettered=self._metrics.dead_lettered + 1)
        self._record_counter("transport.dead_lettered", queue.name)
        if self._runtime_metrics is not None:
            self._runtime_metrics.record_failure(source="transport")
        self._record_queue_depth(queue)

    def _record_queue_depth(self, queue: MessageQueue) -> None:
        if self._runtime_metrics is not None:
            self._runtime_metrics.record_queue_depth(queue.name, depth=queue.size(), capacity=queue.capacity)
        elif self._metrics_registry is not None:
            self._metrics_registry.record_queue_metric(queue.name, depth=queue.size(), capacity=queue.capacity)

    def _record_counter(self, name: str, queue_name: str) -> None:
        if self._metrics_registry is not None:
            self._metrics_registry.increment_counter(name, tags=(queue_name,))
