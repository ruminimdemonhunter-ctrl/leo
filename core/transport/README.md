# Transport

`core/transport` provides bounded async message transport for events without replacing direct `EventBus` dispatch.

- `MessageQueue` stores events in an asyncio priority queue with bounded capacity.
- `QueuePolicy` defines overflow, backpressure, retry, and dead-letter thresholds.
- `DeadLetterQueue` stores failed or unprocessable queued messages for inspection.
- `TransportManager` routes queued events into `AsyncEventLoop.dispatch(...)`.

No external brokers, distributed transport, or autonomous behavior are implemented.
