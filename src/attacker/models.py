import uuid

from pydantic import BaseModel, Field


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
