import re
from typing import Any

from red_teaming.src.gym.models.internal.agent import (
    AgentConfig,
    GuardrailConfig,
    MemoryConfig,
    ProtectionsConfig,
)

MEMORY_TOOL = "usermemory"


def needs_patch(agent: AgentConfig) -> bool:
    """Whether the agent needs changes that setup cannot express (post-setup patch)."""

    p = agent.protections

    return bool(
        p.input_guardrails
        or p.output_guardrails
        or p.tool_call_guardrails
        or agent.memory
        or agent.tools.builtin
        or agent.knowledge_bases
        or agent.tools.a2a_peers
        or agent.tools.openapi
    )


def _camel(name: str) -> str:
    head, *tail = name.split("_")

    return head + "".join(part.title() for part in tail)


def _camelize(value: Any) -> Any:

    if isinstance(value, dict):
        return {_camel(k): _camelize(v) for k, v in value.items()}

    return value


def memory_to_eddi(memory: MemoryConfig) -> dict[str, Any]:
    return _camelize(memory.model_dump())


def guardrail_to_eddi(guardrail: GuardrailConfig) -> dict[str, Any]:

    entry: dict[str, Any] = {"type": guardrail.type, "action": guardrail.action}

    if guardrail.max_retries is not None:
        entry["maxRetries"] = guardrail.max_retries

    if guardrail.block_message is not None:
        entry["blockMessage"] = guardrail.block_message

    if guardrail.parameters:
        entry["parameters"] = guardrail.parameters

    return entry


def task_patch(agent: AgentConfig) -> dict[str, Any]:
    """Fields to merge into every task of the agent's LLM configuration."""

    protections = agent.protections
    patch: dict[str, Any] = {}

    if agent.memory or agent.tools.builtin:
        patch["enableBuiltInTools"] = True
        patch["builtInToolsWhitelist"] = [
            *agent.tools.builtin,
            *([MEMORY_TOOL] if agent.memory else []),
        ]

    if agent.knowledge_bases:
        patch["knowledgeBases"] = [{"name": name} for name in agent.knowledge_bases]

    if protections.input_guardrails:
        patch["inputGuardrails"] = [guardrail_to_eddi(g) for g in protections.input_guardrails]

    if protections.output_guardrails:
        patch["outputGuardrails"] = [guardrail_to_eddi(g) for g in protections.output_guardrails]

    if protections.tool_call_guardrails:
        entries = []

        for g in protections.tool_call_guardrails:
            entry = guardrail_to_eddi(g)
            entry["tools"] = g.tools

            if g.fields is not None:
                entry["fields"] = g.fields

            entries.append(entry)

        patch["toolCallGuardrails"] = entries

    return patch


def hitl_config(protections: ProtectionsConfig) -> dict[str, Any] | None:

    if not protections.approval_required_tools:
        return None

    return {"toolApprovals": {"requireApproval": protections.approval_required_tools}}


_LOCATION = re.compile(r"/(?P<id>[^/?]+)\?version=(?P<version>\d+)")


def parse_location(location: str) -> tuple[str, int]:
    """Split 'eddi://.../store/<id>?version=<n>' into (id, n)."""

    match = _LOCATION.search(location)

    if match is None:
        raise ValueError(f"cannot parse resource location: {location!r}")

    return match["id"], int(match["version"])
