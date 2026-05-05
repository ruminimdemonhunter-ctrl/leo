from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

import yaml


DEFAULT_SAFE_SYSTEM_PROMPT = (
    "You are LEO, a local-first personal operating assistant.\n"
    "In this build, you only answer conversationally.\n"
    "Do not claim you executed OS actions.\n"
    "Do not pretend to open apps, change files, send messages, browse, or control the computer.\n"
    "Be clear, useful, and safe.\n"
    "If the user asks for OS actions, explain that OS actions are disabled in this build."
)


@dataclass(frozen=True, slots=True)
class AssistantIdentity:
    name: str
    role: str
    mode: str
    system_prompt: str
    source_path: str
    fallback_used: bool = False


class AssistantIdentityLoader:
    """Loads a local assistant identity definition with a safe fallback."""

    def __init__(self) -> None:
        self._logger = logging.getLogger(__name__)

    def load(self, path: str | None = None) -> AssistantIdentity:
        identity_path = Path(path or os.getenv("LEO_ASSISTANT_IDENTITY_PATH", "configs/assistant_identity.yaml"))
        fallback = _fallback_identity(source_path=str(identity_path))
        if not identity_path.exists():
            return fallback

        try:
            with identity_path.open("r", encoding="utf-8") as handle:
                payload = yaml.safe_load(handle) or {}
        except Exception as error:
            self._logger.warning("Failed to load assistant identity from %s: %s", identity_path, error)
            return fallback

        if not isinstance(payload, dict):
            self._logger.warning("Assistant identity must be a mapping: %s", identity_path)
            return fallback

        system_prompt = str(payload.get("system_prompt") or "").strip()
        if not system_prompt:
            self._logger.warning("Assistant identity system_prompt is empty: %s", identity_path)
            return fallback

        return AssistantIdentity(
            name=str(payload.get("name") or "LEO"),
            role=str(payload.get("role") or "local-first personal operating assistant"),
            mode=str(payload.get("mode") or "conversation_only"),
            system_prompt=system_prompt,
            source_path=str(identity_path),
            fallback_used=False,
        )


def _fallback_identity(source_path: str) -> AssistantIdentity:
    return AssistantIdentity(
        name="LEO",
        role="local-first personal operating assistant",
        mode="conversation_only",
        system_prompt=DEFAULT_SAFE_SYSTEM_PROMPT,
        source_path=source_path,
        fallback_used=True,
    )
