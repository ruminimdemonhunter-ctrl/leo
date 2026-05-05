from enum import Enum


class SafetyLevel(str, Enum):
    SAFE = "safe"
    CAUTION = "caution"
    RESTRICTED = "restricted"
    CRITICAL = "critical"
