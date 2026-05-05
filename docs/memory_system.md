# Memory System

Phase 6 persists multimodal perception context alongside task/reasoning/execution records.

## Memory Tier Usage

- `WorkingMemory`: active runtime context references.
- `EpisodicMemory`: historical `MemoryRecord` entries, including multimodal artifacts.
- `WorkflowMemory`: deterministic workflow stats.
- `SemanticMemory`: placeholder embedding reference support.

## Multimodal Persistence Lifecycle

1. Vision/voice/system events arrive at orchestrator.
2. Orchestrator creates normalized contextual objects.
3. `MemoryManager.persist_perception_context(...)` writes multimodal records.
4. `MemoryRecord` is indexed and persisted in episodic memory.
5. Fused perception snapshots are also persisted.

## Repository Architecture

Primary repositories remain for tasks/requests/execution/context snapshots.
Perception artifacts are persisted through `MemoryRecord` episodic pathways to keep repository boundaries stable and extensible.

## Perception Memory Types

Common `memory_type` values added this phase:

- `screen_frame`
- `ocr_result`
- `visual_context`
- `voice_session`
- `voice_context`
- `fused_perception_context`

No autonomous memory behavior is introduced.
