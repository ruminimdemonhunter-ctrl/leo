# Architecture

LEO is organized as independently testable backend subsystems connected through versioned events and stable contracts.

## Major Modules

- `core`: event bus, orchestrator, lifecycle, and shared contracts.
- `perception`: deterministic system, text, vision, and voice perception.
- `intelligence`: deterministic planning/reasoning foundation.
- `execution`: safety-validated action execution.
- `memory`: tiered persistence and cognition records.

## Multimodal Perception Flow

1. `ScreenCaptureManager` emits `screen.captured` with `ScreenFrame` reference metadata.
2. Orchestrator runs OCR normalization and emits `ocr.completed`.
3. Orchestrator extracts UI state and emits `ui.state.updated`.
4. `VoiceInputManager` emits `voice.session.started` and `voice.transcribed`.
5. `PerceptionFusionEngine` combines latest visual, voice, system, and semantic context.
6. Fused context emits `perception.fused` and is persisted through `MemoryManager`.

## Fusion Architecture

`PerceptionFusionEngine` builds a unified snapshot from:

- visual context
- voice context
- system context
- semantic context placeholder

Timestamp alignment is placeholder-based and deterministic.

## Screen Lifecycle

- capture metadata
- create frame reference/path placeholder
- OCR normalization
- UI state extraction
- persistence as memory records

No raw screenshot bytes are kept in in-memory structures.

## Voice Lifecycle

- explicit session start/stop
- audio frame creation with file reference placeholder
- placeholder transcription call
- voice context creation/persistence

## OCR Pipeline

- extraction interface
- whitespace/newline normalization
- confidence placeholder metadata

No heavy OCR engine integration in this phase.

## Perception Fusion Roadmap

Current fusion is deterministic field aggregation with event publication.
Future phases can add async alignment, richer modality weighting, and model-assisted fusion without changing safety boundaries.

## Runtime Lifecycle Flow

`core/runtime` provides async-compatible runtime infrastructure without replacing the deterministic synchronous paths.

- `RuntimeManager` owns subsystem registration, startup, shutdown, and runtime health state.
- `AsyncEventLoop` wraps `EventBus.async_dispatch(...)` and provides queue-ready dispatch helpers.
- `TaskScheduler` supports delayed and periodic asyncio tasks with cancellation.
- `RuntimeState` tracks runtime status, subsystem status, timestamps, and error state.

Startup flow:

1. Register runtime subsystems with optional startup/shutdown hooks.
2. Call `RuntimeManager.async_start()` or register it with `LifecycleManager`.
3. Subsystems move through `registered -> starting -> running`.
4. Runtime state moves through `stopped -> starting -> running`.

Shutdown flow:

1. Call `RuntimeManager.async_shutdown()` or lifecycle `stop`.
2. Subsystems are stopped in reverse registration order.
3. Scheduled tasks are cancelled through `TaskScheduler.cancel_all()`.
4. Runtime state moves through `stopping -> stopped`, or `error` if shutdown hooks fail.

Existing synchronous `EventBus.dispatch(...)`, `LifecycleManager.start()`, and `LifecycleManager.stop()` remain intact.

## Transport Flow

`core/transport` adds bounded async message routing without changing direct event semantics.

- `MessageQueue` stores `Event` objects as typed `QueuedMessage` records in a bounded asyncio priority queue.
- `QueuePolicy` defines queue capacity, overflow handling, retry limits, backpressure behavior, and dead-letter thresholds.
- `TransportManager` registers named queues and routes queued events into `AsyncEventLoop.dispatch(...)`.
- `DeadLetterQueue` keeps failed or unprocessable messages available for deterministic inspection.

Queued transport flow:

1. A subsystem calls `TransportManager.route_event(...)` or `AsyncEventLoop.route(...)`.
2. The event is wrapped in a `QueuedMessage` with priority, sequence, retry metadata, and creation timestamp.
3. `MessageQueue` enforces capacity and policy before accepting the message.
4. `TransportManager.dispatch_next(...)` dequeues the highest-priority eligible message.
5. Dispatch uses the existing `EventBus.async_dispatch(...)` path.
6. Failed dispatches are retried according to `QueuePolicy`; exhausted messages are moved to `DeadLetterQueue`.

Direct `EventBus.dispatch(...)` and `EventBus.async_dispatch(...)` remain available and preserve current deterministic behavior.

## Observability Architecture

`core/observability` provides passive runtime visibility without changing control flow.

- `MetricsRegistry` records typed counter, timing, queue, and subsystem metrics.
- `TraceRecorder` stores timestamped event, execution, and reasoning trace entries.
- `HealthMonitor` tracks subsystem health, heartbeat timestamps, degraded states, and errors.
- `RuntimeMetrics` provides convenience helpers for queue depth, event latency, execution duration, scheduler snapshots, retries, and failures.

Observability flow:

1. `RuntimeManager` owns default observability services and passes them to runtime subsystems.
2. `EventBus` records dispatch counters, handler counts, event latency, and dispatch duration.
3. `TransportManager` records queue depth, retry/failure counters, and dead-letter metrics.
4. `ExecutionManager` records execution timing and execution trace entries.
5. `Planner` and `ReasoningEngine` record deterministic planning/reasoning trace entries.
6. `HealthMonitor` produces snapshots for runtime health inspection.

The observability layer is in-memory only and exporter-ready for future Prometheus/OpenTelemetry integration.

## Durable Execution Flow

`intelligence/planning` and `core/runtime` now provide durable plan recovery primitives.

- `DurablePlanStore` persists `PlanGraph` state, step state, retry metadata, and checkpoints in SQLite.
- `PlanCheckpoint` captures timestamped execution snapshots, verification snapshots, and recovery metadata.
- `RecoveryCoordinator` loads incomplete plans during runtime startup and reconciles interrupted steps deterministically.

Durable execution flow:

1. `Planner` can persist newly created plans through `DurablePlanStore`.
2. `ExecutionCoordinator` can checkpoint plan state on step transitions and retry scheduling.
3. Checkpoints emit `plan.checkpoint.created` and may be mirrored into `MemoryManager`.
4. `RuntimeManager` starts `RecoveryCoordinator` as a subsystem.
5. Recovery loads incomplete plans, marks safe interrupted steps as `ready`, and blocks unsafe or unverified interrupted steps.
6. Recovery emits `plan.recovered` or `plan.recovery.failed`.

Recovery is reconciliation only. It does not execute plan steps, create hidden retries, or bypass execution safety.

Safety guarantees:

- dangerous actions are never resumed automatically
- interrupted steps with verification requirements are blocked
- failed and blocked steps remain terminal
- all recovery decisions are persisted as checkpoints
- recovery behavior is deterministic and policy-free in this phase
