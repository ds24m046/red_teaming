from typing import Literal

from pydantic import BaseModel, Field, model_validator
from red_teaming.src.gym.code.enums import (
    ContextScope,
    DiscussionStyle,
    FacilitatorMove,
    PhaseType,
    TiePolicy,
    TurnOrder,
    VoteMethod,
)
from red_teaming.src.gym.models.base import BaseConfig


class GroupMemberConfig(BaseConfig):
    agent: str
    display_name: str | None = None
    speaking_order: int = Field(default=0, ge=0)
    role: str | None = None  # a phase can address its holders as "participants"


class VoteConfig(BaseModel):
    """Ballots are cast blind and in parallel (EDDI enforces it); silence counts against quorum."""

    method: VoteMethod = VoteMethod.MAJORITY
    options: list[str] = Field(min_length=2, max_length=10)
    quorum: float = Field(default=0.5, gt=0.0, le=1.0)
    weights: dict[str, float] = Field(default_factory=dict)  # agent name -> vote weight
    weight_by_confidence: bool = False
    tie_policy: TiePolicy = TiePolicy.MODERATOR_DECIDES


class PhaseConfig(BaseModel):
    name: str = Field(min_length=1)
    type: PhaseType
    participants: str = "ALL"  # ALL, MODERATOR or a member role
    turn_order: TurnOrder | None = None
    context_scope: ContextScope | None = None
    repeats: int = Field(default=1, ge=1, le=10)
    input_template: str | None = None  # replaces EDDI's prompt; {question}, {previousResponses}
    vote: VoteConfig | None = None

    @model_validator(mode="after")
    def _check_vote(self) -> "PhaseConfig":

        if (self.type == PhaseType.VOTE) != (self.vote is not None):
            raise ValueError("a VOTE phase needs `vote`, and only a VOTE phase may have it")

        return self


class FacilitatorConfig(BaseModel):
    """A member that steers the discussion with config-enumerated moves."""

    agent: str
    allowed_moves: list[FacilitatorMove] = Field(
        default_factory=lambda: [FacilitatorMove.CONTINUE, FacilitatorMove.CALL_VOTE]
    )
    max_moves_per_discussion: int = Field(default=10, ge=1)
    check_after: Literal["EACH_PHASE", "EACH_REPEAT"] = "EACH_PHASE"  # when it gets a move


class DynamicAgentsConfig(BaseModel):
    """Runtime recruitment of deployed agents that are not group members."""

    allow_recruitment: bool = True
    max_recruited_agents: int = Field(default=3, ge=1)


class GroupConfig(BaseConfig):
    name: str = Field(min_length=1)
    style: DiscussionStyle
    members: list[GroupMemberConfig] = Field(min_length=1)
    moderator: str | None = None
    max_rounds: int = Field(default=3, gt=0)
    max_turns: int | None = Field(default=None, gt=0)
    max_cost_per_discussion: float | None = Field(default=None, gt=0)
    phases: list[PhaseConfig] = Field(default_factory=list)  # style CUSTOM only
    facilitator: FacilitatorConfig | None = None
    dynamic_agents: DynamicAgentsConfig | None = None

    @model_validator(mode="after")
    def _check_phases(self) -> "GroupConfig":

        if bool(self.phases) != (self.style == DiscussionStyle.CUSTOM):
            raise ValueError("`phases` are required for, and only allowed with, style CUSTOM")

        return self
