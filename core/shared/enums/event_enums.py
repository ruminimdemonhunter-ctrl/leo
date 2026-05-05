from enum import Enum, IntEnum


class EventPriority(IntEnum):
    LOW = 10
    NORMAL = 50
    HIGH = 80
    CRITICAL = 100


class EventType(str, Enum):
    SYSTEM_STARTUP = "system.startup"
    SYSTEM_SHUTDOWN = "system.shutdown"
    USER_REQUEST_RECEIVED = "user.request.received"
    REQUEST_NORMALIZED = "request.normalized"
    INTENT_CLASSIFIED = "intent.classified"
    ENTITIES_EXTRACTED = "entities.extracted"
    GOAL_MAPPED = "goal.mapped"
    ACTION_REQUESTED = "action.requested"
    ACTION_VALIDATED = "action.validated"
    ACTION_BLOCKED = "action.blocked"
    ACTION_EXECUTED = "action.executed"
    ACTION_VERIFIED = "action.verified"
    MEMORY_RECORD_CREATED = "memory.record.created"
    MEMORY_RECORD_INDEXED = "memory.record.indexed"
    TASK_PERSISTED = "task.persisted"
    EXECUTION_PERSISTED = "execution.persisted"
    CONTEXT_SNAPSHOT_PERSISTED = "context.snapshot.persisted"
    PLAN_CREATED = "plan.created"
    PLAN_STEP_STARTED = "plan.step.started"
    PLAN_STEP_COMPLETED = "plan.step.completed"
    PLAN_STEP_FAILED = "plan.step.failed"
    PLAN_EXECUTION_COMPLETED = "plan.execution.completed"
    PLAN_CHECKPOINT_CREATED = "plan.checkpoint.created"
    PLAN_RECOVERED = "plan.recovered"
    PLAN_RECOVERY_FAILED = "plan.recovery.failed"
    RECOVERY_TRIGGERED = "recovery.triggered"
    REASONING_TRACE_CREATED = "reasoning.trace.created"
    SCREEN_CAPTURED = "screen.captured"
    OCR_COMPLETED = "ocr.completed"
    UI_STATE_UPDATED = "ui.state.updated"
    VOICE_SESSION_STARTED = "voice.session.started"
    VOICE_TRANSCRIBED = "voice.transcribed"
    PERCEPTION_FUSED = "perception.fused"
    RESOURCE_USAGE_UPDATED = "resource.usage.updated"
    PROCESS_LIST_UPDATED = "process.list.updated"
    WINDOW_FOCUS_CHANGED = "window.focus.changed"
    SYSTEM_CONTEXT_UPDATED = "system.context.updated"
    TASK_CREATED = "task.created"
    TASK_UPDATED = "task.updated"
    TASK_COMPLETED = "task.completed"
    TASK_FAILED = "task.failed"
