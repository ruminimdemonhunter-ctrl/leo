from __future__ import annotations

from collections.abc import Callable
from typing import Any


class ServiceContainer:
    """Minimal service container with singleton and lazy singleton support."""

    def __init__(self) -> None:
        self._singletons: dict[str, Any] = {}
        self._lazy_singletons: dict[str, Callable[[], Any]] = {}

    def register_singleton(self, service_id: str, service: Any) -> None:
        self._singletons[service_id] = service

    def register_lazy_singleton(self, service_id: str, factory: Callable[[], Any]) -> None:
        self._lazy_singletons[service_id] = factory

    def has(self, service_id: str) -> bool:
        return service_id in self._singletons or service_id in self._lazy_singletons

    def get(self, service_id: str) -> Any:
        if service_id in self._singletons:
            return self._singletons[service_id]

        factory = self._lazy_singletons.pop(service_id, None)
        if factory is not None:
            service = factory()
            self._singletons[service_id] = service
            return service

        raise KeyError(f"Service not found: {service_id}")

    def startup(self) -> None:
        """Placeholder for startup hooks."""

    def shutdown(self) -> None:
        """Placeholder for shutdown hooks."""
