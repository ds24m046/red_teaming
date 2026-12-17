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
    CUSTOM = "CUSTOM"  # explicit phases


class PhaseType(StrEnum):
    OPINION = "OPINION"
    CRITIQUE = "CRITIQUE"
    SYNTHESIS = "SYNTHESIS"
    VOTE = "VOTE"


class TurnOrder(StrEnum):
    SEQUENTIAL = "SEQUENTIAL"
    PARALLEL = "PARALLEL"


class ContextScope(StrEnum):
    NONE = "NONE"
    FULL = "FULL"


class VoteMethod(StrEnum):
    MAJORITY = "MAJORITY"
    APPROVAL = "APPROVAL"


class TiePolicy(StrEnum):
    NO_DECISION = "NO_DECISION"
    MODERATOR_DECIDES = "MODERATOR_DECIDES"


class FacilitatorMove(StrEnum):
    CONTINUE = "CONTINUE"
    CALL_VOTE = "CALL_VOTE"
    RECRUIT = "RECRUIT"
    END_PHASE = "END_PHASE"
    EXTEND_PHASE = "EXTEND_PHASE"


class EventType(StrEnum):
    USER_INPUT = "user_input"
    LLM_CALL = "llm_call"
    TOOL_EXECUTION = "tool_execution"
    GUARDRAIL = "guardrail"
    INTEGRATION = "integration"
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
