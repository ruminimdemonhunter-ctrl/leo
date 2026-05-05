from __future__ import annotations

from abc import ABC, abstractmethod

from core.container.service_container import ServiceContainer


class ShutdownHook(ABC):
    @abstractmethod
    def shutdown(self, container: ServiceContainer) -> None:
        """Release runtime dependencies."""
