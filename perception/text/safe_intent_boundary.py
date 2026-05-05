from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class IntentBoundaryResult:
    is_action_request: bool
    category: str
    reason: str
    confidence: float


_EXPLANATORY_PREFIXES = (
    "how to ",
    "how do i ",
    "how can i ",
    "explain ",
    "teach me ",
    "what is ",
    "what's ",
    "what happens ",
    "write code that ",
    "write a python function",
    "show me how ",
    "summarize ",
)

_ACTION_RULES: tuple[tuple[str, tuple[re.Pattern[str], ...], str, float], ...] = (
    (
        "application_control",
        (
            re.compile(r"^(please )?(open|launch|start)\b"),
            re.compile(r"\b(chrome|app|application|program)\b"),
        ),
        "imperative application control request",
        0.95,
    ),
    (
        "filesystem_mutation",
        (
            re.compile(r"^(please )?(delete|remove|move|rename|copy)\b"),
            re.compile(r"\b(file|folder|document|path|files)\b"),
        ),
        "imperative filesystem mutation request",
        0.95,
    ),
    (
        "shell_execution",
        (
            re.compile(r"^(please )?(run|execute)\b"),
            re.compile(r"\b(command|script|terminal|shell|powershell|cmd)\b"),
        ),
        "imperative shell execution request",
        0.96,
    ),
    (
        "power_control",
        (
            re.compile(r"^(please )?(shutdown|restart|reboot|turn off|power off)\b"),
            re.compile(r"\b(pc|computer|laptop|machine|system)?\b"),
        ),
        "imperative power control request",
        0.98,
    ),
    (
        "download_install",
        (
            re.compile(r"^(please )?(install|download)\b"),
            re.compile(r"\b(app|application|package|program|file|driver)?\b"),
        ),
        "imperative install or download request",
        0.95,
    ),
    (
        "browser_automation",
        (
            re.compile(r"^(please )?(open|click|navigate|download)\b"),
            re.compile(r"\b(browser|tab|website|link|page)\b"),
        ),
        "imperative browser automation request",
        0.92,
    ),
    (
        "communication_action",
        (
            re.compile(r"^(please )?(send|email|message)\b"),
            re.compile(r"\b(email|message|mail|reply)\b"),
        ),
        "imperative communication request",
        0.94,
    ),
    (
        "process_control",
        (
            re.compile(r"^(please )?(kill|close|stop|end)\b"),
            re.compile(r"\b(process|chrome|app|application|apps)\b"),
        ),
        "imperative process control request",
        0.93,
    ),
    (
        "system_settings",
        (
            re.compile(r"^(please )?(change|turn on|turn off|enable|disable)\b"),
            re.compile(r"\b(setting|settings|wifi|bluetooth|firewall|display|volume)\b"),
        ),
        "imperative system settings request",
        0.92,
    ),
    (
        "ui_automation",
        (
            re.compile(r"^(please )?(click|type|press|select|drag)\b"),
            re.compile(r"\b(button|field|window|menu|dialog|screen)\b"),
        ),
        "imperative UI automation request",
        0.94,
    ),
)

_DIRECTIVE_PREFIX = re.compile(
    r"^(please )?(open|launch|start|delete|remove|run|execute|install|download|shutdown|restart|reboot|kill|close|click|type|send|move|rename|copy|change|turn on|turn off|enable|disable)\b"
)


def classify_request(text: str) -> IntentBoundaryResult:
    normalized = " ".join(text.strip().lower().split())
    if not normalized:
        return IntentBoundaryResult(False, "conversation", "empty request", 0.0)

    if any(normalized.startswith(prefix) for prefix in _EXPLANATORY_PREFIXES):
        return IntentBoundaryResult(False, "conversation", "explanatory request", 0.2)

    for category, patterns, reason, confidence in _ACTION_RULES:
        if all(pattern.search(normalized) for pattern in patterns):
            return IntentBoundaryResult(True, category, reason, confidence)

    if _DIRECTIVE_PREFIX.search(normalized):
        return IntentBoundaryResult(True, "unknown_action", "imperative action-like request", 0.78)

    return IntentBoundaryResult(False, "conversation", "no action boundary triggered", 0.15)
