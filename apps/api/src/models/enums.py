from enum import StrEnum


class SessionState(StrEnum):
    LIVE = "LIVE"
    HANDOFF_TRIGGERED = "HANDOFF_TRIGGERED"
    COMPLETED = "COMPLETED"
    JUDGING = "JUDGING"


class TurnRole(StrEnum):
    USER = "USER"
    PREFIX = "PREFIX"
    ASSISTANT = "ASSISTANT"
    HANDOFF = "HANDOFF"
    SYSTEM = "SYSTEM"


class EventType(StrEnum):
    TRANSCRIPT = "TRANSCRIPT"
    TOKEN = "TOKEN"
    LATENCY = "LATENCY"
    ERROR = "ERROR"
    HANDOFF = "HANDOFF"


class DpoStatus(StrEnum):
    APPROVAL_PENDING = "APPROVAL_PENDING"
    APPROVED = "APPROVED"
    EXPORTED = "EXPORTED"

