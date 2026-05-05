from typing import TypedDict


class TaskSchema(TypedDict):
    task_id: str
    created_at: str
    updated_at: str
    status: str
    priority: int
    source: str
    goal: str
    context: dict[str, object]
    metadata: dict[str, object]
