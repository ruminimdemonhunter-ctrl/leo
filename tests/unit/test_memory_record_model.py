from memory.core.memory_record import MemoryRecord


def test_memory_record_serialization_roundtrip() -> None:
    record = MemoryRecord.create(
        memory_type="parsed_request",
        source="orchestrator",
        payload={"request_id": "r1"},
        tags=("parsed",),
        embedding_reference="emb://1",
        metadata={"task_id": "t1"},
    )

    restored = MemoryRecord.from_dict(record.to_dict())

    assert restored == record
