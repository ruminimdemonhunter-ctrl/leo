# LEO Engineering Standards

This project is the foundation for a production-grade Windows AI assistant. Keep changes modular, testable, and explicit.

## Architecture Rules

- Use modular architecture only.
- Do not add direct cross-module control paths.
- Communicate between major systems through events or stable interfaces.
- Keep execution safety-first; no action system may bypass safety checks.
- Avoid hardcoded workflows.
- Avoid fake implementations and simulated AI behavior.
- Keep modules independently testable.
- Prefer small typed classes and clear dataclasses over large procedural systems.
- Keep platform-specific logic isolated behind adapters.

## Module Boundaries

- `core` owns orchestration, events, lifecycle, logging, and shared contracts.
- `perception` will observe external state but must not execute actions.
- `memory` will store and retrieve state but must not decide behavior.
- `intelligence` will reason and plan but must not directly control Windows.
- `execution` will perform actions only through explicit safety gates.
- `interface` will expose user-facing adapters without owning core behavior.

## Development Expectations

- Add tests for new behavior.
- Keep comments concise and useful.
- Document architectural decisions when adding new subsystems.
- Use TODO markers for future phases instead of speculative code.

## Future Phase TODOs

- TODO: Define runtime lifecycle and shutdown contracts.
- TODO: Add persistent event audit logging.
- TODO: Add memory repository interfaces.
- TODO: Add execution safety policy interfaces.
- TODO: Add Ollama client abstraction.
- TODO: Add Flutter app shell after backend API contracts stabilize.
