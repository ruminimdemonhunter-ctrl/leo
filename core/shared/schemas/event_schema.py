from typing import NotRequired, TypedDict


class EventSchema(TypedDict):
    event_id: str
    timestamp: str
    source: str
    event_type: str
    payload: dict[str, object]
    priority: int
    schema_version: NotRequired[str]
    correlation_id: NotRequired[str]
    tags: NotRequired[list[str]]
