from __future__ import annotations

from abc import ABC, abstractmethod

from core.container.service_container import ServiceContainer


class StartupHook(ABC):
    @abstractmethod
    def startup(self, container: ServiceContainer) -> None:
        """Initialize runtime dependencies."""
