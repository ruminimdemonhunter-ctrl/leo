# Runtime

Async-compatible runtime infrastructure for LEO.

## Components

- `RuntimeManager`: central startup/shutdown controller and subsystem registry.
- `AsyncEventLoop`: asyncio event dispatch wrapper with queue-ready operations.
- `TaskScheduler`: lightweight delayed/periodic task scheduler with cancellation.
- `RuntimeState`: typed runtime health and subsystem status model.

The runtime layer is additive. Existing synchronous event dispatch and lifecycle calls remain available.
