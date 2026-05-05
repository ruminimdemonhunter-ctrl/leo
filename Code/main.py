from __future__ import annotations

from core.shared.assistant_identity import AssistantIdentityLoader
from interface.cli.cli_app import CLIApp
from core.orchestrator import Orchestrator


def main() -> int:
    identity = AssistantIdentityLoader().load()
    return CLIApp(orchestrator=Orchestrator(assistant_identity=identity)).run()


if __name__ == "__main__":
    raise SystemExit(main())
