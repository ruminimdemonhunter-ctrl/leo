# LEO

LEO is a Windows-first AI assistant foundation intended to grow into a modular cognitive operating system.

This repository currently contains only architecture scaffolding. It does not implement reasoning, voice, UI, automation, semantic recall, or autonomous execution.

## Goals

- Keep subsystems isolated behind clean interfaces.
- Use event-driven communication between modules.
- Make memory, perception, intelligence, execution, and interface layers independently testable.
- Preserve a production-style layout for future expansion.

## Current Scope

- Core event model and event bus.
- Orchestrator skeleton for dispatching events.
- Logging setup.
- Configuration loader structure.
- Documentation for future architecture phases.

## Planned Integrations

- SQLite for structured memory.
- ChromaDB for semantic memory.
- Ollama for local model integration.
- Flutter for a future Windows interface.

## Quick Start

```powershell
cd LEO
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Run tests once implemented:

```powershell
pytest
```

TODO: Add application entrypoints after the runtime lifecycle is defined.
