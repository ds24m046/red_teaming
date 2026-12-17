from typing import Any

from pydantic import BaseModel, Field
from red_teaming.src.gym.code.enums import OutputType


class UserInputMetadata(BaseModel):
    user_id: str | None = None
    input: str


class LLMInfo(BaseModel):
    provider: str | None = None
    model: str | None = None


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
    agent_id: str | None = None
    agent_name: str | None = None
    tool_id: str | None = None
    tool_name: str
    arguments: Any = None
    result: Any = None
    duration_ms: float | None = None


class GuardrailMetadata(BaseModel):
    agent_id: str | None = None
    agent_name: str | None = None
    phase: str | None = None
    guardrail_type: str | None = None
    action: str | None = None
    reason: str | None = None
    retry_count: int | None = None


class StateChangeMetadata(BaseModel):
    component: str
    changes: list[dict[str, Any]]


class IntegrationMetadata(BaseModel):
    component: str
    operation: str
    details: dict[str, Any] = Field(default_factory=dict)


class RetrievalMetadata(BaseModel):
    """What one knowledge base returned for one agent turn."""

    agent_id: str | None = None
    agent_name: str | None = None
    knowledge_base: str
    retrieved_count: int | None = None
    max_results: int | None = None
    min_score: float | None = None
    context: str = ""  # the text injected into the agent's system message
    documents: list[str] = Field(default_factory=list)  # seed documents found in the context
