from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.session_profile_repository import SessionProfileRepository


@dataclass(frozen=True, slots=True)
class SessionProfileApp:
    app_alias: str
    purpose: str
    requires_confirmation: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "app_alias": self.app_alias,
            "purpose": self.purpose,
            "requires_confirmation": self.requires_confirmation,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "SessionProfileApp":
        return cls(
            app_alias=str(data["app_alias"]),
            purpose=str(data["purpose"]),
            requires_confirmation=bool(data["requires_confirmation"]),
        )


@dataclass(frozen=True, slots=True)
class SessionProfileContextItem:
    type: str
    description: str
    parameters: dict[str, object]

    def to_dict(self) -> dict[str, object]:
        return {
            "type": self.type,
            "description": self.description,
            "parameters": dict(self.parameters),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "SessionProfileContextItem":
        return cls(
            type=str(data["type"]),
            description=str(data["description"]),
            parameters=dict(data["parameters"]),
        )


@dataclass(frozen=True, slots=True)
class SessionProfileRecord:
    profile_id: str
    name: str
    description: str
    apps: tuple[SessionProfileApp, ...]
    context_items: tuple[SessionProfileContextItem, ...]
    associated_project_id: str | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_used_at: datetime | None = None

    @classmethod
    def create(
        cls,
        *,
        name: str,
        description: str,
        apps: list[SessionProfileApp] | tuple[SessionProfileApp, ...],
        context_items: list[SessionProfileContextItem] | tuple[SessionProfileContextItem, ...],
        associated_project_id: str | None = None,
        tags: list[str] | tuple[str, ...] | None = None,
        created_at: datetime | None = None,
        updated_at: datetime | None = None,
        last_used_at: datetime | None = None,
    ) -> "SessionProfileRecord":
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        updated = (updated_at or timestamp).astimezone(UTC)
        return cls(
            profile_id=str(uuid4()),
            name=name,
            description=description,
            apps=tuple(apps),
            context_items=tuple(context_items),
            associated_project_id=associated_project_id,
            tags=tuple(tags or ()),
            created_at=timestamp,
            updated_at=updated,
            last_used_at=last_used_at.astimezone(UTC) if last_used_at else None,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "profile_id": self.profile_id,
            "name": self.name,
            "description": self.description,
            "apps": [app.to_dict() for app in self.apps],
            "context_items": [item.to_dict() for item in self.context_items],
            "associated_project_id": self.associated_project_id,
            "tags": list(self.tags),
            "created_at": serialize_utc_timestamp(self.created_at),
            "updated_at": serialize_utc_timestamp(self.updated_at),
            "last_used_at": serialize_utc_timestamp(self.last_used_at) if self.last_used_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "SessionProfileRecord":
        return cls(
            profile_id=str(data["profile_id"]),
            name=str(data["name"]),
            description=str(data["description"]),
            apps=tuple(SessionProfileApp.from_dict(app) for app in data.get("apps", []) if isinstance(app, dict)),
            context_items=tuple(
                SessionProfileContextItem.from_dict(item) for item in data.get("context_items", []) if isinstance(item, dict)
            ),
            associated_project_id=str(data["associated_project_id"]) if data.get("associated_project_id") is not None else None,
            tags=tuple(str(tag) for tag in data.get("tags", [])),
            created_at=parse_utc_timestamp(str(data["created_at"])),
            updated_at=parse_utc_timestamp(str(data["updated_at"])),
            last_used_at=parse_utc_timestamp(str(data["last_used_at"])) if data.get("last_used_at") else None,
        )


class _InMemorySessionProfileRepository:
    def __init__(self) -> None:
        self._profiles: dict[str, SessionProfileRecord] = {}

    def create(self, profile: SessionProfileRecord) -> SessionProfileRecord:
        self._profiles[profile.profile_id] = profile
        return profile

    def list_profiles(self) -> tuple[SessionProfileRecord, ...]:
        return tuple(self._profiles.values())

    def get(self, profile_id: str) -> SessionProfileRecord | None:
        return self._profiles.get(profile_id)

    def delete(self, profile_id: str) -> bool:
        return self._profiles.pop(profile_id, None) is not None


class SessionProfileMemory:
    def __init__(self, repository: "SessionProfileRepository | None" = None) -> None:
        self._repository = repository or _InMemorySessionProfileRepository()

    def create_profile(
        self,
        *,
        name: str,
        description: str,
        apps: list[dict[str, object]] | list[SessionProfileApp],
        context_items: list[dict[str, object]] | list[SessionProfileContextItem],
        associated_project_id: str | None = None,
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> SessionProfileRecord:
        normalized_apps = validate_session_profile_apps(apps)
        normalized_context_items = validate_session_profile_context_items(context_items)
        profile = SessionProfileRecord.create(
            name=name,
            description=description,
            apps=normalized_apps,
            context_items=normalized_context_items,
            associated_project_id=associated_project_id,
            tags=tags,
        )
        return self._repository.create(profile)

    def list_profiles(self) -> tuple[SessionProfileRecord, ...]:
        return self._repository.list_profiles()

    def get_profile(self, profile_id: str) -> SessionProfileRecord | None:
        return self._repository.get(profile_id)

    def delete_profile(self, profile_id: str) -> bool:
        return self._repository.delete(profile_id)


def validate_session_profile_apps(apps: object) -> list[SessionProfileApp]:
    if not isinstance(apps, (list, tuple)) or not apps:
        raise ValueError("Session profile apps must be a non-empty list.")
    normalized_apps: list[SessionProfileApp] = []
    for app in apps:
        if isinstance(app, SessionProfileApp):
            if not app.app_alias.strip() or not app.requires_confirmation:
                raise ValueError("Session profile apps must have a non-empty alias and require confirmation.")
            normalized_apps.append(app)
            continue
        if not isinstance(app, dict):
            raise ValueError("Session profile apps must be structured objects.")
        required_keys = {"app_alias", "purpose", "requires_confirmation"}
        if not required_keys.issubset(app):
            raise ValueError("Session profile apps require app_alias, purpose, and requires_confirmation.")
        app_alias = str(app["app_alias"]).strip()
        purpose = str(app["purpose"]).strip()
        requires_confirmation = bool(app["requires_confirmation"])
        if not app_alias or not purpose or not requires_confirmation:
            raise ValueError("Session profile apps must have a non-empty alias and require confirmation.")
        normalized_apps.append(
            SessionProfileApp(
                app_alias=app_alias,
                purpose=purpose,
                requires_confirmation=requires_confirmation,
            )
        )
    return normalized_apps


def validate_session_profile_context_items(items: object) -> list[SessionProfileContextItem]:
    if not isinstance(items, (list, tuple)) or not items:
        raise ValueError("Session profile context items must be a non-empty list.")
    normalized_items: list[SessionProfileContextItem] = []
    for item in items:
        if isinstance(item, SessionProfileContextItem):
            normalized_items.append(item)
            continue
        if not isinstance(item, dict):
            raise ValueError("Session profile context items must be structured objects.")
        required_keys = {"type", "description", "parameters"}
        if not required_keys.issubset(item):
            raise ValueError("Session profile context items require type, description, and parameters.")
        item_type = str(item["type"]).strip()
        description = str(item["description"]).strip()
        parameters = item["parameters"]
        if not item_type or not description or not isinstance(parameters, dict):
            raise ValueError("Session profile context items require type, description, and parameters.")
        normalized_items.append(
            SessionProfileContextItem(
                type=item_type,
                description=description,
                parameters=dict(parameters),
            )
        )
    return normalized_items
