# Observability

`core/observability` provides passive runtime visibility without changing LEO behavior.

- `MetricsRegistry` stores typed counter, timing, queue, and subsystem metrics.
- `TraceRecorder` stores timestamped event, execution, and reasoning trace entries.
- `HealthMonitor` tracks subsystem health states and heartbeats.
- `RuntimeMetrics` exposes convenience helpers for queue depth, event latency, execution timings, scheduler snapshots, retries, and failures.

This package is in-memory only and is intended to remain compatible with future Prometheus or OpenTelemetry exporters.
