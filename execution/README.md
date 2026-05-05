# Execution

Safe, deterministic execution architecture with explicit policy and validation gates.

## Modules

- `execution/core`: action request/result models, policy, safety validator, verification, manager.
- `execution/adapters`: safe adapters for application inspection, process inspection, and filesystem read/list.

Execution is policy-governed and auditable. No autonomous behavior is implemented.
