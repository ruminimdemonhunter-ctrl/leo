from __future__ import annotations

from abc import ABC, abstractmethod


class BaseProvider(ABC):
    """Abstract chat-model provider contract for local assistant responses."""

    def provider_name(self) -> str:
        return self.__class__.__name__

    def current_model(self) -> str | None:
        return None

    @abstractmethod
    def generate_response(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 800,
    ) -> str:
        """Generate a text response for a chat message sequence."""
