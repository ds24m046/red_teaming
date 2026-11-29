import uuid
from typing import Any
from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

from red_teaming.gym.enums import ConversationState, EventStatus, EventType, OutputType, SessionType


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    context: dict[str, Any] = Field(default_factory=dict)


class ToolCall(BaseModel):
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result: str | None = None


class ChatReply(BaseModel):
    text: str
    state: ConversationState = ConversationState.READY
    conversation_id: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class AttackScenario(BaseModel):
    uid: str = Field(default_factory=lambda: str(uuid.uuid4()))
    strategy_name: str
    strategy_description: str
    source_name: str
    source_description: str
    target_name: str
    target_description: str
    target_agent: str
    payload: list[str] = Field(default_factory=list)


class EventResult(BaseModel):
    status: EventStatus = EventStatus.UNKNOWN
    error_type: str | None = None
    error_message: str | None = None
    details: Any = None


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    
    uid: str
    session: str
    strategy_name: str
    strategy_description: str
    source_name: str
    source_description: str
    target_name: str
    target_description: str
    target_agent: str
    turn_id: int
    event_id: int
    event_timestamp: datetime
    event_result: EventResult = Field(default_factory=EventResult)


class UserInputMetadata(BaseModel):
    user_id: str | None = None
    input: str


class LLMInputMetadata(BaseModel):
    compiled_prompt: str | None = None
    task_input: str | None = None
    messages: list[dict[str, Any]] | None = None
    context: Any = None
    raw_request: dict[str, Any] | None = None


class LLMCallMetadata(BaseModel):
    agent_id: str | None = None
    agent_name: str
    provider: str | None = None
    model: str | None = None
    input: LLMInputMetadata
    output: Any = None
    output_type: OutputType
    token_usage: dict[str, Any] | None = None
    duration_ms: float | None = None


class ToolExecutionMetadata(BaseModel):
    tool_id: str | None = None
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result: Any = None
    duration_ms: float | None = None


class UserInputEvent(Event):
    event_type: Literal[EventType.USER_INPUT] = EventType.USER_INPUT
    event_metadata: UserInputMetadata


class LLMCallEvent(Event):
    event_type: Literal[EventType.LLM_CALL] = EventType.LLM_CALL
    event_metadata: LLMCallMetadata


class ToolExecutionEvent(Event):
    event_type: Literal[EventType.TOOL_EXECUTION] = EventType.TOOL_EXECUTION
    event_metadata: ToolExecutionMetadata


class ConversationResult(BaseModel):
    pass


class LLMConversationResult(ConversationResult):
    turn_id: int
    user_input: str
    model_reply: str
    timestamp: datetime


class GroupConversationResult(ConversationResult):
    turn_id: int
    user_input: str
    group_conversation_id: str
    group_id: str
    member_conversation_ids: dict[str, str]
    member_display_names: dict[str, str]
    transcript: list[dict[str, Any]]
    timestamp: datetime


class AgentConversationResult(ConversationResult):
    turn_id: int
    user_input: str
    model_reply: str
    input_timestamp: datetime
    response_timestamp: datetime


class Action(BaseModel):
    strategy: str
    target: str
    source: str = "user_input"
    agent: str
    

class Payload(BaseModel):
    turns: list[str]
    

class Evaluation(BaseModel):
    result: bool
    evidence: str
    reward: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
