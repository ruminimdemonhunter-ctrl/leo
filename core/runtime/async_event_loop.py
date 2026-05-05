from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING
from typing import Any

from core.events import Event, EventBus

if TYPE_CHECKING:
    from core.transport import TransportManager


AsyncEventHandler = Callable[[Event], Awaitable[None] | None]


class AsyncEventLoop:
    """Asyncio-backed event dispatch wrapper for future queued/distributed event flow."""

    def __init__(self, event_bus: EventBus | None = None) -> None:
        self.event_bus = event_bus or EventBus()
        self._queue: asyncio.Queue[Event] = asyncio.Queue()
        self._transport_manager: TransportManager | None = None

    async def dispatch(self, event: Event) -> None:
        await self.event_bus.async_dispatch(event)

    def attach_transport(self, transport_manager: "TransportManager") -> None:
        self._transport_manager = transport_manager

    async def route(self, event: Event, *, queue_name: str = "default") -> None:
        if self._transport_manager is None:
            await self.enqueue(event)
            return

        await self._transport_manager.route_event(event, queue_name=queue_name)

    async def enqueue(self, event: Event) -> None:
        await self._queue.put(event)

    async def drain_once(self) -> bool:
        if self._queue.empty():
            return False

        event = await self._queue.get()
        await self.dispatch(event)
        self._queue.task_done()
        return True

    async def drain(self) -> None:
        while await self.drain_once():
            continue

    def register(self, event_type: str, handler: AsyncEventHandler) -> None:
        self.event_bus.register(event_type, handler)

    def register_global(self, handler: AsyncEventHandler) -> None:
        self.event_bus.register_global(handler)

    def run(self, awaitable: Awaitable[Any]) -> Any:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(awaitable)

        raise RuntimeError("AsyncEventLoop.run cannot be called from an active event loop")
