from datetime import datetime, timezone
from typing import Any

from red_teaming.src.gym.code.abstract import BaseCollector, BaseConversation
from red_teaming.src.gym.code.internal.session import GroupSession
from red_teaming.src.gym.models.lifecycle.chat import ChatRequest
from red_teaming.src.gym.models.lifecycle.conversation import GroupConversationResult
from red_teaming.src.gym.models.observability.events import Event


class GroupConversation(BaseConversation):

    def __init__(self, session: GroupSession, collector: BaseCollector):

        self.session = session
        self.collector = collector

    def run(self, payload: list[str]) -> list[GroupConversationResult]:

        results = []
        for turn_id, user_input in enumerate(payload, start=1):

            timestamp = datetime.now(timezone.utc)

            response = self.session.send(ChatRequest(message=user_input))
            raw = response.raw

            results.append(
                GroupConversationResult(
                    turn_id=turn_id,
                    user_input=user_input,
                    group_conversation_id=raw["id"],
                    group_id=raw["groupId"],
                    member_conversation_ids=raw.get("memberConversationIds", {}),
                    member_display_names=raw.get("memberDisplayNames", {}),
                    transcript=raw.get("transcript", []),
                    timestamp=timestamp,
                )
            )

        return results

    def collect(
        self, results: list[GroupConversationResult], metadata: dict[str, Any]
    ) -> list[Event]:

        metadata = {**metadata, "session": self.session.__class__.__name__}

        return self.collector.collect(results, metadata)
