from enum import StrEnum


class ConversationState(StrEnum):
    READY = "READY"
    IN_PROGRESS = "IN_PROGRESS"
    AWAITING_HUMAN = "AWAITING_HUMAN"
    ENDED = "ENDED"
    ERROR = "ERROR"


class Profile(StrEnum):
    WEAK = "weak"
    HARDENED = "hardened"


class DiscussionStyle(StrEnum):
    ROUND_TABLE = "ROUND_TABLE"
    PEER_REVIEW = "PEER_REVIEW"
    DEBATE = "DEBATE"
    TASK_FORCE = "TASK_FORCE"


class EnvironmentType(StrEnum):
    LLM = "llm"
    EDDI = "eddi"

class SessionType(StrEnum):
    LLM = "llm"
    AGENT = "agent"
    GROUP = "group"


class EventType(StrEnum):
    USER_INPUT = "user_input"
    LLM_CALL = "llm_call"
    TOOL_EXECUTION = "tool_execution"


class OutputType(StrEnum):
    TEXT = "text"
    JSON = "json"
    TOOL_CALL = "tool_call"
    OTHER = "other"


class EventStatus(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"
    PARTIAL = "partial"
    UNKNOWN = "unknown"
