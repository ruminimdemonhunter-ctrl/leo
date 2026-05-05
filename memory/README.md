# Memory

Structured persistent cognition infrastructure with deterministic, non-autonomous behavior.

## Core

- `memory/core/memory_manager.py`: tier coordination and routing
- `memory/core/working_memory.py`: active session state
- `memory/core/episodic_memory.py`: historical record storage
- `memory/core/workflow_memory.py`: workflow metadata + stats
- `memory/core/semantic_memory.py`: semantic retrieval scaffold
- `memory/core/memory_record.py`: canonical memory record model
- `memory/core/memory_indexer.py`: lightweight in-process indexing

## Repositories

SQLite-ready persistence scaffolding:

- `task_repository.py`
- `execution_repository.py`
- `parsed_request_repository.py`
- `context_snapshot_repository.py`

Memory stores and retrieves explicit state only; it does not plan or execute behavior.
