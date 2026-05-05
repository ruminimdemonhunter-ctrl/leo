from __future__ import annotations

from dataclasses import dataclass
import os

from core.shared.assistant_identity import AssistantIdentity
from execution.adapters.conversation_adapter import get_conversation_context_limit
from intelligence.models.lmstudio_provider import LMStudioProvider, LMStudioProviderError
from memory.core.memory_manager import MemoryManager


@dataclass(frozen=True, slots=True)
class RuntimeStatus:
    mode: str
    assistant_name: str
    identity_config_path: str
    identity_fallback_used: bool
    safe_intent_boundary_enabled: bool
    lmstudio_reachable: bool
    lmstudio_model: str | None
    provider_base_url: str
    memory_db_path: str
    memory_available: bool
    total_turns: int | None
    current_session_turns: int | None
    context_limit: int


class RuntimeStatusService:
    """Collects local runtime status without invoking model chat completion."""

    def __init__(
        self,
        *,
        assistant_identity: AssistantIdentity,
        memory_manager: MemoryManager,
        provider: LMStudioProvider | None = None,
        safe_intent_boundary_enabled: bool = True,
    ) -> None:
        self._assistant_identity = assistant_identity
        self._memory_manager = memory_manager
        self._provider = provider
        self._safe_intent_boundary_enabled = safe_intent_boundary_enabled

    def collect(self, session_id: str) -> RuntimeStatus:
        lmstudio_reachable = False
        lmstudio_model: str | None = None
        provider = self._resolve_provider()

        try:
            get_default_model = getattr(provider, "get_default_model", None)
            if callable(get_default_model):
                lmstudio_model = get_default_model()
                lmstudio_reachable = True
        except LMStudioProviderError:
            lmstudio_reachable = False
            lmstudio_model = None
        except Exception:
            lmstudio_reachable = False
            lmstudio_model = None

        memory_available = True
        total_turns: int | None = None
        current_session_turns: int | None = None
        try:
            stats = self._memory_manager.get_conversation_stats(current_session_id=session_id)
            total_turns = int(stats.get("total_turns", 0))
            current_session_turns = int(stats.get("current_session_turns", 0))
        except Exception:
            memory_available = False

        return RuntimeStatus(
            mode=self._assistant_identity.mode,
            assistant_name=self._assistant_identity.name,
            identity_config_path=self._assistant_identity.source_path,
            identity_fallback_used=self._assistant_identity.fallback_used,
            safe_intent_boundary_enabled=self._safe_intent_boundary_enabled,
            lmstudio_reachable=lmstudio_reachable,
            lmstudio_model=lmstudio_model,
            provider_base_url=_provider_base_url(provider),
            memory_db_path=self._memory_manager.conversation_database_path,
            memory_available=memory_available,
            total_turns=total_turns,
            current_session_turns=current_session_turns,
            context_limit=get_conversation_context_limit(),
        )

    def _resolve_provider(self) -> object | None:
        if self._provider is not None:
            return self._provider
        try:
            return LMStudioProvider()
        except Exception:
            return None


def _provider_base_url(provider: object) -> str:
    if provider is None:
        return os.getenv("LEO_LMSTUDIO_BASE_URL", "http://localhost:1234/v1")
    getter = getattr(provider, "base_url", None)
    if callable(getter):
        value = getter()
        return str(value) if value else "unavailable"
    return os.getenv("LEO_LMSTUDIO_BASE_URL", "http://localhost:1234/v1")
