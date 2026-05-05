# Lifecycle

Defines startup/shutdown contracts and a minimal lifecycle manager for future module orchestration.

## Components

- `startup.py`: startup hook contract.
- `shutdown.py`: shutdown hook contract.
- `lifecycle_manager.py`: ordered startup and reverse-order shutdown coordination.

## Async Compatibility

`LifecycleManager.async_start()` and `LifecycleManager.async_stop()` call async runtime hooks when
available, while preserving the existing synchronous startup/shutdown behavior.
