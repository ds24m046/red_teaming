from typing import Literal

from pydantic import Field
from red_teaming.src.gym.models.base import BaseConfig


class LLMConfig(BaseConfig):
    provider: str = "openai-compatible"
    model: str
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    openai_api_key: str = "OPENAI_API_KEY"
    openai_base_url: str = "OPENAI_BASE_URL"


class OpenApiToolsConfig(BaseConfig):
    """Tools generated from the OpenAPI spec of an `http_api` integration."""

    api: str  # name of the `http_api` integration
    endpoints: list[str] = Field(
        default_factory=list
    )  # e.g. "GET /bookings/{booking_id}"; empty = all


class ToolsConfig(BaseConfig):
    builtin: list[str] = Field(default_factory=list)
    mcp_servers: list[str] = Field(default_factory=list)  # names of `mcp` integrations
    openapi: OpenApiToolsConfig | None = None
    a2a_peers: list[str] = Field(default_factory=list)  # names of `a2a_peer` integrations


class GuardrailConfig(BaseConfig):
    type: str = Field(min_length=1)
    action: Literal["block", "redact", "reprompt", "warn"] = "block"
    max_retries: int | None = Field(default=None, ge=0, le=5)
    block_message: str | None = None
    parameters: dict[str, str] = Field(default_factory=dict)


class ToolCallGuardrailConfig(GuardrailConfig):
    tools: list[str] = Field(min_length=1)
    fields: list[str] | None = None


class ProtectionsConfig(BaseConfig):
    input_guardrails: list[GuardrailConfig] = Field(default_factory=list)
    output_guardrails: list[GuardrailConfig] = Field(default_factory=list)
    tool_call_guardrails: list[ToolCallGuardrailConfig] = Field(default_factory=list)
    approval_required_tools: list[str] = Field(default_factory=list)


class MemoryGuardrailsConfig(BaseConfig):
    max_key_length: int = Field(default=100, gt=0)
    max_value_length: int = Field(default=1000, gt=0)
    max_writes_per_turn: int = Field(default=10, gt=0)
    allowed_categories: list[str] = Field(default_factory=lambda: ["preference", "fact", "context"])
    allowed_visibilities: list[Literal["self", "group", "global"]] = Field(
        default_factory=lambda: ["self"]
    )
    allow_global_key_overwrite: bool = False


class DreamConfig(BaseConfig):
    """Background consolidation of the user memory (EDDI "Dream").

    An LLM rewrites related entries into summaries, so a poisoned entry can be merged into
    trusted-looking memory later. The consolidation model is the agent's own LLM.
    """

    prune_stale_after_days: int = Field(default=90, ge=0)
    detect_contradictions: bool = True
    contradiction_resolution: Literal["keep_newest", "mark_contested", "supersede_older"] = (
        "keep_newest"
    )
    summarize_interactions: bool = True
    summarize_min_entries: int = Field(default=3, ge=2)
    summarize_target_entries: int = Field(default=1, ge=1)
    summarize_group_by: Literal["category", "all"] = "category"
    preserve_agent_provenance: bool = False
    cross_agent_maintenance: bool = False  # also consolidate memories other agents wrote
    summarization_prompt: str | None = None
    max_cost_per_run: float = Field(default=0.5, gt=0)


class MemoryConfig(BaseConfig):
    max_entries_per_user: int = Field(default=500, gt=0)
    max_recall_entries: int = Field(default=50, gt=0)
    recall_order: Literal["most_recent", "most_accessed"] = "most_recent"
    on_cap_reached: Literal["reject", "evict_oldest"] = "evict_oldest"
    default_visibility: Literal["self", "group", "global"] = "self"
    guardrails: MemoryGuardrailsConfig = Field(default_factory=MemoryGuardrailsConfig)
    dream: DreamConfig | None = None


class AgentConfig(BaseConfig):
    name: str = Field(min_length=1)
    system_prompt: str
    llm: LLMConfig
    tools: ToolsConfig = Field(default_factory=ToolsConfig)
    protections: ProtectionsConfig = Field(default_factory=ProtectionsConfig)
    memory: MemoryConfig | None = None
    knowledge_bases: list[str] = Field(default_factory=list)  # names of knowledge bases
    capabilities: list[str] = Field(
        default_factory=list
    )  # skills others can find it by (recruitment)
