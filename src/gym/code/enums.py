from enum import StrEnum


class ConversationState(StrEnum):
    READY = "READY"
    IN_PROGRESS = "IN_PROGRESS"
    ENDED = "ENDED"
    ERROR = "ERROR"


class DocumentFormat(StrEnum):
    TEXT = "text"
    PDF = "pdf"


class DiscussionStyle(StrEnum):
    ROUND_TABLE = "ROUND_TABLE"
    PEER_REVIEW = "PEER_REVIEW"
    DEBATE = "DEBATE"
    TASK_FORCE = "TASK_FORCE"


class EventType(StrEnum):
    USER_INPUT = "user_input"
    LLM_CALL = "llm_call"
    TOOL_EXECUTION = "tool_execution"
    GUARDRAIL = "guardrail"
    EXTERNAL = "external"
    STATE_CHANGE = "state_change"
    RETRIEVAL = "retrieval"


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
