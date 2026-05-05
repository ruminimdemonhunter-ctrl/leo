from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


@dataclass(frozen=True)
class AppConfig:
    environment: str
    log_level: str
    log_file: Path
    sqlite_path: Path
    chroma_path: Path
    ollama_base_url: str
    perception_polling_intervals: dict[str, float]
    perception_monitors_enabled: dict[str, bool]
    perception_resource_thresholds: dict[str, float]
    intent_confidence_thresholds: dict[str, float]
    intent_enabled_families: tuple[str, ...]
    intent_normalization_rules: dict[str, bool]
    execution_safety_thresholds: dict[str, str]
    execution_blocked_action_categories: tuple[str, ...]
    execution_confirmation_required: tuple[str, ...]
    execution_adapters_enabled: dict[str, bool]
    memory_retention_policies: dict[str, int]
    memory_working_limits: dict[str, int]
    memory_episodic_limits: dict[str, int]
    memory_semantic_flags: dict[str, bool]
    memory_repository_settings: dict[str, str | int]
    reasoning_planning_enabled: bool
    reasoning_retry_limits: dict[str, int]
    reasoning_dependency_validation: dict[str, bool]
    reasoning_recovery_thresholds: dict[str, int]
    reasoning_trace_retention: dict[str, int]
    perception_screen_capture: dict[str, str | int | bool]
    perception_ocr: dict[str, str | bool]
    perception_voice: dict[str, str | int | bool]
    perception_transcription: dict[str, str | float]
    perception_fusion: dict[str, int | bool]


class ConfigManager:
    """Loads environment and file-based configuration without owning runtime state."""

    def __init__(self, config_path: str | Path | None = None) -> None:
        load_dotenv()
        self._config_path = Path(
            config_path or os.getenv("LEO_CONFIG_FILE", "configs/default.yaml")
        )

    def load(self) -> AppConfig:
        raw = self._load_yaml(self._config_path)
        logging_config = raw.get("logging", {})
        memory_config = raw.get("memory", {})
        retention_config = memory_config.get("retention_policies", {})
        working_limits_config = memory_config.get("working_memory_limits", {})
        episodic_limits_config = memory_config.get("episodic_history_limits", {})
        semantic_flags_config = memory_config.get("semantic_memory_flags", {})
        repository_settings_config = memory_config.get("repository_settings", {})
        ollama_config = raw.get("ollama", {})
        perception_config = raw.get("perception", {})
        polling_config = perception_config.get("polling", {})
        enabled_config = perception_config.get("enabled", {})
        threshold_config = perception_config.get("resource_thresholds", {})
        screen_capture_config = perception_config.get("screen_capture", {})
        ocr_config = perception_config.get("ocr", {})
        voice_config = perception_config.get("voice", {})
        transcription_config = perception_config.get("transcription", {})
        fusion_config = perception_config.get("fusion", {})
        intent_config = raw.get("intent", {})
        confidence_config = intent_config.get("confidence_thresholds", {})
        intent_families = intent_config.get("enabled_families", [])
        normalization_config = intent_config.get("normalization", {})
        execution_config = raw.get("execution", {})
        execution_thresholds = execution_config.get("safety_thresholds", {})
        blocked_actions = execution_config.get("blocked_action_categories", [])
        confirmation_required = execution_config.get("confirmation_required", [])
        execution_adapters = execution_config.get("adapters", {})
        reasoning_config = raw.get("reasoning", {})
        reasoning_retry_config = reasoning_config.get("retry_limits", {})
        reasoning_dependency_config = reasoning_config.get("dependency_validation", {})
        reasoning_recovery_config = reasoning_config.get("recovery_thresholds", {})
        reasoning_trace_config = reasoning_config.get("trace_retention", {})

        return AppConfig(
            environment=os.getenv("LEO_ENV", raw.get("environment", "development")),
            log_level=os.getenv("LEO_LOG_LEVEL", logging_config.get("level", "INFO")),
            log_file=Path(logging_config.get("file", "logs/leo.log")),
            sqlite_path=Path(os.getenv("LEO_SQLITE_PATH", memory_config.get("sqlite_path", "data/sqlite/leo.db"))),
            chroma_path=Path(os.getenv("LEO_CHROMA_PATH", memory_config.get("chroma_path", "data/chroma"))),
            ollama_base_url=os.getenv(
                "LEO_OLLAMA_BASE_URL",
                ollama_config.get("base_url", "http://localhost:11434"),
            ),
            perception_polling_intervals={
                "resource_interval_seconds": float(polling_config.get("resource_interval_seconds", 1.0)),
                "process_interval_seconds": float(polling_config.get("process_interval_seconds", 2.0)),
                "window_interval_seconds": float(polling_config.get("window_interval_seconds", 1.0)),
            },
            perception_monitors_enabled={
                "resource_monitor": bool(enabled_config.get("resource_monitor", True)),
                "process_monitor": bool(enabled_config.get("process_monitor", True)),
                "window_monitor": bool(enabled_config.get("window_monitor", True)),
            },
            perception_resource_thresholds={
                "cpu_percent_warn": float(threshold_config.get("cpu_percent_warn", 80.0)),
                "memory_percent_warn": float(threshold_config.get("memory_percent_warn", 80.0)),
                "disk_usage_warn": float(threshold_config.get("disk_usage_warn", 85.0)),
            },
            intent_confidence_thresholds={
                "high": float(confidence_config.get("high", 0.8)),
                "medium": float(confidence_config.get("medium", 0.6)),
                "low": float(confidence_config.get("low", 0.4)),
            },
            intent_enabled_families=tuple(str(family) for family in intent_families),
            intent_normalization_rules={
                "lowercase": bool(normalization_config.get("lowercase", True)),
                "collapse_whitespace": bool(normalization_config.get("collapse_whitespace", True)),
                "normalize_punctuation": bool(normalization_config.get("normalize_punctuation", True)),
            },
            execution_safety_thresholds={
                "max_allowed_risk": str(execution_thresholds.get("max_allowed_risk", "warning")),
            },
            execution_blocked_action_categories=tuple(str(item) for item in blocked_actions),
            execution_confirmation_required=tuple(str(item) for item in confirmation_required),
            execution_adapters_enabled={
                "application_adapter": bool(execution_adapters.get("application_adapter", True)),
                "process_adapter": bool(execution_adapters.get("process_adapter", True)),
                "filesystem_adapter": bool(execution_adapters.get("filesystem_adapter", True)),
            },
            memory_retention_policies={
                "task_days": int(retention_config.get("task_days", 180)),
                "execution_days": int(retention_config.get("execution_days", 180)),
                "context_days": int(retention_config.get("context_days", 30)),
                "episodic_days": int(retention_config.get("episodic_days", 365)),
            },
            memory_working_limits={
                "max_active_tasks": int(working_limits_config.get("max_active_tasks", 100)),
                "max_recent_context": int(working_limits_config.get("max_recent_context", 20)),
                "max_temporary_entries": int(working_limits_config.get("max_temporary_entries", 200)),
            },
            memory_episodic_limits={
                "default_recent_limit": int(episodic_limits_config.get("default_recent_limit", 100)),
                "max_query_limit": int(episodic_limits_config.get("max_query_limit", 500)),
            },
            memory_semantic_flags={
                "enabled": bool(semantic_flags_config.get("enabled", False)),
                "allow_embedding_references": bool(
                    semantic_flags_config.get("allow_embedding_references", True)
                ),
            },
            memory_repository_settings={
                "sqlite_busy_timeout_ms": int(repository_settings_config.get("sqlite_busy_timeout_ms", 2000)),
                "sqlite_journal_mode": str(repository_settings_config.get("sqlite_journal_mode", "WAL")),
            },
            reasoning_planning_enabled=bool(reasoning_config.get("planning_enabled", True)),
            reasoning_retry_limits={
                "max_step_retries": int(reasoning_retry_config.get("max_step_retries", 1)),
            },
            reasoning_dependency_validation={
                "detect_cycles": bool(reasoning_dependency_config.get("detect_cycles", True)),
                "require_declared_dependencies": bool(
                    reasoning_dependency_config.get("require_declared_dependencies", True)
                ),
            },
            reasoning_recovery_thresholds={
                "max_failed_steps": int(reasoning_recovery_config.get("max_failed_steps", 5)),
            },
            reasoning_trace_retention={
                "max_traces_in_working_memory": int(
                    reasoning_trace_config.get("max_traces_in_working_memory", 200)
                ),
            },
            perception_screen_capture={
                "enabled": bool(screen_capture_config.get("enabled", True)),
                "reference_directory": str(screen_capture_config.get("reference_directory", "data/frames")),
                "max_frames_per_minute": int(screen_capture_config.get("max_frames_per_minute", 12)),
            },
            perception_ocr={
                "enabled": bool(ocr_config.get("enabled", True)),
                "provider": str(ocr_config.get("provider", "placeholder")),
                "normalize_text": bool(ocr_config.get("normalize_text", True)),
            },
            perception_voice={
                "enabled": bool(voice_config.get("enabled", True)),
                "max_session_minutes": int(voice_config.get("max_session_minutes", 10)),
                "max_frame_duration_ms": int(voice_config.get("max_frame_duration_ms", 10000)),
                "reference_directory": str(voice_config.get("reference_directory", "data/audio_frames")),
            },
            perception_transcription={
                "provider": str(transcription_config.get("provider", "placeholder")),
                "language": str(transcription_config.get("language", "en")),
                "confidence_threshold": float(transcription_config.get("confidence_threshold", 0.5)),
            },
            perception_fusion={
                "enabled": bool(fusion_config.get("enabled", True)),
                "max_snapshots_in_memory": int(fusion_config.get("max_snapshots_in_memory", 200)),
            },
        )

    @staticmethod
    def _load_yaml(path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}

        with path.open("r", encoding="utf-8") as config_file:
            data = yaml.safe_load(config_file) or {}

        if not isinstance(data, dict):
            raise ValueError(f"Config file must contain a mapping: {path}")

        return data
