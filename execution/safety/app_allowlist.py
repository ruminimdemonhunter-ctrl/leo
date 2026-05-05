from __future__ import annotations

import logging
import os
import platform
from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True, slots=True)
class ResolvedApp:
    name: str
    command: str
    platform: str


@dataclass(frozen=True, slots=True)
class AppResolution:
    resolved_app: ResolvedApp | None
    matched_input: str
    ambiguous: bool = False


class AppAllowlist:
    """Loads and resolves an allowlisted application catalog."""

    def __init__(self, apps: dict[str, ResolvedApp], aliases: dict[str, tuple[str, ...]], *, source_path: str) -> None:
        self._apps = apps
        self._aliases = aliases
        self.source_path = source_path

    @classmethod
    def load(cls, path: str | None = None) -> "AppAllowlist":
        logger = logging.getLogger(__name__)
        config_path = Path(path or os.getenv("LEO_APP_ALLOWLIST_PATH", "configs/app_allowlist.yaml"))
        if not config_path.exists():
            return cls({}, {}, source_path=str(config_path))

        try:
            with config_path.open("r", encoding="utf-8") as handle:
                payload = yaml.safe_load(handle) or {}
        except Exception as error:
            logger.warning("Failed to load app allowlist from %s: %s", config_path, error)
            return cls({}, {}, source_path=str(config_path))

        if not isinstance(payload, dict):
            return cls({}, {}, source_path=str(config_path))

        platform_name = _platform_name()
        raw_apps = payload.get("apps")
        if not isinstance(raw_apps, dict):
            return cls({}, {}, source_path=str(config_path))

        apps: dict[str, ResolvedApp] = {}
        aliases: dict[str, set[str]] = {}
        for app_key, app_payload in raw_apps.items():
            if not isinstance(app_payload, dict):
                continue
            platform_payload = app_payload.get(platform_name)
            if not isinstance(platform_payload, dict):
                continue
            command = str(platform_payload.get("command") or "").strip()
            if not command:
                continue
            normalized_key = _normalize_lookup_key(str(app_key))
            apps[normalized_key] = ResolvedApp(name=normalized_key, command=command, platform=platform_name)
            aliases.setdefault(normalized_key, set()).add(normalized_key)
            raw_aliases = app_payload.get("aliases", [])
            if isinstance(raw_aliases, list):
                for alias in raw_aliases:
                    normalized_alias = _normalize_lookup_key(str(alias))
                    if normalized_alias:
                        aliases.setdefault(normalized_alias, set()).add(normalized_key)

        frozen_aliases = {alias: tuple(sorted(app_keys)) for alias, app_keys in aliases.items()}
        return cls(apps, frozen_aliases, source_path=str(config_path))

    def resolve(self, app_name: str, platform_name: str | None = None) -> ResolvedApp | None:
        resolution = self.resolve_match(app_name, platform_name=platform_name)
        return resolution.resolved_app

    def resolve_match(self, app_name: str, platform_name: str | None = None) -> AppResolution:
        target_platform = (platform_name or _platform_name()).lower()
        if target_platform != _platform_name():
            return AppResolution(resolved_app=None, matched_input=_normalize_lookup_key(app_name))
        normalized = _normalize_lookup_key(app_name)
        app_keys = self._aliases.get(normalized)
        if not app_keys:
            return AppResolution(resolved_app=None, matched_input=normalized)
        if len(app_keys) > 1:
            return AppResolution(resolved_app=None, matched_input=normalized, ambiguous=True)
        app_key = app_keys[0]
        return AppResolution(resolved_app=self._apps.get(app_key), matched_input=normalized)


def _normalize_lookup_key(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _platform_name() -> str:
    system = platform.system().lower()
    if system.startswith("win"):
        return "windows"
    if system == "darwin":
        return "macos"
    if system == "linux":
        return "linux"
    return system
