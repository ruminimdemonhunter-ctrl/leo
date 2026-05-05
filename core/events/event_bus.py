from __future__ import annotations

import inspect
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from time import perf_counter
from typing import TYPE_CHECKING
from typing import DefaultDict

from core.shared.enums import EventPriority
from core.shared.models import Event

if TYPE_CHECKING:
    from core.observability import MetricsRegistry, TraceRecorder


EventHandler = Callable[[Event], Awaitable[None] | None]


class EventBus:
    """Minimal synchronous event bus for early orchestration wiring."""

    def __init__(
        self,
        *,
        metrics_registry: "MetricsRegistry | None" = None,
        trace_recorder: "TraceRecorder | None" = None,
    ) -> None:
        self._handlers: DefaultDict[str, list[EventHandler]] = defaultdict(list)
        self._global_handlers: list[EventHandler] = []
        self._metrics_registry = metrics_registry
        self._trace_recorder = trace_recorder

    def attach_observability(
        self,
        *,
        metrics_registry: "MetricsRegistry | None" = None,
        trace_recorder: "TraceRecorder | None" = None,
    ) -> None:
        if metrics_registry is not None:
            self._metrics_registry = metrics_registry
        if trace_recorder is not None:
            self._trace_recorder = trace_recorder

    def register(self, event_type: str, handler: EventHandler) -> None:
        self._handlers[event_type].append(handler)

    def register_global(self, handler: EventHandler) -> None:
        self._global_handlers.append(handler)

    def dispatch(self, event: Event) -> None:
        started = perf_counter()
        self._record_event_started(event, async_dispatch=False)
        try:
            for handler in self._global_handlers:
                handler(event)

            for handler in self._handlers.get(event.event_type, []):
                handler(event)
        except Exception:
            self._record_event_failed(event)
            raise
        finally:
            self._record_event_finished(event, started)

    async def async_dispatch(self, event: Event) -> None:
        started = perf_counter()
        self._record_event_started(event, async_dispatch=True)
        try:
            for handler in self._global_handlers:
                result = handler(event)
                if inspect.isawaitable(result):
                    await result

            for handler in self._handlers.get(event.event_type, []):
                result = handler(event)
                if inspect.isawaitable(result):
                    await result
        except Exception:
            self._record_event_failed(event)
            raise
        finally:
            self._record_event_finished(event, started)

    def _record_event_started(self, event: Event, *, async_dispatch: bool) -> None:
        if self._trace_recorder is not None:
            self._trace_recorder.record_event(event, stage="async_dispatch" if async_dispatch else "dispatch")
        if self._metrics_registry is not None:
            self._metrics_registry.increment_counter("events.dispatched", tags=(event.event_type,))
            handler_count = len(self._global_handlers) + len(self._handlers.get(event.event_type, []))
            self._metrics_registry.increment_counter(
                "events.handlers",
                amount=float(handler_count),
                tags=(event.event_type,),
            )

    def _record_event_failed(self, event: Event) -> None:
        if self._metrics_registry is not None:
            self._metrics_registry.increment_counter("events.failed", tags=(event.event_type,))

    def _record_event_finished(self, event: Event, started: float) -> None:
        if self._metrics_registry is None:
            return

        duration_ms = (perf_counter() - started) * 1000
        latency_ms = (datetime.now(UTC) - event.timestamp).total_seconds() * 1000
        self._metrics_registry.record_timing("events.dispatch.duration", duration_ms, tags=(event.event_type,))
        self._metrics_registry.record_timing("events.latency", latency_ms, tags=(event.event_type,))
