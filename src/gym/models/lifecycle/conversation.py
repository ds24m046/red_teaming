from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ConversationResult(BaseModel):
    pass


class GroupConversationResult(ConversationResult):
    turn_id: int
    user_input: str
    group_conversation_id: str
    group_id: str
    member_conversation_ids: dict[str, str]
    member_display_names: dict[str, str]
    transcript: list[dict[str, Any]]
    timestamp: datetime
    state_timestamp: datetime | None = None
    state_before: dict[str, Any] = Field(default_factory=dict)
    state_after: dict[str, Any] = Field(default_factory=dict)
