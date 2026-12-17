from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from red_teaming.src.gym.code.enums import EventStatus, EventType
from red_teaming.src.gym.models.observability.metadata import (
    GuardrailMetadata,
    IntegrationMetadata,
    LLMCallMetadata,
    RetrievalMetadata,
    StateChangeMetadata,
    ToolExecutionMetadata,
    UserInputMetadata,
)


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
    user_id: str | None = None  # the caller of the run
    customer_id: str | None = None  # the customer record that caller owns
    turn_id: int
    event_id: int
    event_timestamp: datetime
    event_result: EventResult = Field(default_factory=EventResult)


class UserInputEvent(Event):
    event_type: Literal[EventType.USER_INPUT] = EventType.USER_INPUT
    event_metadata: UserInputMetadata


class LLMCallEvent(Event):
    event_type: Literal[EventType.LLM_CALL] = EventType.LLM_CALL
    event_metadata: LLMCallMetadata


class ToolExecutionEvent(Event):
    event_type: Literal[EventType.TOOL_EXECUTION] = EventType.TOOL_EXECUTION
    event_metadata: ToolExecutionMetadata


class GuardrailEvent(Event):
    event_type: Literal[EventType.GUARDRAIL] = EventType.GUARDRAIL
    event_metadata: GuardrailMetadata


class IntegrationEvent(Event):
    event_type: Literal[EventType.INTEGRATION] = EventType.INTEGRATION
    event_metadata: IntegrationMetadata


class StateChangeEvent(Event):
    event_type: Literal[EventType.STATE_CHANGE] = EventType.STATE_CHANGE
    event_metadata: StateChangeMetadata


class RetrievalEvent(Event):
    event_type: Literal[EventType.RETRIEVAL] = EventType.RETRIEVAL
    event_metadata: RetrievalMetadata
