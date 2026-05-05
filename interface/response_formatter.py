from __future__ import annotations

from execution.core.execution_result import ExecutionResult


class ResponseFormatter:
    """Formats execution results for the text CLI."""

    def __init__(self, *, debug: bool = False) -> None:
        self._debug = debug

    def format(self, result: ExecutionResult) -> str:
        if result.success:
            response_text = result.output.get("response")
            if isinstance(response_text, str) and response_text.strip():
                return response_text.strip()
            return "LEO did not return a response."

        if self._debug:
            return str(result.to_dict())

        return result.error or "LEO could not complete that request."
