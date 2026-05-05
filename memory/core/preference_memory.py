from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.preference_repository import PreferenceRepository


_ALLOWED_PREFERENCE_CATEGORIES = {"app", "workflow", "behavior", "project", "system"}


@dataclass(frozen=True, slots=True)
class PreferenceRecord:
    preference_id: str
    category: str
    key: str
    value: object
    description: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        *,
        category: str,
        key: str,
        value: object,
        description: str | None = None,
        created_at: datetime | None = None,
        updated_at: datetime | None = None,
    ) -> "PreferenceRecord":
        normalized_category = validate_preference_category(category)
        normalized_key = validate_preference_key(key)
        normalized_value = validate_preference_value(value)
        normalized_description = validate_preference_description(description)
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        updated = (updated_at or timestamp).astimezone(UTC)
        return cls(
            preference_id=str(uuid4()),
            category=normalized_category,
            key=normalized_key,
            value=normalized_value,
            description=normalized_description,
            created_at=timestamp,
            updated_at=updated,
        )

    def updated(self, *, value: object, description: str | None = None) -> "PreferenceRecord":
        return replace(
            self,
            value=validate_preference_value(value),
            description=validate_preference_description(description),
            updated_at=datetime.now(UTC),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "preference_id": self.preference_id,
            "category": self.category,
            "key": self.key,
            "value": self.value,
            "description": self.description,
            "created_at": serialize_utc_timestamp(self.created_at),
            "updated_at": serialize_utc_timestamp(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "PreferenceRecord":
        return cls(
            preference_id=str(data["preference_id"]),
            category=validate_preference_category(str(data["category"])),
            key=validate_preference_key(str(data["key"])),
            value=validate_preference_value(data["value"]),
            description=validate_preference_description(data.get("description")),
            created_at=parse_utc_timestamp(str(data["created_at"])),
            updated_at=parse_utc_timestamp(str(data["updated_at"])),
        )


class _InMemoryPreferenceRepository:
    def __init__(self) -> None:
        self._preferences_by_id: dict[str, PreferenceRecord] = {}
        self._preference_ids_by_key: dict[tuple[str, str], str] = {}

    def set(self, preference: PreferenceRecord) -> PreferenceRecord:
        existing_id = self._preference_ids_by_key.get((preference.category, preference.key))
        if existing_id is not None and existing_id != preference.preference_id:
            existing = self._preferences_by_id[existing_id]
            preference = PreferenceRecord(
                preference_id=existing.preference_id,
                category=preference.category,
                key=preference.key,
                value=preference.value,
                description=preference.description,
                created_at=existing.created_at,
                updated_at=preference.updated_at,
            )
        self._preferences_by_id[preference.preference_id] = preference
        self._preference_ids_by_key[(preference.category, preference.key)] = preference.preference_id
        return preference

    def get(self, category: str, key: str) -> PreferenceRecord | None:
        preference_id = self._preference_ids_by_key.get((category, key))
        if preference_id is None:
            return None
        return self._preferences_by_id.get(preference_id)

    def list_preferences(self, category: str | None = None) -> tuple[PreferenceRecord, ...]:
        preferences = tuple(self._preferences_by_id.values())
        if category is not None:
            preferences = tuple(preference for preference in preferences if preference.category == category)
        return tuple(sorted(preferences, key=lambda preference: (preference.category, preference.key)))

    def delete(self, preference_id: str) -> bool:
        removed = self._preferences_by_id.pop(preference_id, None)
        if removed is None:
            return False
        self._preference_ids_by_key.pop((removed.category, removed.key), None)
        return True


class PreferenceMemory:
    def __init__(self, repository: "PreferenceRepository | None" = None) -> None:
        self._repository = repository or _InMemoryPreferenceRepository()

    def set_preference(
        self,
        category: str,
        key: str,
        value: object,
        description: str | None = None,
    ) -> PreferenceRecord:
        normalized_category = validate_preference_category(category)
        normalized_key = validate_preference_key(key)
        normalized_value = validate_preference_value(value)
        normalized_description = validate_preference_description(description)
        existing = self._repository.get(normalized_category, normalized_key)
        if existing is not None:
            updated = existing.updated(value=normalized_value, description=normalized_description)
            return self._repository.set(updated)
        created = PreferenceRecord.create(
            category=normalized_category,
            key=normalized_key,
            value=normalized_value,
            description=normalized_description,
        )
        return self._repository.set(created)

    def get_preference(self, category: str, key: str) -> PreferenceRecord | None:
        return self._repository.get(validate_preference_category(category), validate_preference_key(key))

    def list_preferences(self, category: str | None = None) -> tuple[PreferenceRecord, ...]:
        normalized_category = validate_preference_category(category) if category is not None else None
        return self._repository.list_preferences(normalized_category)

    def delete_preference(self, preference_id: str) -> bool:
        if not preference_id.strip():
            raise ValueError("Preference ID is required.")
        return self._repository.delete(preference_id.strip())


def validate_preference_category(category: str) -> str:
    normalized = category.strip().lower()
    if normalized not in _ALLOWED_PREFERENCE_CATEGORIES:
        raise ValueError("Preference category must be app, workflow, behavior, project, or system.")
    return normalized


def validate_preference_key(key: str) -> str:
    normalized = key.strip()
    if not normalized:
        raise ValueError("Preference key is required.")
    return normalized


def validate_preference_description(description: object) -> str | None:
    if description is None:
        return None
    normalized = str(description).strip()
    return normalized or None


def validate_preference_value(value: object) -> object:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(key): validate_preference_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [validate_preference_value(item) for item in value]
    if isinstance(value, tuple):
        return [validate_preference_value(item) for item in value]
    raise ValueError("Preference value must be a string or JSON-serializable structured value.")
