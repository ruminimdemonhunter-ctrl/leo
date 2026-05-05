from __future__ import annotations

from core.container.service_container import ServiceContainer
from core.lifecycle.shutdown import ShutdownHook
from core.lifecycle.startup import StartupHook


class LifecycleManager:
    """Coordinates ordered startup and reverse-order shutdown."""

    def __init__(self, container: ServiceContainer | None = None) -> None:
        self.container = container or ServiceContainer()
        self._startup_hooks: list[StartupHook] = []
        self._shutdown_hooks: list[ShutdownHook] = []

    def register_startup(self, hook: StartupHook) -> None:
        self._startup_hooks.append(hook)

    def register_shutdown(self, hook: ShutdownHook) -> None:
        self._shutdown_hooks.append(hook)

    def start(self) -> None:
        for hook in self._startup_hooks:
            hook.startup(self.container)

    def stop(self) -> None:
        for hook in reversed(self._shutdown_hooks):
            hook.shutdown(self.container)

    async def async_start(self) -> None:
        for hook in self._startup_hooks:
            async_start = getattr(hook, "async_start", None)
            if async_start is not None:
                await async_start()
            else:
                hook.startup(self.container)

    async def async_stop(self) -> None:
        for hook in reversed(self._shutdown_hooks):
            async_shutdown = getattr(hook, "async_shutdown", None)
            if async_shutdown is not None:
                await async_shutdown()
            else:
                hook.shutdown(self.container)
