# Event System

The event system is the communication backbone between LEO modules.

## Event Families

Perception events:

- `resource.usage.updated`
- `process.list.updated`
- `window.focus.changed`
- `system.context.updated`
- `screen.captured`
- `ocr.completed`
- `ui.state.updated`
- `voice.session.started`
- `voice.transcribed`
- `perception.fused`

Intent events:

- `user.request.received`
- `request.normalized`
- `intent.classified`
- `entities.extracted`
- `goal.mapped`

Planning/reasoning events:

- `plan.created`
- `plan.step.started`
- `plan.step.completed`
- `plan.step.failed`
- `plan.execution.completed`
- `plan.checkpoint.created`
- `plan.recovered`
- `plan.recovery.failed`
- `recovery.triggered`
- `reasoning.trace.created`

Execution safety events:

- `action.requested`
- `action.validated`
- `action.blocked`
- `action.executed`
- `action.verified`

Memory persistence events:

- `memory.record.created`
- `memory.record.indexed`
- `task.persisted`
- `execution.persisted`
- `context.snapshot.persisted`

## Multimodal Fusion Event Flow

1. `screen.captured` arrives.
2. OCR/UI processing emits `ocr.completed` and `ui.state.updated`.
3. `voice.transcribed` updates voice context.
4. Fusion engine emits `perception.fused` with unified snapshot.
5. Memory manager persists multimodal/fused records.

All flows remain deterministic and observational.

## Async Transport Flow

The transport layer is optional infrastructure for bounded async delivery.

1. Events may be sent directly through `EventBus.dispatch(...)` or routed through `TransportManager`.
2. `TransportManager.route_event(...)` places events into a named `MessageQueue`.
3. `MessageQueue` applies priority ordering, bounded capacity, timeout behavior, and overflow policy.
4. `TransportManager.dispatch_next(...)` forwards dequeued messages to `AsyncEventLoop.dispatch(...)`.
5. `AsyncEventLoop` calls `EventBus.async_dispatch(...)`, preserving existing handler ordering.
6. Failed queued messages are retried or moved to `DeadLetterQueue` based on `QueuePolicy`.

This phase does not add distributed brokers, background consumers, or autonomous dispatch loops.

## Event Observability

`EventBus` can be instrumented with `MetricsRegistry` and `TraceRecorder`.

- dispatch counters are recorded per event type
- handler counts are recorded per event type
- dispatch duration is recorded in milliseconds
- event latency is measured from event timestamp to dispatch completion
- event trace entries preserve event id, source, correlation id, and tags

Instrumentation is passive. It does not change handler ordering, event routing, or exception behavior.

## Durable Recovery Events

Durable recovery adds three planning/runtime events:

- `plan.checkpoint.created`: emitted after a durable plan checkpoint is written.
- `plan.recovered`: emitted after an incomplete plan is reconciled into safe resumable or blocked state.
- `plan.recovery.failed`: emitted when recovery cannot reconcile a persisted plan.

These events are audit signals only. They do not execute actions or restart steps.
