from datetime import datetime
from typing import Any

from pydantic import BaseModel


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
