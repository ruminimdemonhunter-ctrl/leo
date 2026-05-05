from __future__ import annotations

from pathlib import Path

from memory.core.contact_memory import ContactMemoryRecord
from memory.sqlite.contact_store import ContactStore


class ContactRepository:
    def __init__(self, db_path: str | Path) -> None:
        self._store = ContactStore(db_path)

    def create(self, record: ContactMemoryRecord) -> ContactMemoryRecord:
        return self._store.create(record)

    def list_contacts(self) -> tuple[ContactMemoryRecord, ...]:
        return self._store.list_contacts()

    def get(self, contact_id: str) -> ContactMemoryRecord | None:
        return self._store.get(contact_id)

    def find(self, query: str) -> tuple[ContactMemoryRecord, ...]:
        return self._store.find(query)

    def delete(self, contact_id: str) -> bool:
        return self._store.delete(contact_id)
