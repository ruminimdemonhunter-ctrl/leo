from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from memory.core.conversation_memory import parse_utc_timestamp, serialize_utc_timestamp

if TYPE_CHECKING:
    from memory.repositories.contact_repository import ContactRepository


_ALLOWED_CHANNELS = {"whatsapp", "email", "sms", "discord", "telegram", "other"}
_BLOCKED_SECRET_PATTERNS = ("password", "secret key", "api key", "token", "chat lock code")


@dataclass(frozen=True, slots=True)
class ContactMemoryRecord:
    contact_id: str
    display_name: str
    aliases: tuple[str, ...] = field(default_factory=tuple)
    preferred_channel: str | None = None
    channel_hint: str | None = None
    notes: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        *,
        display_name: str,
        aliases: list[str] | tuple[str, ...] | None = None,
        preferred_channel: str | None = None,
        channel_hint: str | None = None,
        notes: str | None = None,
        created_at: datetime | None = None,
        updated_at: datetime | None = None,
    ) -> "ContactMemoryRecord":
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        updated = (updated_at or timestamp).astimezone(UTC)
        return cls(
            contact_id=str(uuid4()),
            display_name=validate_contact_display_name(display_name),
            aliases=normalize_contact_aliases(aliases),
            preferred_channel=normalize_contact_channel(preferred_channel),
            channel_hint=validate_contact_text(channel_hint, field_name="channel hint"),
            notes=validate_contact_text(notes, field_name="notes"),
            created_at=timestamp,
            updated_at=updated,
        )

    def updated(
        self,
        *,
        aliases: list[str] | tuple[str, ...] | None = None,
        preferred_channel: str | None = None,
        channel_hint: str | None = None,
        notes: str | None = None,
    ) -> "ContactMemoryRecord":
        return replace(
            self,
            aliases=normalize_contact_aliases(aliases),
            preferred_channel=normalize_contact_channel(preferred_channel),
            channel_hint=validate_contact_text(channel_hint, field_name="channel hint"),
            notes=validate_contact_text(notes, field_name="notes"),
            updated_at=datetime.now(UTC),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "contact_id": self.contact_id,
            "display_name": self.display_name,
            "aliases": list(self.aliases),
            "preferred_channel": self.preferred_channel,
            "channel_hint": self.channel_hint,
            "notes": self.notes,
            "created_at": serialize_utc_timestamp(self.created_at),
            "updated_at": serialize_utc_timestamp(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "ContactMemoryRecord":
        return cls(
            contact_id=str(data["contact_id"]),
            display_name=validate_contact_display_name(str(data["display_name"])),
            aliases=normalize_contact_aliases(data.get("aliases")),
            preferred_channel=normalize_contact_channel(data.get("preferred_channel")),
            channel_hint=validate_contact_text(data.get("channel_hint"), field_name="channel hint"),
            notes=validate_contact_text(data.get("notes"), field_name="notes"),
            created_at=parse_utc_timestamp(str(data["created_at"])),
            updated_at=parse_utc_timestamp(str(data["updated_at"])),
        )


class _InMemoryContactRepository:
    def __init__(self) -> None:
        self._records: dict[str, ContactMemoryRecord] = {}

    def create(self, record: ContactMemoryRecord) -> ContactMemoryRecord:
        self._records[record.contact_id] = record
        return record

    def list_contacts(self) -> tuple[ContactMemoryRecord, ...]:
        return tuple(sorted(self._records.values(), key=lambda item: item.display_name.lower()))

    def get(self, contact_id: str) -> ContactMemoryRecord | None:
        return self._records.get(contact_id)

    def find(self, query: str) -> tuple[ContactMemoryRecord, ...]:
        normalized_query = normalize_contact_query(query)
        matches = [
            record
            for record in self._records.values()
            if normalized_query in normalize_contact_query(record.display_name)
            or any(normalized_query in normalize_contact_query(alias) for alias in record.aliases)
        ]
        return tuple(sorted(matches, key=lambda item: item.display_name.lower()))

    def delete(self, contact_id: str) -> bool:
        return self._records.pop(contact_id, None) is not None


class ContactMemory:
    def __init__(self, repository: "ContactRepository | None" = None) -> None:
        self._repository = repository or _InMemoryContactRepository()

    def add_contact(
        self,
        display_name: str,
        aliases: list[str] | tuple[str, ...] | None = None,
        preferred_channel: str | None = None,
        channel_hint: str | None = None,
        notes: str | None = None,
    ) -> ContactMemoryRecord:
        record = ContactMemoryRecord.create(
            display_name=display_name,
            aliases=aliases,
            preferred_channel=preferred_channel,
            channel_hint=channel_hint,
            notes=notes,
        )
        return self._repository.create(record)

    def list_contacts(self) -> tuple[ContactMemoryRecord, ...]:
        return self._repository.list_contacts()

    def get_contact(self, contact_id: str) -> ContactMemoryRecord | None:
        normalized = contact_id.strip()
        if not normalized:
            raise ValueError("Contact ID is required.")
        return self._repository.get(normalized)

    def find_contact(self, query: str) -> tuple[ContactMemoryRecord, ...]:
        normalized = normalize_contact_query(query)
        if not normalized:
            raise ValueError("Contact query is required.")
        return self._repository.find(normalized)

    def delete_contact(self, contact_id: str) -> bool:
        normalized = contact_id.strip()
        if not normalized:
            raise ValueError("Contact ID is required.")
        return self._repository.delete(normalized)


def validate_contact_display_name(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError("Contact display name is required.")
    return normalized


def normalize_contact_aliases(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        raise ValueError("Contact aliases must be a list.")
    normalized: list[str] = []
    seen: set[str] = set()
    for item in value:
        alias = str(item).strip()
        if not alias:
            continue
        lowered = alias.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        normalized.append(alias)
    return tuple(normalized)


def normalize_contact_channel(value: object) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    if not normalized:
        return None
    if normalized not in _ALLOWED_CHANNELS:
        raise ValueError("Preferred channel must be whatsapp, email, sms, discord, telegram, or other.")
    return normalized


def validate_contact_text(value: object, *, field_name: str) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    if not normalized:
        return None
    lowered = normalized.lower()
    if any(pattern in lowered for pattern in _BLOCKED_SECRET_PATTERNS):
        raise ValueError(f"Contact {field_name} must not store passwords, secret keys, tokens, or lock codes.")
    return normalized


def normalize_contact_query(value: str) -> str:
    return " ".join(value.strip().lower().split())
