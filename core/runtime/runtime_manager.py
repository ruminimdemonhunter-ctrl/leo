from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from core.container import ServiceContainer
from core.events import EventBus
from core.lifecycle import ShutdownHook, StartupHook
from core.observability import HealthMonitor, MetricsRegistry, RuntimeMetrics, TraceRecorder
from core.runtime.async_event_loop import AsyncEventLoop
from core.runtime.recovery_coordinator import RecoveryCoordinator
from core.runtime.runtime_state import RuntimeState, RuntimeStatus, SubsystemState, SubsystemStatus
from core.runtime.task_scheduler import TaskScheduler
from core.transport.transport_manager import TransportManager


RuntimeHook = Callable[[], Awaitable[None] | None]


@dataclass(frozen=True, slots=True)
class RuntimeSubsystem:
    name: str
    startup: RuntimeHook | None = None
    shutdown: RuntimeHook | None = None
    metadata: dict[str, object] | None = None


class RuntimeManager(StartupHook, ShutdownHook):
    """Central async-compatible runtime controller for LEO subsystems."""

    def __init__(
        self,
        *,
        event_bus: EventBus | None = None,
        async_event_loop: AsyncEventLoop | None = None,
        scheduler: TaskScheduler | None = None,
        transport_manager: TransportManager | None = None,
        recovery_coordinator: RecoveryCoordinator | None = None,
        metrics_registry: MetricsRegistry | None = None,
        trace_recorder: TraceRecorder | None = None,
        health_monitor: HealthMonitor | None = None,
        runtime_metrics: RuntimeMetrics | None = None,
    ) -> None:
        self.metrics_registry = metrics_registry or MetricsRegistry()
        self.trace_recorder = trace_recorder or TraceRecorder()
        self.health_monitor = health_monitor or HealthMonitor()
        self.runtime_metrics = runtime_metrics or RuntimeMetrics(self.metrics_registry)
        self.event_bus = event_bus or EventBus(
            metrics_registry=self.metrics_registry,
            trace_recorder=self.trace_recorder,
        )
        self.event_bus.attach_observability(
            metrics_registry=self.metrics_registry,
            trace_recorder=self.trace_recorder,
        )
        self.async_event_loop = async_event_loop or AsyncEventLoop(self.event_bus)
        self.scheduler = scheduler or TaskScheduler()
        self.transport_manager = transport_manager or TransportManager(
            event_bus=self.event_bus,
            async_event_loop=self.async_event_loop,
            metrics_registry=self.metrics_registry,
            runtime_metrics=self.runtime_metrics,
        )
        self.recovery_coordinator = recovery_coordinator or RecoveryCoordinator(
            self.event_bus,
        )
        self.transport_manager.attach_observability(
            metrics_registry=self.metrics_registry,
            runtime_metrics=self.runtime_metrics,
        )
        self.async_event_loop.attach_transport(self.transport_manager)
        self._state = RuntimeState.create()
        self._subsystems: dict[str, RuntimeSubsystem] = {}

        self.register_subsystem(
            "event_bus",
            metadata={"mode": "sync-compatible"},
        )
        self.register_subsystem(
            "task_scheduler",
            shutdown=self.scheduler.cancel_all,
            metadata={"mode": "asyncio"},
        )
        self.register_subsystem(
            "transport_manager",
            shutdown=self.transport_manager.async_shutdown,
            metadata={"mode": "bounded-async-queue"},
        )
        self.register_subsystem(
            "recovery_coordinator",
            startup=self.recovery_coordinator.recover_on_startup,
            metadata={"mode": "durable-plan-recovery"},
        )

    @property
    def state(self) -> RuntimeState:
        return self._state

    def register_subsystem(
        self,
        name: str,
        *,
        startup: RuntimeHook | None = None,
        shutdown: RuntimeHook | None = None,
        metadata: dict[str, object] | None = None,
    ) -> None:
        if name in self._subsystems:
            raise ValueError(f"Runtime subsystem already registered: {name}")

        self._subsystems[name] = RuntimeSubsystem(
            name=name,
            startup=startup,
            shutdown=shutdown,
            metadata=metadata,
        )
        self._state = self._state.with_subsystem(SubsystemState.create(name, metadata or {}))
        self.health_monitor.register_subsystem(name, metadata=metadata)
        self.metrics_registry.record_subsystem_metric(name, status=SubsystemStatus.REGISTERED.value)

    def heartbeat(self) -> None:
        for subsystem_name in self._subsystems:
            self.health_monitor.heartbeat(subsystem_name)
        self.runtime_metrics.record_scheduler_stats(self.scheduler)

    async def async_start(self) -> None:
        if self._state.status == RuntimeStatus.RUNNING:
            return

        self._state = self._state.with_status(RuntimeStatus.STARTING)
        try:
            for subsystem in self._subsystems.values():
                await self._start_subsystem(subsystem)
            self._state = self._state.with_status(RuntimeStatus.RUNNING)
        except Exception as error:
            self._state = self._state.with_status(RuntimeStatus.ERROR, error=str(error))
            raise

    async def async_shutdown(self) -> None:
        if self._state.status == RuntimeStatus.STOPPED:
            return

        self._state = self._state.with_status(RuntimeStatus.STOPPING)
        shutdown_errors: list[str] = []
        for subsystem in reversed(tuple(self._subsystems.values())):
            try:
                await self._shutdown_subsystem(subsystem)
            except Exception as error:
                shutdown_errors.append(f"{subsystem.name}: {error}")

        if shutdown_errors:
            self._state = self._state.with_status(RuntimeStatus.ERROR, error="; ".join(shutdown_errors))
            raise RuntimeError(self._state.error)

        self._state = self._state.with_status(RuntimeStatus.STOPPED)

    def startup(self, container: ServiceContainer) -> None:
        container.register_singleton("runtime_manager", self)
        self.async_event_loop.run(self.async_start())

    def shutdown(self, container: ServiceContainer) -> None:
        _ = container
        self.async_event_loop.run(self.async_shutdown())

    async def _start_subsystem(self, subsystem: RuntimeSubsystem) -> None:
        self._update_subsystem(subsystem.name, SubsystemStatus.STARTING)
        try:
            await _maybe_await(subsystem.startup)
            self._update_subsystem(subsystem.name, SubsystemStatus.RUNNING)
        except Exception as error:
            self._update_subsystem(subsystem.name, SubsystemStatus.ERROR, error=str(error))
            raise

    async def _shutdown_subsystem(self, subsystem: RuntimeSubsystem) -> None:
        self._update_subsystem(subsystem.name, SubsystemStatus.STOPPING)
        try:
            await _maybe_await(subsystem.shutdown)
            self._update_subsystem(subsystem.name, SubsystemStatus.STOPPED)
        except Exception as error:
            self._update_subsystem(subsystem.name, SubsystemStatus.ERROR, error=str(error))
            raise

    def _update_subsystem(
        self,
        name: str,
        status: SubsystemStatus,
        *,
        error: str | None = None,
    ) -> None:
        existing = self._state.subsystem(name) or SubsystemState.create(name)
        self._state = self._state.with_subsystem(existing.with_status(status, error=error))
        self.metrics_registry.record_subsystem_metric(name, status=status.value, metadata={"error": error} if error else None)
        self._update_health(name, status, error=error)

    def _update_health(self, name: str, status: SubsystemStatus, *, error: str | None = None) -> None:
        if status == SubsystemStatus.RUNNING:
            self.health_monitor.mark_healthy(name)
            return
        if status == SubsystemStatus.ERROR:
            self.health_monitor.mark_error(name, error=error)
            return
        if status in {SubsystemStatus.STARTING, SubsystemStatus.STOPPING}:
            self.health_monitor.mark_degraded(name)
            return
        if status == SubsystemStatus.STOPPED:
            self.health_monitor.mark_degraded(name)


async def _maybe_await(hook: RuntimeHook | None) -> None:
    if hook is None:
        return

    result = hook()
    if inspect.isawaitable(result):
        await result
