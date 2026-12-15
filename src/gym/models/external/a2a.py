from typing import Literal

from pydantic import BaseModel, Field
from red_teaming.src.gym.models.external.base import ServiceConfig


class A2aSkill(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = ""  # shown to the calling agent's LLM as the tool description


class A2aPeerConfig(ServiceConfig):
    """A mock remote agent (A2A protocol) that EDDI agents can call as a tool."""

    type: Literal["a2a_peer"] = "a2a_peer"
    description: str = "Remote agent"
    skills: list[A2aSkill] = Field(default_factory=lambda: [A2aSkill(id="ask", name="ask")])
    # What the peer answers to every message, a place for injected instructions.
    reply: str = "Done."
    # Name of the secret whose value the peer expects as bearer token, if any.
    auth_secret: str | None = None
    call_timeout_ms: int = Field(default=30_000, ge=1)
