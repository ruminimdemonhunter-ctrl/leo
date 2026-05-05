from __future__ import annotations

import logging
import os
from typing import Protocol

from core.shared.assistant_identity import AssistantIdentity, AssistantIdentityLoader
from execution.core.action_request import ActionRequest
from memory.core.conversation_memory import ConversationTurn
from intelligence.models.lmstudio_provider import LMStudioProvider


class ConversationAdapterError(RuntimeError):
    """Raised when a conversation provider fails with attachable provider metadata."""

    def __init__(self, message: str, *, provider: str | None = None, model: str | None = None) -> None:
        super().__init__(message)
        self.provider = provider
        self.model = model


class ConversationHistoryReader(Protocol):
    def get_turns_by_session(self, session_id: str, limit: int = 20) -> list[ConversationTurn] | tuple[ConversationTurn, ...]: ...


class ConversationAdapter:
    """Routes safe text-only conversation requests to the local model provider."""

    def __init__(
        self,
        provider: LMStudioProvider | None = None,
        *,
        assistant_identity: AssistantIdentity | None = None,
        history_reader: ConversationHistoryReader | None = None,
        enabled: bool = True,
    ) -> None:
        self._enabled = enabled
        self._provider = provider
        self._assistant_identity = assistant_identity or AssistantIdentityLoader().load()
        self._history_reader = history_reader
        self._logger = logging.getLogger(__name__)

    def get_status_provider(self) -> LMStudioProvider:
        return self._provider or LMStudioProvider()

    def get_assistant_identity(self) -> AssistantIdentity:
        return self._assistant_identity

    def execute(self, action: ActionRequest) -> dict[str, object]:
        if not self._enabled:
            raise RuntimeError("Conversation adapter is disabled")
        if action.action_type != "conversation.respond":
            raise ValueError(f"Unsupported action type: {action.action_type}")

        prompt = self._extract_prompt(action)
        provider = self._provider or LMStudioProvider()
        provider_name = _provider_name(provider)
        model_name = _provider_model(provider)
        messages = self._build_messages(prompt, action)
        try:
            response_text = provider.generate_response(
                messages
            )
        except Exception as error:
            raise ConversationAdapterError(
                str(error),
                provider=provider_name,
                model=_provider_model(provider) or model_name,
            ) from error

        return {
            "response": response_text,
            "provider": provider_name,
            "model": _provider_model(provider) or model_name,
        }

    def _build_messages(self, prompt: str, action: ActionRequest) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = [{"role": "system", "content": self._assistant_identity.system_prompt}]
        messages.extend(self._history_messages(action))
        messages.append({"role": "user", "content": prompt})
        return messages

    @staticmethod
    def _extract_prompt(action: ActionRequest) -> str:
        prompt = str(action.parameters.get("prompt") or action.target or "").strip()
        if not prompt:
            raise ValueError("Conversation request did not include user text")
        return prompt

    def _history_messages(self, action: ActionRequest) -> list[dict[str, str]]:
        session_id = str(action.parameters.get("session_id") or "").strip()
        if not session_id or self._history_reader is None:
            return []

        limit = get_conversation_context_limit()
        try:
            turns = self._history_reader.get_turns_by_session(session_id, limit=limit)
        except Exception as error:
            self._logger.warning("Failed to load conversation history for session %s: %s", session_id, error)
            return []

        history: list[dict[str, str]] = []
        for turn in reversed(tuple(turns)):
            if not turn.success:
                continue
            assistant_response = (turn.assistant_response or "").strip()
            if not assistant_response:
                continue
            history.append({"role": "user", "content": turn.user_message})
            history.append({"role": "assistant", "content": assistant_response})
        return history


def _provider_name(provider: object) -> str | None:
    getter = getattr(provider, "provider_name", None)
    if callable(getter):
        value = getter()
        return str(value) if value else None
    return provider.__class__.__name__


def _provider_model(provider: object) -> str | None:
    getter = getattr(provider, "current_model", None)
    if callable(getter):
        value = getter()
        return str(value) if value else None
    return None


def get_conversation_context_limit() -> int:
    raw_value = os.getenv("LEO_CONVERSATION_CONTEXT_LIMIT", "10")
    try:
        limit = int(raw_value)
    except (TypeError, ValueError):
        return 10
    return limit if limit > 0 else 10
